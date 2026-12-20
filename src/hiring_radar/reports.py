"""Run log, board health and the data-branch README (all written under the state dir)."""

import csv
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from . import __version__

RUNS_FIELDS = [
    "run_date", "run_at", "version", "boards", "boards_ok", "boards_not_found", "boards_error",
    "observations", "new_descriptions", "duration_s",
]

HEALTH_FIELDS = [
    "company_slug", "platform", "board_token", "last_status", "last_run_date",
    "consecutive_not_found", "last_ok_date", "postings_last_ok", "dead",
]


def append_run_log(state_dir: str | Path, stats: dict) -> Path:
    """Upsert this run's summary into reports/runs.csv (one row per run_date, so re-runs replace)."""
    path = Path(state_dir) / "reports" / "runs.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    if path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if r.get("run_date") != stats["run_date"]]
    row = {k: stats.get(k, "") for k in RUNS_FIELDS}
    row["run_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    row["version"] = __version__
    rows.append(row)
    rows.sort(key=lambda r: r["run_date"])
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=RUNS_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def board_health(
    state_dir: str | Path, dead_after: int = 3, active: set[tuple[str, str]] | None = None
) -> list[dict]:
    """Per-board status from board_runs history.

    A board is `dead` once its most recent `dead_after` runs were all 404 (not_found). It keeps
    being fetched (one cheap request/day), so a board that comes back is picked up automatically.
    `active` (platform, token) pairs limit the report to boards still on the list, so history for
    boards that were fixed or removed never raises a stale alarm.
    """
    root = Path(state_dir)
    files = sorted((root / "board_runs").glob("*.parquet"))
    if not files:
        return []
    listing = ", ".join("'" + p.as_posix().replace("'", "''") + "'" for p in files)
    con = duckdb.connect()
    try:
        rows = con.execute(
            f"""
            WITH runs AS (
                SELECT company_slug, platform, board_token, run_date, status, n_postings,
                       row_number() OVER (PARTITION BY platform, board_token ORDER BY run_date DESC) AS rn
                FROM read_parquet([{listing}], union_by_name = true)
            ),
            streak AS (  -- length of the newest unbroken run of not_found
                SELECT platform, board_token,
                       coalesce(min(rn) FILTER (WHERE status <> 'not_found'), max(rn) + 1) - 1 AS nf
                FROM runs GROUP BY 1, 2
            ),
            last_ok AS (
                SELECT platform, board_token, max(run_date) AS d,
                       arg_max(n_postings, run_date) AS n
                FROM runs WHERE status = 'ok' GROUP BY 1, 2
            )
            SELECT r.company_slug, r.platform, r.board_token, r.status, r.run_date,
                   s.nf, o.d, o.n
            FROM runs r
            JOIN streak s USING (platform, board_token)
            LEFT JOIN last_ok o USING (platform, board_token)
            WHERE r.rn = 1
            ORDER BY s.nf DESC, r.company_slug
            """
        ).fetchall()
    finally:
        con.close()
    return [
        {
            "company_slug": slug, "platform": platform, "board_token": token,
            "last_status": status, "last_run_date": str(run_date),
            "consecutive_not_found": int(nf), "last_ok_date": str(ok_d) if ok_d else "",
            "postings_last_ok": int(ok_n) if ok_n is not None else "",
            "dead": int(nf) >= dead_after,
        }
        for slug, platform, token, status, run_date, nf, ok_d, ok_n in rows
        if active is None or (platform, token) in active
    ]


def write_board_health(
    state_dir: str | Path, dead_after: int = 3, active: set[tuple[str, str]] | None = None
) -> tuple[Path, list[dict]]:
    health = board_health(state_dir, dead_after, active)
    path = Path(state_dir) / "reports" / "board_health.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=HEALTH_FIELDS)
        writer.writeheader()
        writer.writerows(health)
    return path, [h for h in health if h["dead"]]


DATA_README = """# Hiring Radar: data branch

Daily snapshots of public job board postings (Greenhouse, Lever, Ashby), written by the
[`daily-collect`](../../actions/workflows/daily.yml) workflow. Code lives on `main`.
This file is regenerated on every run.

## Layout

| Path | Grain | Notes |
|---|---|---|
| `observations/<date>.parquet` | one row per posting seen that day | no description text; join on `description_hash`. `source` = `live` or `backfill:<dataset>` |
| `descriptions/<date>.parquet` | one row per **new** description text | content-addressed (`hash` = SHA-1); written only on first sighting |
| `board_runs/<date>.parquet` | one row per board per run | `status` = `ok` / `not_found` / `error`. A failed fetch is **not** evidence that jobs closed. `discovered_via` = how the board was found |
| `reports/runs.csv` | one row per run date | run summary; the last row is the latest successful collection |
| `reports/board_health.csv` | one row per board | `dead` = last 3 runs were HTTP 404 |

Key columns in `observations`: `posting_key` (`platform:board:native_id`, stable identity),
`company_slug`, `title`, `location_raw`, `locations_all`, `department`, `team`,
`employment_type`, `workplace_type`, `is_remote`, `platform_published_at`, `comp_*` (rare).

## Schema evolution

Columns are only ever added. Files written before a column existed lack it, so read with
`union_by_name = true`: `source` and `discovered_via` were added on 2026-11-28; treat a missing
`source` as `live` and a missing `discovered_via` as `probe-2026-11-27`.

## Query with DuckDB

```sql
SELECT run_date, coalesce(source, 'live') AS source, count(*) AS postings
FROM read_parquet('observations/*.parquet', union_by_name = true)
GROUP BY 1, 2 ORDER BY 1;

SELECT o.title, d.text
FROM read_parquet('observations/*.parquet', union_by_name = true) o
JOIN 'descriptions/*.parquet' d ON d.hash = o.description_hash
WHERE o.company_slug = 'razorpay' AND o.run_date = (SELECT max(run_date) FROM 'observations/*.parquet');
```

## Sources

Remote job boards: jobs from [Himalayas](https://himalayas.app), [Jobicy](https://jobicy.com), [Remote OK](https://remoteok.com) and [Remotive](https://remotive.com), used under their public API terms. Each row's `url` links back to the job on that board, and `company_name` is the hiring company as the board lists it (platforms `himalayas`, `jobicy`, `remoteok`, `remotive`).

## License

Dataset: CC BY 4.0, credit "Hiring Radar". Job postings remain the property of the companies that
published them; companies can request removal by opening an issue on the repository.
"""


def write_data_readme(state_dir: str | Path) -> Path:
    path = Path(state_dir) / "README.md"
    path.write_text(DATA_README, encoding="utf-8")
    return path
