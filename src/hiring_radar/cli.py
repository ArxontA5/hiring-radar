import argparse
import os
import sys
from datetime import date

import httpx

from .companies import load_boards
from .http import redact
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
    stats = collect(
        boards,
        SnapshotStore(args.state),
        run_date=date.fromisoformat(args.date) if args.date else None,
    )
    print(summary_json(stats))
    failed = stats["boards_error"] + stats["boards_not_found"]
    unhealthy = stats["boards"] and failed / stats["boards"] > args.max_fail_ratio
    _notify(
        f"{'⚠️' if failed else '📡'} Hiring Radar {stats['run_date']}\n"
        f"Boards ok {stats['boards_ok']}/{stats['boards']} | postings {stats['observations']} | "
        f"new descriptions {stats['new_descriptions']}"
        + (f"\nFailed: {', '.join(stats['failed_boards'][:10])}" if failed else ""),
        silent=not failed,
    )
    # Non-zero exit makes the GitHub Action fail loudly when many boards break at once.
    return 1 if unhealthy else 0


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
    run.add_argument("--max-fail-ratio", type=float, default=0.5)
    run.set_defaults(func=cmd_run)

    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
