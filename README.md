# Hiring Radar 📡

An open, **India-first record of tech hiring over time**, built from companies' own public job board APIs (Greenhouse, Lever, Ashby, Workday, Oracle Recruiting Cloud, Eightfold, SuccessFactors) and public remote job boards.

Most job trackers show **what is open right now**. Hiring Radar keeps a daily history, so it can answer how *hiring changes*: who is accelerating, who is freezing, how long roles stay open, and which skills are rising in Bengaluru, Hyderabad, Pune and remote-India.

> **Status (2026-12-03): M1 done, M2 (discovery and Workday) in place, M3 (lifecycle diff) next.**
> - **Tech radar:** daily snapshots of 170 companies (172 boards, about 14.6k postings a day), with provenance tags. Discovery proposes new India boards from open board lists every day.
> - **Workday:** Workday refuses GitHub's runners, so its 20 boards are collected on the owner's PC each morning (PayPal, Micron and HP moved to their Eightfold sites, which answer from CI) ([§16.1](docs/DESIGN.md#161-workday-is-collected-locally-2026-12-03)).
> - **Finance domain:** a separate board list of 23 employers (banks, finance GCCs and fintechs), with its own snapshots and personal feed ([Profiles & domains](#profiles--domains)).
> - **Personal feeds:** each feed has its own Telegram digest and Google Sheet tracker.
>
> Next come the lifecycle diff with a 4-month backfill, enrichment and the dashboard; see [the plan](docs/DESIGN.md#12-milestones).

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

**Automatically:** the daily [discovery workflow](.github/workflows/discovery.yml) checks about 15.9k boards from open community lists for India postings, and proposes the ones it finds in a single review PR (design §4.1). To reject a proposed board, add `platform:token` to [`data/discovery_blocklist.txt`](data/discovery_blocklist.txt).

**By hand:** find the board token in the company's careers URL (`boards.greenhouse.io/<token>`, `jobs.lever.co/<token>`, `jobs.ashbyhq.com/<token>`) and open a PR adding it to [`data/companies.yaml`](data/companies.yaml).

## Profiles & domains

Personal job matching (`hiring-radar matches`) runs one feed per profile, and each domain has its own board list and data:

| Domain | Boards | State | Profile (gitignored) | CI secrets |
|---|---|---|---|---|
| Tech | `data/companies.yaml` | `state/` | `profile.yaml` | `PROFILE_YAML`, `TELEGRAM_CHAT_ID`, `SHEET_*` |
| Finance | `data/companies.finance.yaml` | `state/finance/` | `profiles/finance.yaml` (template: `profiles/finance.example.yaml`) | `PROFILE_YAML_FINANCE`, `TELEGRAM_CHAT_ID_FINANCE`, `SHEET_WEBHOOK_URL_FINANCE`, `SHEET_SECRET_FINANCE`, `SHEET_URL_FINANCE` |

The finance delivery secrets can be added later: until they exist, the finance job collects and logs match counts only. For the Sheet, create a new Google Sheet and deploy [`scripts/sheet_sync.gs`](scripts/sheet_sync.gs) in it, as for the tech one.

```bash
hiring-radar run --companies data/companies.finance.yaml --state state/finance
hiring-radar matches --state state/finance --companies data/companies.finance.yaml \
  --state state --companies data/companies.yaml \
  --profile profiles/finance.yaml --backlog --show
```

**Workday boards are collected on the owner's PC.** Workday refuses GitHub's runners, so CI skips Workday, and `scripts/local_workday.ps1` collects those boards every morning into `workday/` and `finance-workday/` on the data branch. To set it up on a Windows PC with the repo's `.venv` and push access, run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register_local_workday.ps1`. Its log is at `%LOCALAPPDATA%\hiring-radar\local_workday.log`. See [design §16.1](docs/DESIGN.md#161-workday-is-collected-locally-2026-12-03).

The finance feed also *reads* the tech snapshot (finance roles at State Street, Target, Razorpay and so on). Each company is still listed and fetched in one domain only, and nothing is written across domains.

## Provenance & credits

Every row says where it came from: `source` (`live` or `backfill:<dataset>`) on observations and `discovered_via` on boards. Metrics use live data by default, and backfilled history is labelled as reconstructed.

Built on open community work:
- [Riley-Dorrington/job-board-aggregator](https://github.com/Riley-Dorrington/job-board-aggregator) (MIT): its board lists feed company discovery ([design §4.1](docs/DESIGN.md#41-discovery-pipeline-from-open-board-lists)).
- [ConorsCode/open-jobs-data](https://github.com/ConorsCode/open-jobs-data) (MIT): its daily snapshots since 2026-08-03 provide the history backfill ([design §5.5](docs/DESIGN.md#55-backfill-from-open-jobs-data-history)). Used to compute metrics only, never republished as raw rows.

- Remote job boards [Himalayas](https://himalayas.app), [Jobicy](https://jobicy.com), [Remote OK](https://remoteok.com) and [Remotive](https://remotive.com): remote jobs open to India, used under their public API terms. Every job links back to its page on the source board.

## Licenses

- Code: [MIT](LICENSE)
- Published datasets: CC BY 4.0. Job postings remain the property of the companies that published them. Companies can request removal by opening an issue.
