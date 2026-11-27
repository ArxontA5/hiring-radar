# Hiring Radar: data branch

Daily snapshots of public job board postings (Greenhouse, Lever, Ashby), written by the
[`daily-collect`](../../actions/workflows/daily.yml) workflow. Code lives on `main`.
This file is regenerated on every run.

## Layout

| Path | Grain | Notes |
|---|---|---|
| `observations/<date>.parquet` | one row per posting seen that day | no description text; join on `description_hash` |
| `descriptions/<date>.parquet` | one row per **new** description text | content-addressed (`hash` = SHA-1); written only on first sighting |
| `board_runs/<date>.parquet` | one row per board per run | `status` = `ok` / `not_found` / `error`. A failed fetch is **not** evidence that jobs closed |
| `reports/runs.csv` | one row per run date | run summary; the last row is the latest successful collection |
| `reports/board_health.csv` | one row per board | `dead` = last 3 runs were HTTP 404 |

Key columns in `observations`: `posting_key` (`platform:board:native_id`, stable identity),
`company_slug`, `title`, `location_raw`, `locations_all`, `department`, `team`,
`employment_type`, `workplace_type`, `is_remote`, `platform_published_at`, `comp_*` (rare).

## Query with DuckDB

```sql
SELECT run_date, count(*) AS postings
FROM 'observations/*.parquet'
GROUP BY 1 ORDER BY 1;

SELECT o.title, d.text
FROM 'observations/*.parquet' o
JOIN 'descriptions/*.parquet' d ON d.hash = o.description_hash
WHERE o.company_slug = 'razorpay' AND o.run_date = (SELECT max(run_date) FROM 'observations/*.parquet');
```

## License

Dataset: CC BY 4.0, credit "Hiring Radar". Job postings remain the property of the companies that
published them; companies can request removal by opening an issue on the repository.
