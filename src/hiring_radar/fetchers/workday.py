"""Workday career sites (design §16): the public JSON behind `<tenant>.wdN.myworkdayjobs.com/<site>`.

Many large employers' India offices (GCCs) hire through Workday, which none of the other fetchers
cover. The board token is `<tenant>.<wdN>/<site>`, e.g. `nvidia.wd5/NVIDIAExternalCareerSite`.

Each fetch asks for the site's search facets, finds the country facet value "India" and pages
through only those jobs (20 per page), so a company with 2,000 open roles costs a few requests.
Workday throttles per client IP across *all* tenants (about half of requests get a 429 even when
spaced seconds apart), so requests are spaced out and 429s are retried patiently. The list API
carries no descriptions (one extra request per job), so matching uses titles and locations only.
"""

import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from ..geo import is_india
from ..http import request_with_retry
from ..models import Board, Posting
from .base import FETCH_RETRY_STATUS, BoardNotFound

PAGE_SIZE = 20  # Workday's maximum
MAX_PAGES = 50  # 1,000 India jobs per company is far beyond any GCC's open roles
PAGE_DELAY_S = 2.0
MAX_ATTEMPTS = 6
BACKOFF_BASE_S = 5.0  # waits 5, 10, 20, 40, 80 s on repeated 429s
# Per-board time budget. Past it the board fails for the day rather than storing a partial list,
# which would read as jobs closing; the next day's run picks it up (`new` compares all earlier days).
BOARD_BUDGET_S = 420.0
# Budget for all Workday boards in one process (one daily run): boards left when it is spent are
# skipped for the day, so throttling can't push the run past the Actions job timeout.
RUN_BUDGET_S = 1500.0
_run_started: float | None = None
# Circuit breaker: after this many boards in a row fail on 429s, Workday is blocking this IP for now;
# skip the rest of today's Workday boards at once instead of spending the budget on retries.
# (2026-11-28: a second run within an hour lost 8 boards x 2.5-5 min each to 429s.)
THROTTLED_BOARDS_TO_STOP = 2
_throttled_in_a_row = 0
TOKEN_RE = re.compile(r"^(?P<tenant>[\w-]+)\.(?P<wd>wd\d+)/(?P<site>[\w-]+)$")
# Some employers use Workday's shared host instead: <wdN>.myworkdaysite.com/recruiting/<tenant>/<site>
# (e.g. Wells Fargo). Token: `wdN.myworkdaysite/<tenant>/<site>`.
SITE_TOKEN_RE = re.compile(r"^(?P<wd>wd\d+)\.myworkdaysite/(?P<tenant>[\w-]+)/(?P<site>[\w-]+)$")
POSTED_RE = re.compile(r"posted\s+(today|yesterday|(\d+)\+?\s+days?\s+ago)", re.I)


def parse_token(token: str) -> tuple[str, str, str]:
    m = TOKEN_RE.match(token.strip()) or SITE_TOKEN_RE.match(token.strip())
    if not m:
        raise ValueError(f"workday token must look like tenant.wdN/site or wdN.myworkdaysite/tenant/site, "
                         f"got {token!r}")
    return m["tenant"], m["wd"], m["site"]


def _shared_host(token: str) -> bool:
    return bool(SITE_TOKEN_RE.match(token.strip()))


def site_url(token: str) -> str:
    tenant, wd, site = parse_token(token)
    if _shared_host(token):
        return f"https://{wd}.myworkdaysite.com/recruiting/{tenant}/{site}"
    return f"https://{tenant}.{wd}.myworkdayjobs.com/{site}"


def _api_url(token: str) -> str:
    tenant, wd, site = parse_token(token)
    host = f"{wd}.myworkdaysite.com" if _shared_host(token) else f"{tenant}.{wd}.myworkdayjobs.com"
    return f"https://{host}/wday/cxs/{tenant}/{site}/jobs"


def _post(client: httpx.Client, url: str, facets: dict, offset: int) -> dict[str, Any]:
    body = {"appliedFacets": facets, "limit": PAGE_SIZE, "offset": offset, "searchText": ""}
    try:
        resp = request_with_retry(client, "POST", url, json=body, max_attempts=MAX_ATTEMPTS,
                                  backoff_base=BACKOFF_BASE_S, retry_status=FETCH_RETRY_STATUS)
    except httpx.HTTPStatusError as exc:
        if exc.response is not None and exc.response.status_code in (404, 422):
            raise BoardNotFound(url) from exc  # 422: the site name doesn't exist on this tenant
        raise
    data = resp.json()
    if not isinstance(data, dict):
        raise ValueError("unexpected workday payload")
    return data


def india_facet(facets: list[dict] | None) -> tuple[bool, tuple[str, str] | None]:
    """(site has a country facet, (facetParameter, id) of its "India" value if any)."""
    has_country = False

    def walk(items: list[dict] | None, parent: str = "") -> tuple[str, str] | None:
        nonlocal has_country
        for f in items or []:
            param = f.get("facetParameter") or parent
            if "country" in param.lower():
                has_country = True
            for v in f.get("values") or []:
                if "values" in v:  # nested group, e.g. locationMainGroup -> locationCountry
                    found = walk([v], param)
                    if found:
                        return found
                elif "country" in param.lower() and str(v.get("descriptor", "")).strip().lower() == "india":
                    return param, str(v.get("id"))
        return None

    found = walk(facets)
    return has_country, found


