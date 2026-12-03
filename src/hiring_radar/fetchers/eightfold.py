"""Eightfold career sites (e.g. Morgan Stanley): the public search behind `<host>/careers`.

The board token is `<host>/<domain>`, e.g. `morganstanley.eightfold.ai/morganstanley.com`.
Sites on Eightfold's current platform ("PCSX") answer the older `/api/apply/v2/jobs` with
"Not authorized for PCSX"; their careers page uses `/api/pcsx/search` instead. Both paths are allowed
for automated clients in the site's robots.txt (checked 2026-12-03 for Morgan Stanley).

Each fetch searches location "India" and pages through the results (10 per page). The list has no
descriptions, so matching uses titles and locations only.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from ..geo import is_india
from ..http import request_with_retry
from ..models import Board, Posting
from .base import FETCH_RETRY_STATUS, BoardNotFound

PAGE_DELAY_S = 1.0
MAX_PAGES = 150  # 1,500 India jobs
TOKEN_RE = re.compile(r"^(?P<host>[a-z0-9.-]+\.eightfold\.ai)/(?P<domain>[a-z0-9.-]+)$", re.I)


def parse_token(token: str) -> tuple[str, str]:
    m = TOKEN_RE.match(token.strip())
    if not m:
        raise ValueError(f"eightfold token must look like <host>.eightfold.ai/<domain>, got {token!r}")
    return m["host"], m["domain"]


def _get(client: httpx.Client, host: str, domain: str, start: int) -> dict[str, Any]:
    url = f"https://{host}/api/pcsx/search"
    try:
        resp = request_with_retry(client, "GET", url, params={"domain": domain, "location": "India",
                                                              "start": str(start)},
                                  retry_status=FETCH_RETRY_STATUS)
    except httpx.HTTPStatusError as exc:
        if exc.response is not None and exc.response.status_code in (403, 404):
            raise BoardNotFound(url) from exc
        raise
    data = (resp.json() or {}).get("data")
    if not isinstance(data, dict):
        raise BoardNotFound(url)
    return data


def normalize(board: Board, host: str, pos: dict[str, Any]) -> Posting | None:
    pid, title = str(pos.get("id") or "").strip(), str(pos.get("name") or "").strip()
    if not pid or not title:
        return None
    locations = [str(x).strip() for x in pos.get("locations") or [] if x]
    india = [x for x in locations if is_india(x)]
    if not india:
        return None  # the "India" search also returns some nearby or remote matches
    ts = pos.get("postedTs") or pos.get("creationTs")
    path = str(pos.get("positionUrl") or f"/careers/job/{pid}")
    return Posting(
        company_slug=board.company_slug,
        platform="eightfold",
        board_token=board.token,
        native_id=str(pos.get("displayJobId") or pid),
        title=title,
        url=f"https://{host}{path}",
        location_raw=india[0],
        locations_all=sorted(set(locations)),
        department=str(pos.get("department") or ""),
        workplace_type=str(pos.get("workLocationOption") or "").lower(),
        platform_published_at=datetime.fromtimestamp(int(ts), tz=timezone.utc) if ts else None,
    )


def fetch(client: httpx.Client, board: Board) -> list[Posting]:
    host, domain = parse_token(board.token)
    postings: list[Posting] = []
    start, count = 0, None
    for page in range(MAX_PAGES):
        if page:
            time.sleep(PAGE_DELAY_S)
        data = _get(client, host, domain, start)
        if count is None:
            count = int(data.get("count") or 0)
        positions = [p for p in data.get("positions") or [] if isinstance(p, dict)]
        postings.extend(p for pos in positions if (p := normalize(board, host, pos)))
        start += len(positions)
        if not positions or start >= count:
            break
    return postings
