import argparse
import os
import sys
from datetime import date
from pathlib import Path

import httpx

from .companies import load_boards
from .discovery import discover
from .http import redact
from .reports import append_run_log, write_board_health, write_data_readme
from .run import collect
from .store import SnapshotStore, summary_json


def _notify(text: str, silent: bool) -> None:
    """Optional Telegram run summary (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID)."""
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN", ""), os.getenv("TELEGRAM_CHAT_ID", "")
    if not token or not chat:
        return
    try:
        httpx.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": text, "disable_notification": silent},
            timeout=15,
        ).raise_for_status()
    except Exception as exc:
        print(f"[warn] telegram notify failed: {redact(str(exc))}")


def cmd_run(args: argparse.Namespace) -> int:
    boards = load_boards(args.companies)
    if args.only:
        boards = [b for b in boards if b.company_slug in set(args.only.split(","))]
    # Workday refuses GitHub's runners, so CI skips it and a local job collects it into its own state dir.
    if args.platforms:
        boards = [b for b in boards if b.platform in set(args.platforms.split(","))]
    if args.skip_platforms:
        boards = [b for b in boards if b.platform not in set(args.skip_platforms.split(","))]
    stats = collect(
        boards,
        SnapshotStore(args.state),
        run_date=date.fromisoformat(args.date) if args.date else None,
    )
    print(summary_json(stats))
    append_run_log(args.state, stats)
    write_data_readme(args.state)
    _, dead = write_board_health(
        args.state, dead_after=args.dead_after, active={(b.platform, b.token) for b in load_boards(args.companies)}
    )
    stats["dead_boards"] = [f"{d['platform']}:{d['board_token']}" for d in dead]
    failed = stats["boards_error"] + stats["boards_not_found"]
    unhealthy = stats["boards"] and failed / stats["boards"] > args.max_fail_ratio
    _notify(
        f"{'⚠️' if failed else '📡'} Hiring Radar {stats['run_date']}\n"
        f"Boards ok {stats['boards_ok']}/{stats['boards']} | postings {stats['observations']} | "
        f"new descriptions {stats['new_descriptions']}"
        + (f"\nFailed: {', '.join(stats['failed_boards'][:10])}" if failed else "")
        + (f"\nDead boards: {', '.join(stats['dead_boards'])}" if stats["dead_boards"] else ""),
        silent=not failed,
    )
    # Non-zero exit makes the GitHub Action fail loudly when many boards break at once.
    return 1 if unhealthy else 0


def cmd_discover(args: argparse.Namespace) -> int:
    stats = discover(
        companies_path=Path(args.companies),
        state_dir=Path(args.state),
        blocklist_path=Path(args.blocklist),
        budget_per_platform=args.budget,
        write_companies=args.write_companies,
    )
    print(summary_json(stats))
    if stats.get("proposed"):
        _notify(
            f"🔭 Hiring Radar discovery: {stats['proposed']} India boards proposed for review "
            f"({stats['upstream']})",
            silent=True,
        )
    return 0


def cmd_health(args: argparse.Namespace) -> int:
    active = {(b.platform, b.token) for b in load_boards(args.companies)} if args.companies else None
    path, dead = write_board_health(args.state, dead_after=args.dead_after, active=active)
    issue_body = Path(args.state) / "reports" / "dead_boards.md"
    if dead:
        lines = [
            f"These boards returned HTTP 404 on their last {args.dead_after}+ runs. The company may have "
            "moved ATS or renamed its board. Find the new token or remove the entry from "
            "`data/companies.yaml`.",
            "",
            "| company | board | 404 streak | last ok | postings then |",
            "|---|---|---|---|---|",
            *(
                f"| {d['company_slug']} | `{d['platform']}:{d['board_token']}` | {d['consecutive_not_found']} "
                f"| {d['last_ok_date'] or 'never'} | {d['postings_last_ok']} |"
                for d in dead
            ),
        ]
        issue_body.write_text("\n".join(lines) + "\n", encoding="utf-8")
    elif issue_body.exists():
        issue_body.unlink()
    print(f"board health written to {path}; dead boards: {len(dead)}")
    for d in dead:
        print(f"  DEAD {d['platform']}:{d['board_token']} (404 x{d['consecutive_not_found']})")
    return 0


SHEET_CARRY_DAYS = 3


