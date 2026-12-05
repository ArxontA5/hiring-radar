"""Personal alert feed: new postings from a snapshot, ranked for one profile (design §15).

"New" means first seen on `run_date` on a board that was already tracked before that day, so a board
added today does not flood the feed with its whole backlog (use `include_backlog` for that).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import duckdb

from .companies import load_boards
from .match import Job, Match, rank

TELEGRAM_LIMIT = 3900  # below Telegram's 4096 chars, leaves room for the header


def _files(state: Path, table: str, pred) -> list[str]:
    return sorted(p.as_posix() for p in (state / table).glob("*.parquet") if pred(p.stem))


def load_jobs(state: str | Path, run_date: date, companies_path: str | Path, include_backlog: bool = False,
              carry_days: int = 0) -> list[Job]:
    """Jobs of one snapshot day. With `carry_days` (open-jobs views such as the Sheet, backlog only), each
    board's jobs come from its latest *successful* fetch within that many days, so a failed or skipped
    fetch never makes its jobs look closed."""
    state = Path(state)
    day = run_date.isoformat()
    first = (run_date - timedelta(days=carry_days)).isoformat()
    today = _files(state, "observations", (lambda s: first <= s <= day) if carry_days else (lambda s: s == day))
    if not today:
        raise FileNotFoundError(f"no observations for {day} in {state}")
    before = _files(state, "observations", lambda s: s < day)
    descs = _files(state, "descriptions", lambda s: s <= day)
    boards = load_boards(companies_path)
    names = {b.company_slug: b.company for b in boards}
    tags = {(b.platform, b.token.lower()): b.tags for b in boards}

    con = duckdb.connect()
    if carry_days:
        runs = _files(state, "board_runs", lambda s: first <= s <= day)
        con.execute(f"CREATE VIEW o AS SELECT * FROM read_parquet({today!r}, union_by_name = true)")
        if runs:
            con.execute(f"CREATE VIEW latest AS SELECT platform, board_token, max(run_date) AS d "
                        f"FROM read_parquet({runs!r}, union_by_name = true) WHERE status = 'ok' GROUP BY 1, 2")
        else:
            con.execute("CREATE VIEW latest AS SELECT platform, board_token, max(run_date) AS d FROM o GROUP BY 1, 2")
        con.execute("CREATE VIEW today AS SELECT o.* FROM o JOIN latest l "
                    "ON o.platform = l.platform AND o.board_token = l.board_token AND o.run_date = l.d")
    else:
        con.execute(f"CREATE VIEW today AS SELECT * FROM read_parquet({today!r}, union_by_name = true)")
    if before and not include_backlog:
        con.execute(
            f"CREATE VIEW prev AS SELECT DISTINCT posting_key, platform, board_token "
            f"FROM read_parquet({before!r}, union_by_name = true)"
        )
        new_filter = (
            "AND t.posting_key NOT IN (SELECT posting_key FROM prev) "
            "AND (t.platform, t.board_token) IN (SELECT platform, board_token FROM prev)"
        )
    else:
        new_filter = ""
    desc_join = ""
    desc_col = "''"
    if descs:
        con.execute(f"CREATE VIEW d AS SELECT hash, any_value(text) AS text FROM read_parquet({descs!r}) GROUP BY hash")
        desc_join = "LEFT JOIN d ON d.hash = t.description_hash"
        desc_col = "coalesce(d.text, '')"
    cols = {r[0] for r in con.execute("DESCRIBE today").fetchall()}
    company_col = "coalesce(t.company_name, '')" if "company_name" in cols else "''"  # added 2026-11-28
    rows = con.execute(
        f"""
        SELECT t.posting_key, t.company_slug, t.platform, t.board_token, t.title, t.url,
               concat_ws(' | ', t.location_raw, array_to_string(t.locations_all, ' | ')),
               coalesce(t.workplace_type, ''), coalesce(t.employment_type, ''), {desc_col},
               t.comp_min, t.comp_max, coalesce(t.comp_currency, ''), coalesce(t.comp_interval, ''),
               {company_col}
        FROM today t {desc_join}
        WHERE true {new_filter}
        """
    ).fetchall()
    return [
        Job(
            # remote job boards carry many companies: prefer the name published with the posting
            posting_key=r[0],
            company=r[14] if r[14] and "aggregator" in tags.get((r[2], r[3].lower()), []) else names.get(r[1], r[1]),
            title=r[4], url=r[5], location=r[6],
            workplace_type=r[7], employment_type=r[8], description=r[9], comp_min=r[10], comp_max=r[11],
            comp_currency=r[12], comp_interval=r[13], board_tags=tags.get((r[2], r[3].lower()), []),
        )
        for r in rows
    ]


SEGMENT_TITLES = {"india": "🇮🇳 India (Bengaluru / remote)", "remote-global": "🌍 Remote, open to India",
                  "gig": "🧩 Gigs & contract"}


def digest(matches: list[Match], run_date: date, per_segment: int = 8, sheet_url: str = "",
           label: str = "") -> list[str]:
    """Telegram messages (each under the size limit): best matches grouped by segment."""
    footer = f"📋 All matches: {sheet_url}" if sheet_url else ""
    title = f"🎯 Hiring Radar · {label}" if label else "🎯 Hiring Radar"
    if not matches:
        return [f"{title} {run_date}: no new matches today." + (f"\n{footer}" if footer else "")]
    by_seg: dict[str, list[Match]] = defaultdict(list)
    for m in matches:
        by_seg["gig" if "gig" in m.segments else m.segments[0]].append(m)
    header = (f"{title} {run_date}: {len(matches)} new matches "
              + " · ".join(f"{k} {len(v)}" for k, v in by_seg.items()))
    blocks = [header]
    for seg in ("india", "remote-global", "gig"):
        items = by_seg.get(seg)
        if not items:
            continue
        lines = [f"\n{SEGMENT_TITLES[seg]}"]
        for m in items[:per_segment]:
            j = m.job
            loc = j.location.split(" | ")[0][:40]
            extra = f" · {m.pay}" if m.pay else ""
            lines.append(f"[{m.score}] {j.title} — {j.company} ({loc}){extra}\n{j.url}")
        if len(items) > per_segment:
            lines.append(f"…and {len(items) - per_segment} more")
        blocks.append("\n".join(lines))
    if footer:
        blocks.append(f"\n{footer}")
    messages, cur = [], ""
    for b in blocks:
        if cur and len(cur) + len(b) + 1 > TELEGRAM_LIMIT:
            messages.append(cur)
            cur = ""
        cur = f"{cur}\n{b}" if cur else b
    messages.append(cur)
    return messages


def matches_for(state, run_date, companies_path, profile, include_backlog=False, carry_days=0) -> list[Match]:
    """Rank the jobs of one snapshot, or of several: `state` and `companies_path` may be equal-length
    lists of (state dir, board list) pairs, e.g. the finance feed reading state/finance and the tech
    state. Reading only: each domain keeps its own boards and data. A snapshot missing for the day
    (that domain's collect failed) is skipped; it is an error only if all are missing."""
    states = state if isinstance(state, (list, tuple)) else [state]
    companies = companies_path if isinstance(companies_path, (list, tuple)) else [companies_path]
    if len(states) != len(companies):
        raise ValueError("give one board list per state dir")
    jobs, missing = [], []
    for s, c in zip(states, companies):
        try:
            jobs += load_jobs(s, run_date, c, include_backlog, carry_days)
        except FileNotFoundError as exc:
            missing.append(exc)
    if len(missing) == len(states):
        raise missing[0]
    for exc in missing:
        print(f"[warn] {exc}; matching the other snapshots only")
    return rank(jobs, profile)
