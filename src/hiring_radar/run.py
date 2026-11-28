"""One daily collection run: fetch every board politely, then write the day's snapshot."""

import threading
import time
from collections import defaultdict
from datetime import date, datetime, timezone

import httpx

from . import __version__
from .fetchers import FETCHERS, BoardNotFound
from .http import redact
from .models import Board, Posting
from .store import BoardRun, SnapshotStore

USER_AGENT = f"HiringRadar/{__version__} (+https://github.com/ArxontA5/hiring-radar)"
PER_HOST_DELAY_S = 1.0  # Lever asks for <= 1 req/s; apply the same courtesy everywhere


def _fetch_platform(
    boards: list[Board],
    postings: list[Posting],
    runs: list[BoardRun],
    lock: threading.Lock,
    delay_s: float,
    client_factory,
) -> None:
    """Fetch one platform's boards sequentially (one host -> one polite queue)."""
    with client_factory() as client:
        for i, board in enumerate(boards):
            if i:
                time.sleep(delay_s)
            started = time.monotonic()
            status, error, found = "ok", "", []
            try:
                found = FETCHERS[board.platform](client, board)
            except BoardNotFound:
                status = "not_found"
            except Exception as exc:  # one bad board must never sink the run
                status, error = "error", redact(f"{type(exc).__name__}: {exc}")[:300]
            run = BoardRun(
                company_slug=board.company_slug,
                platform=board.platform,
                board_token=board.token,
                status=status,
                n_postings=len(found),
                error=error,
                duration_ms=int((time.monotonic() - started) * 1000),
                discovered_via=board.discovered_via,
            )
            with lock:
                postings.extend(found)
                runs.append(run)


def collect(
    boards: list[Board],
    store: SnapshotStore,
    run_date: date | None = None,
    delay_s: float = PER_HOST_DELAY_S,
    client_factory=None,
) -> dict:
    run_at = datetime.now(timezone.utc)
    run_date = run_date or run_at.date()
    client_factory = client_factory or (
        lambda: httpx.Client(timeout=30.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    )

    by_platform: dict[str, list[Board]] = defaultdict(list)
    for b in boards:
        by_platform[b.platform].append(b)

    postings: list[Posting] = []
    runs: list[BoardRun] = []
    lock = threading.Lock()
    threads = [
        threading.Thread(target=_fetch_platform, args=(bs, postings, runs, lock, delay_s, client_factory))
        for bs in by_platform.values()
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    written = store.write_day(run_date, run_at, postings, runs)
    by_status: dict[str, int] = defaultdict(int)
    for r in runs:
        by_status[r.status] += 1
    return {
        "run_date": run_date.isoformat(),
        "boards": len(boards),
        "boards_ok": by_status["ok"],
        "boards_not_found": by_status["not_found"],
        "boards_error": by_status["error"],
        "failed_boards": sorted(f"{r.platform}:{r.board_token} ({r.status})" for r in runs if r.status != "ok"),
        **written,
        "duration_s": round((datetime.now(timezone.utc) - run_at).total_seconds(), 1),
    }
