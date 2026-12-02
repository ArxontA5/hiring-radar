"""Check candidate boards before they join a board list: does each answer, and does it have India
postings that match a profile's roles? Used by .github/workflows/verify-boards.yml.

    python scripts/verify_boards.py data/companies.finance.candidates.yaml --profile profiles/finance.example.yaml

Boards are checked one at a time with the normal fetchers (same India filter, retries and budgets as the
daily run). Prints a Markdown table (also to $GITHUB_STEP_SUMMARY when set) with company names and counts
only. A board is `healthy` when it answers, has >= --min-india India postings and >= --min-role of them
have a title matching the profile's roles.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

import httpx

from hiring_radar.companies import load_boards
from hiring_radar.fetchers import FETCHERS, BoardNotFound
from hiring_radar.geo import is_india
from hiring_radar.http import redact
from hiring_radar.match import _has, load_profile
from hiring_radar.run import USER_AGENT


def role_hits(title: str, profile: dict) -> bool:
    t = f" {title.lower()} "
    if any(_has(t, x) for x in profile["exclude_titles"]):
        return False
    return any(_has(t, k) for kws in profile["roles"].values() for k in kws)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("companies", help="board list to check (same format as data/companies.yaml)")
    ap.add_argument("--profile", required=True, help="profile whose roles count as relevant")
    ap.add_argument("--min-india", type=int, default=2)
    ap.add_argument("--min-role", type=int, default=1)
    ap.add_argument("--delay", type=float, default=3.0, help="seconds between boards")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    profile = load_profile(args.profile)
    boards = load_boards(args.companies)
    rows = []
    with httpx.Client(timeout=30.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        for i, b in enumerate(boards):
            if i:
                time.sleep(args.delay)
            status, note, india, hits, example = "ok", "", 0, 0, ""
            try:
                found = FETCHERS[b.platform](client, b)
                ind = [p for p in found if any(is_india(x) for x in [p.location_raw, *p.locations_all])]
                india = len(ind)
                matched = [p.title for p in ind if role_hits(p.title, profile)]
                hits, example = len(matched), (matched[0] if matched else "")
            except BoardNotFound:
                status = "not_found"
            except Exception as exc:  # report and move on to the next board
                status, note = "error", redact(f"{type(exc).__name__}: {exc}")[:120]
            healthy = status == "ok" and india >= args.min_india and hits >= args.min_role
            rows.append((b.company, f"{b.platform}:{b.token}", status, india, hits, example or note, healthy))
            print(f"{'HEALTHY' if healthy else 'skip   '} {b.company}: {status}, india={india}, role={hits}",
                  flush=True)

    lines = ["| Company | Board | Status | India jobs | Role matches | Example / error | Verdict |",
             "|---|---|---|---|---|---|---|"]
    for company, board, status, india, hits, ex, healthy in rows:
        ex = ex.replace("|", "/")
        lines.append(f"| {company} | `{board}` | {status} | {india} | {hits} | {ex} | "
                     f"{'✅ healthy' if healthy else '—'} |")
    ok = [r for r in rows if r[-1]]
    lines.append(f"\n**{len(ok)} of {len(rows)} healthy:** " + (", ".join(r[0] for r in ok) or "none"))
    table = "\n".join(lines)
    print("\n" + table)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(table + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
