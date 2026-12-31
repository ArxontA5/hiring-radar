Automated discovery from [Riley-Dorrington/job-board-aggregator](https://github.com/Riley-Dorrington/job-board-aggregator) (`job-board-aggregator@96955f4c2078`).

Proposes **2** boards with at least 3 India postings or 3 remote postings open worldwide/APAC (tagged `remote`).

**1 flagged for a closer look** (listed first). Flags are hints, not verdicts:
- `possible-duplicate`: same name as a company already listed: merge the boards into one entry

Review before merging:
- fix company names guessed from board tokens
- merge duplicates (one company, several boards) into a single entry
- to reject a board, delete its line here **and** add `platform:token` to `data/discovery_blocklist.txt` so it isn't proposed again

| company (guess) | board | India | Bengaluru | remote-open | total | flags |
|---|---|---|---|---|---|---|
| Apollo.io | `greenhouse:apolloio` | 6 | 6 | 0 | 45 | `possible-duplicate` |
| Balbix | `lever:balbix` | 10 | 1 | 0 | 11 |  |

Run stats: `{"upstream": "job-board-aggregator@96955f4c2078", "checked_this_run": 333, "by_status": {"empty": 256, "no_india": 37, "not_found": 40}, "accepted_total": 547, "remaining_unchecked": {"greenhouse": 0, "lever": 0, "ashby": 0}, "proposed": 2}`
