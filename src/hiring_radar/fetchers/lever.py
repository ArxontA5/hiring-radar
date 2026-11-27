from typing import Any

import httpx

from ..models import Board, Posting
from .base import get_json, parse_epoch_ms

HOST = "api.lever.co"


def board_url(token: str) -> str:
    return f"https://{HOST}/v0/postings/{token}?mode=json"


def _description(job: dict[str, Any]) -> str:
    parts = [str(job.get("descriptionPlain") or "")]
    for block in job.get("lists") or []:
        if isinstance(block, dict):
            parts.append(str(block.get("text") or ""))
            # list content is HTML <li> items; keep it crude, enrichment only needs tokens
            parts.append(str(block.get("content") or "").replace("<li>", "\n- ").replace("</li>", ""))
    parts.append(str(job.get("additionalPlain") or ""))
    return "\n\n".join(p.strip() for p in parts if p and p.strip())


def normalize(board: Board, job: dict[str, Any]) -> Posting | None:
    native_id = str(job.get("id") or "").strip()
    title = str(job.get("text") or "").strip()
    if not native_id or not title:
        return None
    cat = job.get("categories") or {}
    location = str(cat.get("location") or "").strip()
    all_locs = [str(x).strip() for x in (cat.get("allLocations") or []) if x]
    workplace = str(job.get("workplaceType") or "")
    return Posting(
        company_slug=board.company_slug,
        platform="lever",
        board_token=board.token,
        native_id=native_id,
        title=title,
        url=str(job.get("hostedUrl") or job.get("applyUrl") or ""),
        location_raw=location,
        locations_all=sorted({loc for loc in [location, *all_locs] if loc}),
        department=str(cat.get("department") or ""),
        team=str(cat.get("team") or ""),
        employment_type=str(cat.get("commitment") or ""),
        workplace_type=workplace,
        is_remote=(workplace.lower() == "remote") if workplace else None,
        platform_published_at=parse_epoch_ms(job.get("createdAt")),
        description_text=_description(job),
    )


def fetch(client: httpx.Client, board: Board) -> list[Posting]:
    data = get_json(client, board_url(board.token))
    if not isinstance(data, list):
        raise ValueError(f"unexpected lever payload for {board.token}")
    return [p for j in data if isinstance(j, dict) and (p := normalize(board, j))]