def cmd_matches(args: argparse.Namespace) -> int:
    from .feed import digest, matches_for
    from .match import load_profile

    run_date = date.fromisoformat(args.date) if args.date else date.today()
    args.state = args.state or ["state"]
    args.companies = args.companies or ["data/companies.yaml"]
    if len(args.state) != len(args.companies):
        print("give one --companies per --state, in the same order", file=sys.stderr)
        return 2
    profile = load_profile(args.profile)
    matches = matches_for(args.state, run_date, args.companies, profile, include_backlog=args.backlog)
    sheet_url, sheet_secret = os.getenv("SHEET_WEBHOOK_URL"), os.getenv("SHEET_SECRET")
    if sheet_url and sheet_secret:
        from .sheet import sync

        try:  # the sheet tracks every open match, so it gets the backlog, not just today's new ones.
            # Each board counts from its latest successful fetch (up to 3 days back): a skipped run or a
            # refused board must not mark its jobs closed.
            open_matches = matches_for(args.state, run_date, args.companies, profile, include_backlog=True,
                                       carry_days=SHEET_CARRY_DAYS)
            reply = sync(sheet_url, sheet_secret, run_date.isoformat(), open_matches)
            skip = set(reply.get("suppress") or [])
            before = len(matches)
            matches = [m for m in matches if m.job.posting_key not in skip]
            print(f"sheet: +{reply.get('added')} updated {reply.get('updated')} closed {reply.get('closed')}; "
                  f"{before - len(matches)} marked jobs left out of the digest")
        except Exception as exc:  # the sheet is a convenience; never lose the digest over it
            print(f"[warn] sheet sync failed: {redact(f'{type(exc).__name__}: {exc}')[:200]}")
    counts: dict[str, int] = {}
    for m in matches:
        seg = "gig" if "gig" in m.segments else m.segments[0]
        counts[seg] = counts.get(seg, 0) + 1
    # Counts only by default: Actions logs of a public repo are public, the matches are personal.
    print(f"matches {run_date}: {len(matches)} {counts}")
    if args.show:
        for m in matches[: args.limit]:
            j = m.job
            print(f"[{m.score:3}] {j.title} | {j.company} | {j.location.split(' | ')[0]} | {m.pay} | "
                  f"{'; '.join(m.reasons)}\n      {j.url}")
    if args.notify:
        for msg in digest(matches, run_date, per_segment=args.per_segment, sheet_url=os.getenv("SHEET_URL", ""),
                          label=str(profile.get("label") or "")):
            _notify(msg, silent=False)
    return 0


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="hiring-radar", description="Hiring Radar collector")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="fetch all boards and write today's snapshot")
    run.add_argument("--companies", default="data/companies.yaml")
    run.add_argument("--state", default="state")
    run.add_argument("--date", help="override run date (YYYY-MM-DD), mainly for backfills/tests")
    run.add_argument("--only", help="comma-separated company slugs to fetch")
    run.add_argument("--platforms", help="comma-separated platforms to fetch (e.g. workday); default all")
    run.add_argument("--skip-platforms", help="comma-separated platforms to leave out (e.g. workday)")
    run.add_argument("--max-fail-ratio", type=float, default=0.5)
    run.add_argument("--dead-after", type=int, default=3, help="consecutive 404 runs before a board is dead")
    run.set_defaults(func=cmd_run)

    disc = sub.add_parser("discover", help="check open board lists for India-hiring boards")
    disc.add_argument("--companies", default="data/companies.yaml")
    disc.add_argument("--state", default="state")
    disc.add_argument("--blocklist", default="data/discovery_blocklist.txt")
    disc.add_argument("--budget", type=int, default=1200, help="max boards checked per platform this run")
    disc.add_argument("--write-companies", action="store_true", help="append accepted boards to companies.yaml")
    disc.set_defaults(func=cmd_discover)

    health = sub.add_parser("health", help="report board health; writes reports/dead_boards.md if any are dead")
    health.add_argument("--state", default="state")
    health.add_argument("--dead-after", type=int, default=3)
    health.add_argument("--companies", default="data/companies.yaml",
                        help="only report boards still listed here (stale history is ignored); '' = all")
    health.set_defaults(func=cmd_health)

    mt = sub.add_parser("matches", help="rank today's new postings against your profile (personal feed)")
    mt.add_argument("--companies", action="append",
                    help="board list (repeat, one per --state); default data/companies.yaml")
    mt.add_argument("--state", action="append",
                    help="snapshot dir (repeat to match several domains' snapshots); default state")
    mt.add_argument("--profile", default=os.getenv("HIRING_RADAR_PROFILE", "profile.yaml"),
                    help="private profile YAML (gitignored); defaults apply if missing")
    mt.add_argument("--date", help="snapshot date (YYYY-MM-DD), default today")
    mt.add_argument("--backlog", action="store_true", help="rank every open posting, not only new ones")
    mt.add_argument("--show", action="store_true", help="print the matches (keep off in public CI logs)")
    mt.add_argument("--limit", type=int, default=50)
    mt.add_argument("--notify", action="store_true", help="send the digest to Telegram")
    mt.add_argument("--per-segment", type=int, default=8)
    mt.set_defaults(func=cmd_matches)

    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
