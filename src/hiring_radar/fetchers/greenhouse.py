from typing import Any

import httpx

from ..models import Board, Posting
from .base import get_json, html_to_text, parse_iso

HOST = "boards-api.greenhouse.io"


def board_url(token: str) -> str:
    return f"https://{HOST}/v1/boards/{token}/jobs?content=true"


def normalize(board: Board, job: dict[str, Any]) -> Posting | None:
    native_id = str(job.get("id") or "").strip()
    title = str(job.get("title") or "").strip()
    if not native_id or not title:
        return None
    location = str((job.get("location") or {}).get("name") or "").strip()
    offices = [str(o.get("location") or o.get("name") or "").strip() for o in (job.get("offices") or []) if isinstance(o, dict)]
    departments = [str(d.get("name") or "") for d in (job.get("departments") or []) if isinstance(d, dict)]
    return Posting(
        company_slug=board.company_slug,
        platform="greenhouse",
        board_token=board.token,
        native_id=native_id,
        title=title,
        url=str(job.get("absolute_url") or ""),
        location_raw=location,
        locations_all=sorted({loc for loc in [location, *offices] if loc}),
        department=" / ".join(d for d in departments if d),
        platform_published_at=parse_iso(job.get("first_published")) or parse_iso(job.get("updated_at")),
        description_text=html_to_text(str(job.get("content") or "")),
        company_name=str(job.get("company_name") or ""),
    )


def fetch(client: httpx.Client, board: Board) -> list[Posting]:
    data = get_json(client, board_url(board.token))
    jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(jobs, list):
        raise ValueError(f"unexpected greenhouse payload for {board.token}")
    return [p for j in jobs if isinstance(j, dict) and (p := normalize(board, j))]
