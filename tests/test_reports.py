import csv
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from hiring_radar.reports import append_run_log, board_health, write_board_health, write_data_readme
from hiring_radar.store import BoardRun, SnapshotStore

START = date(2026, 11, 1)
NOW = datetime(2026, 11, 1, tzinfo=timezone.utc)


def _history(tmp_path: Path, statuses: dict[str, list[str]]) -> None:
    """Write one board_runs file per day; statuses[token][i] is that board's status on day i."""
    store = SnapshotStore(tmp_path)
    days = max(len(v) for v in statuses.values())
    for i in range(days):
        runs = [
            BoardRun(token, "lever", token, seq[i], 5 if seq[i] == "ok" else 0, "", 1)
            for token, seq in statuses.items()
            if i < len(seq)
        ]
        store.write_day(START + timedelta(days=i), NOW, [], runs)


def test_dead_needs_an_unbroken_streak_of_404s(tmp_path: Path) -> None:
    _history(
        tmp_path,
        {
            "dead": ["ok", "not_found", "not_found", "not_found"],
            "flaky": ["not_found", "not_found", "ok", "not_found"],
            "erroring": ["ok", "error", "error", "error"],  # errors are transient, not "gone"
            "never_ok": ["not_found", "not_found", "not_found", "not_found"],
            "healthy": ["ok", "ok", "ok", "ok"],
        },
    )
    health = {h["board_token"]: h for h in board_health(tmp_path, dead_after=3)}
    assert health["dead"]["dead"] and health["dead"]["consecutive_not_found"] == 3
    assert health["dead"]["last_ok_date"] == "2026-11-01" and health["dead"]["postings_last_ok"] == 5
    assert not health["flaky"]["dead"] and health["flaky"]["consecutive_not_found"] == 1
    assert not health["erroring"]["dead"]
    assert health["never_ok"]["dead"] and health["never_ok"]["consecutive_not_found"] == 4
    assert health["never_ok"]["last_ok_date"] == ""
    assert not health["healthy"]["dead"] and health["healthy"]["consecutive_not_found"] == 0


def test_board_health_csv_and_dead_list(tmp_path: Path) -> None:
    _history(tmp_path, {"gone": ["not_found"] * 3, "fine": ["ok"] * 3})
    path, dead = write_board_health(tmp_path)
    assert [d["board_token"] for d in dead] == ["gone"]
    assert len(list(csv.DictReader(path.open(encoding="utf-8")))) == 2


def test_no_history_means_no_health_rows(tmp_path: Path) -> None:
    assert board_health(tmp_path) == []


def test_run_log_upserts_by_date(tmp_path: Path) -> None:
    base = {"boards": 33, "boards_ok": 33, "boards_not_found": 0, "boards_error": 0,
            "observations": 100, "new_descriptions": 10, "duration_s": 1.0}
    append_run_log(tmp_path, {**base, "run_date": "2026-11-28"})
    append_run_log(tmp_path, {**base, "run_date": "2026-11-27"})
    path = append_run_log(tmp_path, {**base, "run_date": "2026-11-28", "observations": 200})
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    assert [r["run_date"] for r in rows] == ["2026-11-27", "2026-11-28"]  # sorted, re-run replaced
    assert rows[-1]["observations"] == "200"


def test_data_readme_written(tmp_path: Path) -> None:
    assert "board_runs" in write_data_readme(tmp_path).read_text(encoding="utf-8")


def test_health_ignores_boards_no_longer_listed(tmp_path: Path) -> None:
    _history(tmp_path, {"removed": ["not_found"] * 3, "still_dead": ["not_found"] * 3, "fine": ["ok"] * 3})
    _, dead = write_board_health(tmp_path, active={("lever", "still_dead"), ("lever", "fine")})
    assert [d["board_token"] for d in dead] == ["still_dead"]
    assert {h["board_token"] for h in board_health(tmp_path, active={("lever", "fine")})} == {"fine"}
