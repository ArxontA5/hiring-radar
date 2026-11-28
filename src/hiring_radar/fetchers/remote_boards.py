"""Remote job boards with public APIs (design §15): one 'board' per feed, many companies per board.

Terms (checked 2026-11-28): each allows reuse if we credit it and link back to its job page, so
`url` is always the board's own job URL. Remotive asks for at most 4 calls a day; we make 1.

Board tokens:
- himalayas: a search query string, e.g. "country=India" (jobs open to people in India)
- jobicy:    a geo, e.g. "india", "anywhere", "apac"
- remoteok:  "all" (latest ~100 jobs)
- remotive:  "all" (the free feed is small and 24 h delayed)
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

import httpx

from ..models import Board, Posting
from .base import get_json, html_to_text, parse_iso

PAGE_DELAY_S = 1.5  # Himalayas rate-limits bursts; ~350 pages a day stays polite
HIMALAYAS_MAX_PAGES = 400  # 20 jobs a page
JOBICY_MAX_PAGES = 20      # 50 jobs a page
INTERVALS = {"annual": "1 YEAR", "year": "1 YEAR", "yearly": "1 YEAR", "monthly": "1 MONTH", "month": "1 MONTH",
             "hourly": "1 HOUR", "hour": "1 HOUR"}


def _epoch(value: Any) -> datetime | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
        return datetime.fromtimestamp(value, tz=timezone.utc)
    return parse_iso(value) if isinstance(value, str) else None


def _num(value: Any) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def _posting(board: Board, platform: str, native_id: Any, title: Any, url: Any, place: str, **kw) -> Posting | None:
    native_id, title = str(native_id or "").strip(), str(title or "").strip()
    if not native_id or not title:
        return None
    location = f"Remote - {place}" if place else "Remote"
    return Posting(
        company_slug=board.company_slug, platform=platform, board_token=board.token, native_id=native_id,
        title=title, url=str(url or ""), location_raw=location, locations_all=[location],
        workplace_type="Remote", is_remote=True, **kw,
    )


# ------------------------------------------------------------------ Himalayas

def _himalayas_place(restrictions: list[str]) -> str:
    if not restrictions:
        return "Worldwide"
    if "India" in restrictions:
        others = len(restrictions) - 1
        return "India" if not others else f"India + {others} other countries"
    return ", ".join(restrictions[:5])


def himalayas(client: httpx.Client, board: Board) -> list[Posting]:
    out: list[Posting] = []
    for page in range(1, HIMALAYAS_MAX_PAGES + 1):
        if page > 1:
            time.sleep(PAGE_DELAY_S)
        try:
            data = get_json(client, f"https://himalayas.app/jobs/api/search?{board.token}&page={page}")
        except httpx.HTTPError:
            if page == 1:
                raise
            break  # a late page failed: keep the pages already fetched (hundreds of jobs) for today

        jobs = data.get("jobs") if isinstance(data, dict) else None
        if not isinstance(jobs, list):
            raise ValueError("unexpected himalayas payload")
        for j in jobs:
            p = _posting(
                board, "himalayas", j.get("guid"), j.get("title"), j.get("applicationLink") or j.get("guid"),
                _himalayas_place(j.get("locationRestrictions") or []),
                company_name=str(j.get("companyName") or ""),
                employment_type=str(j.get("employmentType") or ""),
                department=", ".join(j.get("categories") or [])[:200],
                platform_published_at=_epoch(j.get("pubDate")),
                description_text=html_to_text(str(j.get("description") or "")),
                comp_min=_num(j.get("minSalary")), comp_max=_num(j.get("maxSalary")),
                comp_currency=str(j.get("currency") or "") if _num(j.get("minSalary") or j.get("maxSalary")) else "",
                comp_interval=INTERVALS.get(str(j.get("salaryPeriod") or "").lower(), ""),
            )
            if p:
                out.append(p)
        total = int(data.get("totalCount") or 0)
        if len(jobs) < 20 or page * 20 >= total:
            break
    return out


# ------------------------------------------------------------------ Jobicy

def jobicy(client: httpx.Client, board: Board) -> list[Posting]:
    out: list[Posting] = []
    cursor = ""
    for page in range(JOBICY_MAX_PAGES):
        if page:
            time.sleep(PAGE_DELAY_S)
        url = f"https://jobicy.com/api/jobs?count=50&geo={board.token}" + (f"&cursor={cursor}" if cursor else "")
        data = get_json(client, url)
        jobs = data.get("jobs") if isinstance(data, dict) else None
        if not isinstance(jobs, list):
            raise ValueError("unexpected jobicy payload")
        for j in jobs:
            jt = j.get("jobType")
            p = _posting(
                board, "jobicy", j.get("id"), html_to_text(str(j.get("jobTitle") or "")), j.get("url"),
                str(j.get("jobGeo") or ""),
                company_name=str(j.get("companyName") or ""),
                employment_type=", ".join(jt) if isinstance(jt, list) else str(jt or ""),
                department=", ".join(j.get("jobIndustry") or [])[:200] if isinstance(j.get("jobIndustry"), list) else "",
                platform_published_at=_epoch(j.get("pubDate")),
                description_text=html_to_text(str(j.get("jobDescription") or "")),
                comp_min=_num(j.get("salaryMin") or j.get("annualSalaryMin")),
                comp_max=_num(j.get("salaryMax") or j.get("annualSalaryMax")),
                comp_currency=str(j.get("salaryCurrency") or "") if _num(j.get("salaryMin") or j.get("annualSalaryMin")) else "",
                comp_interval=INTERVALS.get(str(j.get("salaryPeriod") or "annual").lower(), "")
                if _num(j.get("salaryMin") or j.get("annualSalaryMin")) else "",
            )
            if p:
                out.append(p)
        cursor = str(data.get("nextCursor") or "")
        if not data.get("hasMore") or not cursor:
            break
    return out


# ------------------------------------------------------------------ Remote OK

def remoteok(client: httpx.Client, board: Board) -> list[Posting]:
    data = get_json(client, "https://remoteok.com/api")
    if not isinstance(data, list):
        raise ValueError("unexpected remoteok payload")
    out = []
    for j in data:
        if not isinstance(j, dict) or not j.get("id"):
            continue  # first element is the terms notice
        lo, hi = _num(j.get("salary_min")), _num(j.get("salary_max"))
        tags = [str(t) for t in (j.get("tags") or [])]
        p = _posting(
            board, "remoteok", j.get("id"), j.get("position"), j.get("url"),
            str(j.get("location") or "").strip() or "Worldwide",
            company_name=str(j.get("company") or ""),
            employment_type="Contract" if any(t.lower() in ("contract", "freelance", "part time") for t in tags) else "",
            department=", ".join(tags[:8]),
            platform_published_at=_epoch(j.get("epoch")) or parse_iso(j.get("date")),
            description_text=html_to_text(str(j.get("description") or "")),
            comp_min=lo, comp_max=hi, comp_currency="USD" if lo or hi else "", comp_interval="1 YEAR" if lo or hi else "",
        )
        if p:
            out.append(p)
    return out


# ------------------------------------------------------------------ Remotive

def remotive(client: httpx.Client, board: Board) -> list[Posting]:
    data = get_json(client, "https://remotive.com/api/remote-jobs")
    jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(jobs, list):
        raise ValueError("unexpected remotive payload")
    out = []
    for j in jobs:
        p = _posting(
            board, "remotive", j.get("id"), j.get("title"), j.get("url"),
            str(j.get("candidate_required_location") or "").strip() or "Worldwide",
            company_name=str(j.get("company_name") or ""),
            employment_type=str(j.get("job_type") or "").replace("_", " "),
            department=str(j.get("category") or ""),
            platform_published_at=parse_iso(j.get("publication_date")),
            description_text=html_to_text(str(j.get("description") or "")),
        )
        if p:
            out.append(p)
    return out
