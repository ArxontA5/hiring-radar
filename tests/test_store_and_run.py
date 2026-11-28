from datetime import date, datetime, timezone
from pathlib import Path

import duckdb
import httpx

from hiring_radar.companies import load_boards
from hiring_radar.models import Board, Posting
from hiring_radar.run import collect
from hiring_radar.store import BoardRun, SnapshotStore

D1, D2 = date(2026, 11, 27), date(2026, 11, 28)
NOW = datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc)


def _posting(native_id: str, desc: str = "same text") -> Posting:
    return Posting(
        company_slug="acme", platform="lever", board_token="acme", native_id=native_id,
        title=f"Role {native_id}", url=f"https://x/{native_id}", description_text=desc,
    )


def _count(path: Path, table: str, day: date) -> int:
    f = (path / table / f"{day.isoformat()}.parquet").as_posix()
    return duckdb.sql(f"SELECT count(*) FROM '{f}'").fetchall()[0][0]


def test_descriptions_are_stored_once_across_days(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path)
    s1 = store.write_day(D1, NOW, [_posting("1"), _posting("2", "other")], [])
    assert s1 == {"observations": 2, "new_descriptions": 2, "board_runs": 0}
    s2 = store.write_day(D2, NOW, [_posting("1"), _posting("3", "brand new")], [])
    assert s2["new_descriptions"] == 1  # only the never-seen text
    assert _count(tmp_path, "observations", D2) == 2


def test_rerunning_a_day_is_idempotent(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path)
    store.write_day(D1, NOW, [_posting("1")], [])
    again = store.write_day(D1, NOW, [_posting("1")], [])
    assert again["new_descriptions"] == 1  # today's own file is not treated as "already known"
    assert _count(tmp_path, "observations", D1) == 1
    assert _count(tmp_path, "descriptions", D1) == 1


def test_duplicate_posting_in_one_payload_is_kept_once(tmp_path: Path) -> None:
    stats = SnapshotStore(tmp_path).write_day(D1, NOW, [_posting("1"), _posting("1")], [])
    assert stats["observations"] == 1


def test_empty_day_still_writes_board_runs(tmp_path: Path) -> None:
    run = BoardRun("acme", "lever", "acme", "error", 0, "boom", 5)
    SnapshotStore(tmp_path).write_day(D1, NOW, [], [run])
    assert _count(tmp_path, "board_runs", D1) == 1
    assert _count(tmp_path, "observations", D1) == 0


def test_collect_isolates_failing_boards(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if "good" in path:
            return httpx.Response(200, json=[{"id": "x1", "text": "Engineer", "categories": {}}], request=request)
        if "gone" in path:
            return httpx.Response(404, json={}, request=request)
        return httpx.Response(200, json={"weird": True}, request=request)  # malformed payload

    boards = [
        Board(company=n, company_slug=n, platform="lever", token=n) for n in ("good", "gone", "broken")
    ]
    stats = collect(
        boards,
        SnapshotStore(tmp_path),
        run_date=D1,
        delay_s=0,
        client_factory=lambda: httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert (stats["boards_ok"], stats["boards_not_found"], stats["boards_error"]) == (1, 1, 1)
    assert stats["observations"] == 1
    statuses = dict(
        duckdb.sql(
            f"SELECT board_token, status FROM '{(tmp_path / 'board_runs' / '2026-11-27.parquet').as_posix()}'"
        ).fetchall()
    )
    assert statuses == {"good": "ok", "gone": "not_found", "broken": "error"}


def test_seed_file_loads_without_duplicates() -> None:
    boards = load_boards(Path(__file__).parents[1] / "data" / "companies.yaml")
    assert len(boards) >= 30
    assert {"greenhouse", "lever", "ashby"} <= {b.platform for b in boards}
