"""SAP SuccessFactors career sites (e.g. HSBC): India jobs read from the site's public sitemap.

The board token is the career site's host, e.g. `apply.careers.hsbc.com`. These sites list every open
job in `/sitemap.xml`, one URL per job:
    https://<host>/job/<City>-<Title words>-<STATE>-<PIN>/<id>/
robots.txt allows the sitemap and job pages but disallows `/services/` (the RSS feeds), so only the
sitemap is used: one request per day per site (checked 2026-12-03 for HSBC).

A job is in India when its URL ends in an Indian state code and a 6-digit PIN code. The title is
rebuilt from the URL words (punctuation is lost), which is enough for keyword matching. No descriptions.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import unquote

import httpx

from ..http import request_with_retry
from ..models import Board, Posting
from .base import FETCH_RETRY_STATUS, BoardNotFound

TOKEN_RE = re.compile(r"^[a-z0-9.-]+\.[a-z]{2,}$", re.I)
ENTRY_RE = re.compile(r"<url>\s*<loc>(?P<loc>[^<]+)</loc>(?:\s*<lastmod>(?P<mod>[^<]+)</lastmod>)?", re.I)
JOB_RE = re.compile(r"/job/(?P<slug>[^/]+)/(?P<id>\d+)/?$")
# Indian state / union territory codes used in these URLs (with Telangana as both TS and TG).
IN_STATES = {"AP", "AR", "AS", "BR", "CG", "CT", "GA", "GJ", "HR", "HP", "JH", "KA", "KL", "MP", "MH", "MN", "ML",
             "MZ", "NL", "OD", "OR", "PB", "RJ", "SK", "TN", "TS", "TG", "TR", "UP", "UK", "UT", "WB", "DL", "CH",
             "JK", "LA", "PY", "AN", "DN", "DD", "LD"}
TAIL_RE = re.compile(r"-(?P<st>[A-Z]{2})-(?P<pin>[1-8]\d{5})$")
CITIES = ["Bangalore", "Bengaluru", "Hyderabad", "Pune", "Mumbai", "Chennai", "Gurgaon", "Gurugram", "Kolkata",
          "Noida", "New-Delhi", "Delhi", "Ahmedabad", "Kochi", "Jaipur", "Coimbatore", "Visakhapatnam",
          "Chandigarh", "Mohali", "Thiruvananthapuram", "Mysore", "Mysuru", "Nagpur", "Indore"]


def parse_job_url(url: str) -> tuple[str, str, str] | None:
    """(id, city, title) for an India job URL, else None."""
    m = JOB_RE.search(unquote(url.strip()))
    if not m:
        return None
    slug = m["slug"]
    tail = TAIL_RE.search(slug)
    if not tail or tail["st"] not in IN_STATES:
        return None
    body = slug[: tail.start()]
    city = next((c for c in CITIES if body.lower().startswith(c.lower() + "-")), "")
    if city:
        body = body[len(city) + 1:]
    title = re.sub(r"\s+", " ", body.replace("-", " ")).strip()
    return m["id"], city.replace("-", " "), title


def fetch(client: httpx.Client, board: Board) -> list[Posting]:
    host = board.token.strip()
    if not TOKEN_RE.match(host):
        raise ValueError(f"successfactors token must be the career site host, got {board.token!r}")
    url = f"https://{host}/sitemap.xml"
    try:
        resp = request_with_retry(client, "GET", url, retry_status=FETCH_RETRY_STATUS)
    except httpx.HTTPStatusError as exc:
        if exc.response is not None and exc.response.status_code == 404:
            raise BoardNotFound(url) from exc
        raise
    postings: list[Posting] = []
    seen: set[str] = set()
    for e in ENTRY_RE.finditer(resp.text):
        loc = e["loc"].strip()
        parsed = parse_job_url(loc)
        if not parsed or parsed[0] in seen:
            continue
        jid, city, title = parsed
        seen.add(jid)
        place = f"{city}, India" if city else "India"
        mod: Any = None
        if e["mod"]:
            try:
                mod = datetime.fromisoformat(e["mod"].strip()[:10]).replace(tzinfo=timezone.utc)
            except ValueError:
                mod = None
        postings.append(Posting(
            company_slug=board.company_slug, platform="successfactors", board_token=board.token,
            native_id=jid, title=title, url=loc, location_raw=place, locations_all=sorted({place, "India"}),
            platform_published_at=mod,
        ))
    return postings
