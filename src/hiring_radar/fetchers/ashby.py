from typing import Any

import httpx

from ..models import Board, Posting
from .base import get_json, parse_iso

HOST = "api.ashbyhq.com"


def board_url(token: str) -> str:
    return f"https://{HOST}/posting-api/job-board/{token}?includeCompensation=true"


def _salary(job: dict[str, Any]) -> tuple[float | None, float | None, str, str]:
    comp = job.get("compensation") or {}
    for comp_part in comp.get("summaryComponents") or []:
        if not isinstance(comp_part, dict) or comp_part.get("compensationType") != "Salary":
            continue
        lo, hi = comp_part.get("minValue"), comp_part.get("maxValue")
        return (
            float(lo) if isinstance(lo, (int, float)) else None,
            float(hi) if isinstance(hi, (int, float)) else None,
            str(comp_part.get("currencyCode") or ""),
            str(comp_part.get("interval") or ""),
        )
    return None, None, "", ""


def normalize(board: Board, job: dict[str, Any]) -> Posting | None:
    native_id = str(job.get("id") or "").strip()
    title = str(job.get("title") or "").strip()
    if not native_id or not title or job.get("isListed") is False:
        return None
    location = str(job.get("location") or "").strip()
    secondary = [
        str(s.get("location") or "").strip() for s in (job.get("secondaryLocations") or []) if isinstance(s, dict)
    ]
    comp_min, comp_max, currency, interval = _salary(job)
    is_remote = job.get("isRemote")
    return Posting(
        company_slug=board.company_slug,
        platform="ashby",
        board_token=board.token,
        native_id=native_id,
        title=title,
        url=str(job.get("jobUrl") or job.get("applyUrl") or ""),
        location_raw=location,
        locations_all=sorted({loc for loc in [location, *secondary] if loc}),
        department=str(job.get("department") or ""),
        team=str(job.get("team") or ""),
        employment_type=str(job.get("employmentType") or ""),
        workplace_type=str(job.get("workplaceType") or ""),
        is_remote=is_remote if isinstance(is_remote, bool) else None,
        platform_published_at=parse_iso(job.get("publishedAt")),
        description_text=str(job.get("descriptionPlain") or "").strip(),
        comp_min=comp_min,
        comp_max=comp_max,
        comp_currency=currency,
        comp_interval=interval,
    )


def fetch(client: httpx.Client, board: Board) -> list[Posting]:
    data = get_json(client, board_url(board.token))
    jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(jobs, list):
        raise ValueError(f"unexpected ashby payload for {board.token}")
    return [p for j in jobs if isinstance(j, dict) and (p := normalize(board, j))]
