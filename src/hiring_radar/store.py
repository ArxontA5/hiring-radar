"""Parquet snapshot store (queried with DuckDB).

Layout under the state dir (committed to the `data` branch by CI):

    board_runs/<date>.parquet    one row per board per run (proves what we did / didn't see)
    observations/<date>.parquet  one row per posting seen that day (no description text)
    descriptions/<date>.parquet  description text, content-addressed by sha1; a hash is written
                                 only the first day it appears, so storage grows with *new* text

Writing a date replaces that date's files, so re-running a day is idempotent.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import duckdb

from .models import Posting

OBS_COLUMNS = """
    run_date DATE, observed_at TIMESTAMPTZ, posting_key VARCHAR, company_slug VARCHAR,
    platform VARCHAR, board_token VARCHAR, native_id VARCHAR, title VARCHAR, url VARCHAR,
    location_raw VARCHAR, locations_all VARCHAR[], department VARCHAR, team VARCHAR,
    employment_type VARCHAR, workplace_type VARCHAR, is_remote BOOLEAN,
    platform_published_at TIMESTAMPTZ, description_hash VARCHAR,
    comp_min DOUBLE, comp_max DOUBLE, comp_currency VARCHAR, comp_interval VARCHAR,
    source VARCHAR
"""

RUN_COLUMNS = """
    run_date DATE, run_at TIMESTAMPTZ, company_slug VARCHAR, platform VARCHAR, board_token VARCHAR,
    status VARCHAR, n_postings INTEGER, error VARCHAR, duration_ms INTEGER, discovered_via VARCHAR
"""


@dataclass
class BoardRun:
    company_slug: str
    platform: str
    board_token: str
    status: str  # ok | not_found | error
    n_postings: int
    error: str
    duration_ms: int
    discovered_via: str = "manual"


def _sql_path(p: Path) -> str:
    return p.as_posix().replace("'", "''")


class SnapshotStore:
    def __init__(self, state_dir: str | Path) -> None:
        self.root = Path(state_dir)
        for sub in ("board_runs", "observations", "descriptions"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    def _file(self, table: str, run_date: date) -> Path:
        return self.root / table / f"{run_date.isoformat()}.parquet"

    def known_description_hashes(self, before: date) -> set[str]:
        """Hashes already stored on earlier days (today's file is excluded so re-runs stay idempotent)."""
        files = sorted(
            p for p in (self.root / "descriptions").glob("*.parquet") if p.stem < before.isoformat()
        )
        if not files:
            return set()
        con = duckdb.connect()
        try:
            listing = ", ".join(f"'{_sql_path(p)}'" for p in files)
            rows = con.execute(f"SELECT DISTINCT hash FROM read_parquet([{listing}])").fetchall()
        finally:
            con.close()
        return {r[0] for r in rows}

    def write_day(
        self,
        run_date: date,
        run_at: datetime,
        postings: list[Posting],
        board_runs: list[BoardRun],
    ) -> dict[str, int]:
        known = self.known_description_hashes(before=run_date)
        new_desc: dict[str, str] = {}
        obs_rows = []
        seen_keys: set[str] = set()
        for p in postings:
            if p.posting_key in seen_keys:  # same posting twice in one payload: keep first
                continue
            seen_keys.add(p.posting_key)
            h = p.description_hash
            if h and h not in known:
                new_desc.setdefault(h, p.description_text)
            obs_rows.append(
                (
                    run_date, run_at, p.posting_key, p.company_slug, p.platform, p.board_token,
                    p.native_id, p.title, p.url, p.location_raw, p.locations_all, p.department,
                    p.team, p.employment_type, p.workplace_type, p.is_remote,
                    p.platform_published_at, h, p.comp_min, p.comp_max, p.comp_currency,
                    p.comp_interval, p.source,
                )
            )

        con = duckdb.connect()
        try:
            con.execute(f"CREATE TABLE obs ({OBS_COLUMNS})")
            if obs_rows:
                con.executemany(f"INSERT INTO obs VALUES ({', '.join(['?'] * 23)})", obs_rows)
            con.execute(f"CREATE TABLE runs ({RUN_COLUMNS})")
            if board_runs:
                con.executemany(
                    "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (run_date, run_at, r.company_slug, r.platform, r.board_token, r.status,
                         r.n_postings, r.error, r.duration_ms, r.discovered_via)
                        for r in board_runs
                    ],
                )
            con.execute("CREATE TABLE descs (hash VARCHAR, first_seen DATE, text VARCHAR)")
            if new_desc:
                con.executemany(
                    "INSERT INTO descs VALUES (?, ?, ?)",
                    [(h, run_date, t) for h, t in new_desc.items()],
                )
            for table, name in (("obs", "observations"), ("runs", "board_runs"), ("descs", "descriptions")):
                target = self._file(name, run_date)
                con.execute(
                    f"COPY (SELECT * FROM {table} ORDER BY ALL) TO '{_sql_path(target)}' "
                    "(FORMAT PARQUET, COMPRESSION ZSTD)"
                )
        finally:
            con.close()
        return {"observations": len(obs_rows), "new_descriptions": len(new_desc), "board_runs": len(board_runs)}


def summary_json(stats: dict) -> str:
    return json.dumps(stats, indent=2, default=str)
