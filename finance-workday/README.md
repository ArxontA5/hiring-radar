# Hiring Radar: data branch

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