def india_location_values(facets: list[dict] | None) -> tuple[str, list[str]] | None:
    """Fallback for sites without a country facet (NVIDIA, Intel, PayPal): pick the Indian values of
    a city-level location facet, e.g. "India, Bengaluru" or "Bangalore, Karnataka"."""
    def walk(items: list[dict] | None, parent: str = "") -> tuple[str, list[str]] | None:
        for f in items or []:
            param = f.get("facetParameter") or parent
            leaves = [v for v in f.get("values") or [] if "values" not in v]
            if "location" in param.lower():
                ids = [str(v["id"]) for v in leaves if v.get("id") and is_india(str(v.get("descriptor", "")))]
                if ids:
                    return param, ids
            for v in f.get("values") or []:
                if "values" in v and (found := walk([v], param)):
                    return found
        return None

    return walk(facets)


def posted_at(text: str, now: datetime) -> datetime | None:
    m = POSTED_RE.search(text or "")
    if not m:
        return None  # includes "Posted 30+ Days Ago": too vague to date
    if "+" in m.group(0):
        return None
    word = m.group(1).lower()
    days = 0 if word == "today" else 1 if word == "yesterday" else int(m.group(2))
    return (now - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)


def _city_from_path(path: str) -> str:
    # externalPath looks like /job/Bengaluru-Karnataka-India/Senior-Engineer_JR123
    parts = path.strip("/").split("/")
    return parts[1].replace("-", " ").strip() if len(parts) >= 3 and parts[0] == "job" else ""


def normalize(board: Board, job: dict[str, Any], now: datetime) -> Posting | None:
    path = str(job.get("externalPath") or "").strip()
    title = str(job.get("title") or "").strip()
    if not path or not title:
        return None
    bullets = [str(b).strip() for b in job.get("bulletFields") or [] if b]
    loc_text = str(job.get("locationsText") or "").strip()
    city = _city_from_path(path)
    many = bool(re.match(r"^\d+\s+locations?$", loc_text, re.I))
    location = city if many or not loc_text else loc_text
    if many and not is_india(location):
        # multi-location job whose first location is elsewhere; it matched the India facet
        location = f"{location} (+ India, {loc_text.lower()})"
    return Posting(
        company_slug=board.company_slug,
        platform="workday",
        board_token=board.token,
        native_id=bullets[0] if bullets else path,  # requisition id, stable across title edits
        title=title,
        url=site_url(board.token) + path,
        location_raw=location,
        # every job here came through the India facet, so say so even when the text is just a city
        locations_all=sorted({x for x in (location, city, loc_text if not many else "", "India") if x}),
        platform_published_at=posted_at(str(job.get("postedOn") or ""), now),
    )


def fetch(client: httpx.Client, board: Board) -> list[Posting]:
    global _run_started, _throttled_in_a_row
    started = time.monotonic()
    if _run_started is None:
        _run_started = started
    elif started - _run_started > RUN_BUDGET_S:
        raise TimeoutError(f"workday run budget ({RUN_BUDGET_S:.0f}s) spent; skipped today")
    if _throttled_in_a_row >= THROTTLED_BOARDS_TO_STOP:
        raise TimeoutError(f"workday throttled {_throttled_in_a_row} boards in a row; skipped today")
    try:
        postings = _fetch_board(client, board, started)
    except httpx.HTTPStatusError as exc:
        if exc.response is not None and exc.response.status_code == 429:
            _throttled_in_a_row += 1
        raise
    _throttled_in_a_row = 0
    return postings


def _fetch_board(client: httpx.Client, board: Board, started: float) -> list[Posting]:
    url = _api_url(board.token)
    now = datetime.now(timezone.utc)
    first = _post(client, url, {}, 0)
    has_country, india = india_facet(first.get("facets"))
    if india is not None:
        param, values = india[0], [india[1]]
    elif has_country:
        return []  # the site lists countries, and India currently has no open jobs
    elif city := india_location_values(first.get("facets")):
        param, values = city
    else:
        raise ValueError("workday site has neither a country facet nor Indian location values")
    postings: list[Posting] = []
    total = None
    for page in range(MAX_PAGES):
        if time.monotonic() - started > BOARD_BUDGET_S:
            raise TimeoutError(f"workday board over {BOARD_BUDGET_S:.0f}s budget (throttled); skipped today")
        time.sleep(PAGE_DELAY_S)
        data = _post(client, url, {param: values}, page * PAGE_SIZE)
        if total is None:
            total = int(data.get("total") or 0)  # later pages may report 0
        jobs = [j for j in data.get("jobPostings") or [] if isinstance(j, dict)]
        postings.extend(p for j in jobs if (p := normalize(board, j, now)))
        if len(jobs) < PAGE_SIZE or (page + 1) * PAGE_SIZE >= total:
            break
    return postings
