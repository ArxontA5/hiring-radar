"""Oracle Recruiting Cloud career sites: the public JSON behind `<host>/hcmUI/CandidateExperience/<lang>/sites/<site>`.

Banks and other large employers (Goldman Sachs, JPMorgan...) run their careers sites on Oracle Recruiting
Cloud. The board token is `<host>/<site>`, e.g. `hdpc.fa.us2.oraclecloud.com/LateralHiring` (Goldman
Sachs) or `jpmc.fa.oraclecloud.com/CX_1001` (JPMorgan). This is the same unauthenticated search API the
public careers pages call.

Each fetch asks once for the location facets, picks the country value "India" and pages through only
those jobs (25 per page). The list carries a short description (`ShortDescriptionStr`), used for
skill matching; full descriptions would cost one request per job and are not fetched.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from ..http import request_with_retry
from ..models import Board, Posting
from .base import FETCH_RETRY_STATUS, BoardNotFound, parse_iso

PAGE_SIZE = 25  # the API's usual maximum
MAX_PAGES = 120  # 3,000 India jobs; Kotak and EXL list more than 1,500 (2026-12-03)
PAGE_DELAY_S = 1.0
TOKEN_RE = re.compile(r"^(?P<host>[a-z0-9.-]+\.oraclecloud\.com)/(?P<site>[\w-]+)$", re.I)
EXPAND = "requisitionList.secondaryLocations"


def parse_token(token: str) -> tuple[str, str]:
    m = TOKEN_RE.match(token.strip())
    if not m:
        raise ValueError(f"oracle token must look like <host>.oraclecloud.com/<site>, got {token!r}")
    return m["host"], m["site"]


def site_url(token: str) -> str:
    host, site = parse_token(token)
    return f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}"


def _get(client: httpx.Client, host: str, site: str, extra: str) -> dict[str, Any]:
    url = f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
    finder = f"findReqs;siteNumber={site},facetsList=LOCATIONS,sortBy=POSTING_DATES_DESC,{extra}"
    try:
        resp = request_with_retry(client, "GET", url, params={"onlyData": "true", "expand": EXPAND,
                                                              "finder": finder},
                                  retry_status=FETCH_RETRY_STATUS)
    except httpx.HTTPStatusError as exc:
        if exc.response is not None and exc.response.status_code in (400, 404):
            raise BoardNotFound(url) from exc  # unknown site number answers 400
        raise
    items = (resp.json() or {}).get("items") or []
    if not items or not isinstance(items[0], dict):
        raise BoardNotFound(url)
    return items[0]


def india_facet_id(item: dict[str, Any]) -> str | None:
    """Id of the country-level "India" location facet, if the site has any India jobs."""
    for f in item.get("locationsFacet") or []:
        if str(f.get("Name", "")).strip().lower() == "india" and f.get("Id"):
            return str(f["Id"])
    return None


def normalize(board: Board, req: dict[str, Any]) -> Posting | None:
    rid, title = str(req.get("Id") or "").strip(), str(req.get("Title") or "").strip()
    if not rid or not title:
        return None
    primary = str(req.get("PrimaryLocation") or "").strip()
    others = [str(s.get("Name") or "").strip() for s in req.get("secondaryLocations") or [] if isinstance(s, dict)]
    posted = parse_iso(req.get("PostedDate"))
    if posted and posted.tzinfo is None:
        posted = posted.replace(tzinfo=timezone.utc)
    workplace = str(req.get("WorkplaceTypeCode") or "").replace("ORA_", "").replace("_", " ").lower()
    return Posting(
        company_slug=board.company_slug,
        platform="oracle",
        board_token=board.token,
        native_id=rid,
        title=title,
        url=f"{site_url(board.token)}/job/{rid}",
        location_raw=primary,
        # every job here came through the India facet, so say so even when the text is just a city
        locations_all=sorted({x for x in (primary, *others, "India") if x}),
        workplace_type=workplace,
        employment_type=str(req.get("JobSchedule") or req.get("WorkerType") or ""),
        platform_published_at=posted,
        description_text=str(req.get("ShortDescriptionStr") or "").strip(),
    )


def fetch(client: httpx.Client, board: Board) -> list[Posting]:
    host, site = parse_token(board.token)
    first = _get(client, host, site, "limit=1")
    india = india_facet_id(first)
    if india is None:
        return []  # no India jobs open on this site right now
    postings: list[Posting] = []
    total = None
    for page in range(MAX_PAGES):
        time.sleep(PAGE_DELAY_S)
        data = _get(client, host, site, f"selectedLocationsFacet={india},limit={PAGE_SIZE},offset={page * PAGE_SIZE}")
        if total is None:
            total = int(data.get("TotalJobsCount") or 0)
        reqs = [r for r in data.get("requisitionList") or [] if isinstance(r, dict)]
        postings.extend(p for r in reqs if (p := normalize(board, r)))
        if len(reqs) < PAGE_SIZE or (page + 1) * PAGE_SIZE >= total:
            break
    return postings
