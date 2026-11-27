# Hiring Radar 📡

An open, **India-first record of tech hiring over time**, built from companies' own public job board APIs (Greenhouse, Lever, Ashby).

Most job trackers show **what is open right now**. Hiring Radar keeps a daily history, so it can answer how *hiring changes*: who is accelerating, who is freezing, how long roles stay open, and which skills are rising in Bengaluru, Hyderabad, Pune and remote-India.

> **Status: M1, collection.** Daily snapshots of 33 companies (5.5k postings) are being recorded. Lifecycle diffing, enrichment, metrics and the dashboard follow; see [the design](docs/DESIGN.md#12-milestones).

## How it works

```
companies.yaml ─► fetch (≤1 req/s per host, retries) ─► normalize ─► daily Parquet snapshot ─► data branch
```

- **Sources:** only the public, unauthenticated job board APIs that companies publish themselves. No logins and no LinkedIn/Naukri scraping.
- **Storage:** Parquet files on the [`data` branch](../../tree/data), queried with DuckDB.
  - `observations/<date>.parquet`: every posting seen that day (no description text, about 400 KB/day).
  - `descriptions/<date>.parquet`: description text **content-addressed by SHA-1**, written only the first time a text appears, so storage grows with *new* postings, not with days.
  - `board_runs/<date>.parquet`: per-board fetch status. A failed fetch is recorded as failed, **never** read as "all jobs closed".
- **Runs:** GitHub Actions daily at 07:00 IST ([workflow](.github/workflows/daily.yml)). Re-running a day replaces it (idempotent).

## Quick start

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest -q
hiring-radar run --state state                 # full run, ~1 min
hiring-radar run --state state --only razorpay,cred
```

Query a snapshot:

```sql
-- duckdb
SELECT company_slug, count(*) AS open_roles
FROM 'state/observations/*.parquet'
WHERE run_date = current_date
  AND regexp_matches(lower(array_to_string(locations_all, '|')), 'bangalore|bengaluru')
GROUP BY 1 ORDER BY 2 DESC;
```

## Add a company

Find the board token in the company's careers URL (`boards.greenhouse.io/<token>`, `jobs.lever.co/<token>`, `jobs.ashbyhq.com/<token>`) and open a PR adding it to [`data/companies.yaml`](data/companies.yaml).

## Licenses

- Code: [MIT](LICENSE)
- Published datasets: CC BY 4.0. Job postings remain the property of the companies that published them. Companies can request removal by opening an issue.
