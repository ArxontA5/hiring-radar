import re
from pathlib import Path

import yaml

from .models import Board


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def load_boards(path: str | Path) -> list[Board]:
    """Load data/companies.yaml into a flat list of boards; rejects duplicates early."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    # Either a bare list of companies, or {defaults: {...}, companies: [...]}
    defaults = raw.get("defaults", {}) if isinstance(raw, dict) else {}
    entries = raw.get("companies", []) if isinstance(raw, dict) else raw
    default_via = str(defaults.get("discovered_via") or "manual")
    boards: list[Board] = []
    seen: set[str] = set()
    for entry in entries:
        company = entry["company"]
        slug = entry.get("slug") or slugify(company)
        for b in entry.get("boards") or []:
            board = Board(
                company=company,
                company_slug=slug,
                platform=b["platform"],
                token=str(b["token"]),
                tags=list(entry.get("tags") or []),
                discovered_via=str(b.get("discovered_via") or entry.get("discovered_via") or default_via),
            )
            if board.board_id in seen:
                raise ValueError(f"duplicate board in {path}: {board.board_id}")
            seen.add(board.board_id)
            boards.append(board)
    return boards
