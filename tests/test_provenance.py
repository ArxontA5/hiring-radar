from datetime import date, datetime, timezone
from pathlib import Path

import duckdb

from hiring_radar.companies import load_boards
from hiring_radar.models import Posting
from hiring_radar.reports import board_health
from hiring_radar.store import BoardRun, SnapshotStore

NOW = datetime(2026, 11, 28, tzinfo=timezone.utc)


def test_discovered_via_default_and_overrides(tmp_path: Path) -> None:
    f = tmp_path / "companies.yaml"
    f.write_text(
        """
defaults:
  discovered_via: probe-2026-11-27
companies:
- { company: A, boards: [{ platform: lever, token: a }] }
- { company: B, discovered_via: manual, boards: [{ platform: lever, token: b }] }
- { company: C, boards: [{ platform: ashby, token: c, discovered_via: job-board-aggregator@abc123 }] }
""",
        encoding="utf-8",
    )
    via = {b.token: b.discovered_via for b in load_boards(f)}
    assert via == {"a": "probe-2026-11-27", "b": "manual", "c": "job-board-aggregator@abc123"}


def test_bare_list_format_still_loads(tmp_path: Path) -> None:
    f = tmp_path / "companies.yaml"
    f.write_text("- { company: A, boards: [{ platform: lever, token: a }] }\n", encoding="utf-8")
    assert load_boards(f)[0].discovered_via == "manual"


def test_source_and_discovered_via_are_stored(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path)
    live = Posting(company_slug="a", platform="lever", board_token="a", native_id="1", title="T", url="u")
    back = live.model_copy(update={"native_id": "2", "source": "backfill:open-jobs-data"})
    store.write_day(date(2026, 11, 28), NOW, [live, back], [BoardRun("a", "lever", "a", "ok", 2, "", 1, "manual")])
    obs = (tmp_path / "observations" / "2026-11-28.parquet").as_posix()
    runs = (tmp_path / "board_runs" / "2026-11-28.parquet").as_posix()
    assert dict(duckdb.sql(f"SELECT native_id, source FROM '{obs}'").fetchall()) == {
        "1": "live",
        "2": "backfill:open-jobs-data",
    }
    assert duckdb.sql(f"SELECT discovered_via FROM '{runs}'").fetchall() == [("manual",)]


def test_health_reads_files_written_before_new_columns(tmp_path: Path) -> None:
    """Day-one files on the data branch have no discovered_via column; readers must cope."""
    (tmp_path / "board_runs").mkdir(parents=True)
    old = (tmp_path / "board_runs" / "2026-11-27.parquet").as_posix()
    duckdb.sql(
        f"""COPY (SELECT DATE '2026-11-27' AS run_date, TIMESTAMPTZ '2026-11-27 06:00:00+00' AS run_at,
                    'a' AS company_slug, 'lever' AS platform, 'a' AS board_token, 'not_found' AS status,
                    0 AS n_postings, '' AS error, 1 AS duration_ms) TO '{old}' (FORMAT PARQUET)"""
    )
    SnapshotStore(tmp_path).write_day(
        date(2026, 11, 28), NOW, [], [BoardRun("a", "lever", "a", "not_found", 0, "", 1, "manual")]
    )
    (row,) = board_health(tmp_path, dead_after=2)
    assert row["consecutive_not_found"] == 2 and row["dead"]  # streak spans old and new schema
