# Hiring Radar — Design

**Status:** Draft v0.1 · 2026-11-27
**One-liner:** An open, India-first record of tech hiring over time, built from companies' own public job board APIs. It answers *who is hiring, how fast, for which skills, and where*, week over week.

---

## 1. Why this exists

Existing projects (SimplifyJobs, internship-tracker, open-jobs-data, JobSpy) answer *"what is open right now?"*. None keep a **history** of postings, so none can answer:

- Is company X accelerating, flat, or **freezing**?
- How long do backend roles at Bangalore startups stay open (a proxy for time-to-fill)?
- Is Go/Rust/LLM demand in Bengaluru rising quarter over quarter?
- Which cities are gaining share: Bengaluru vs Hyderabad vs Pune vs remote-India?

**Goals**
1. Daily snapshots of public job board postings for roughly 300 companies with an India presence.
2. A posting lifecycle (opened → closed / reopened) derived from snapshot diffs.
3. Normalized city, role family, seniority and skills.
4. A public weekly dataset (Parquet + CSV), a static dashboard, and a short weekly "radar" digest.

**Non-goals (v1)**
- Scraping LinkedIn, Naukri or Indeed (terms-of-service risk). They may come later as an optional extra, kept out of the public dataset.
- Job-seeker features (apply flows, resume tailoring).
- Salary benchmarking. Indian postings rarely disclose pay; we capture it only where Ashby exposes it.

---

## 2. Sources (verified 2026-11-27)

All three are public JSON APIs with no authentication.

| Platform | Endpoint | Verified example | Key fields |
|---|---|---|---|
| Greenhouse | `GET boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` | `razorpaysoftwareprivatelimited` → 23 jobs | `id`, `title`, `location.name`, `first_published`, `updated_at`, `absolute_url`, `departments` (with `content=true`), `content` (HTML) |
| Lever | `GET api.lever.co/v0/postings/{token}?mode=json` | `cred` → 10, `meesho` → 63 | `id`, `text` (title), `categories.{location,allLocations,team,department,commitment}`, `workplaceType`, `createdAt` (epoch ms), `descriptionPlain`, `hostedUrl` |
| Ashby | `GET api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true` | `sarvam` → 35 | `id`, `title`, `location`, `secondaryLocations`, `workplaceType`, `isRemote`, `employmentType`, `department`, `team`, `publishedAt`, `descriptionPlain`, `compensation` |

**Observed quirks that shape the design**
- **Board names are not guessable** (`razorpaysoftwareprivatelimited`, while `postman` and `zepto` return 404). Company discovery is its own subsystem (§4).
- **Locations are free text** (`"tamil nadu"`, `"Bangalore, Karnataka"`), so city normalization is required (§6.1).
- Each platform has its own "first seen" timestamp (`first_published`, `createdAt`, `publishedAt`). Store it, but also record **our own first-observed time**, because reposts reset the platform's timestamp.
- Lever asks clients to keep to about 1 request/second.

**Later platforms:** SmartRecruiters, Workable, Recruitee, Personio (public feeds), and Workday (much harder; many Indian enterprises use it). Each is one new `fetcher`.

---

## 3. Architecture

```
            ┌────────────────┐
 seeds ───► │ 1. Discovery   │  companies.yaml + board validator
            └───────┬────────┘
                    ▼
            ┌────────────────┐   per-host rate limit, retry/backoff,
            │ 2. Fetch       │   raw JSON archived (gzip) per board/day
            └───────┬────────┘
                    ▼
            ┌────────────────┐   platform → canonical Posting (pydantic)
            │ 3. Normalize   │
            └───────┬────────┘
                    ▼
            ┌────────────────┐   diff vs previous snapshot → lifecycle events
            │ 4. Snapshot/Diff│  (the core; see §5)
            └───────┬────────┘
                    ▼
            ┌────────────────┐   city, role family, seniority, skills
            │ 5. Enrich      │
            └───────┬────────┘
                    ▼
            ┌────────────────┐   DuckDB SQL → weekly aggregates
            │ 6. Aggregate   │
            └───────┬────────┘
                    ▼
            ┌────────────────┐   Parquet/CSV release · static dashboard ·
            │ 7. Publish     │   weekly digest (Telegram / blog)
            └────────────────┘
```

**Reused from Blr-Watch:** `http.request_with_retry` (backoff, Retry-After, redaction), the pydantic boundary models, run-summary heartbeat to Telegram, and the "never let one source's failure poison the run" pattern.

**Stack:** Python 3.12, httpx, pydantic, **DuckDB** (embedded, fast on Parquet, SQL that reviewers can read), pytest.

**Runtime:** GitHub Actions daily cron (free, public, transparent run history). State lives as Parquet on an orphan `data` branch (see §14).

---

## 4. Company discovery

`data/companies.yaml` is the source of truth and is reviewed through PRs:

```yaml
- company: Razorpay
  slug: razorpay
  hq_country: IN
  india_presence: true
  boards:
    - { platform: greenhouse, token: razorpaysoftwareprivatelimited }
  tags: [fintech, unicorn]
```

**Seeding**
1. `ConorsCode/open-jobs-data` → `companies.json` (MIT).
2. LastRound AI ATS directory on datahub.io (CC BY 4.0; credit it in the README).
3. A hand-curated list of Indian startups and global companies with Bangalore engineering centres.

### 4.1 Discovery pipeline (from open board lists)

**Primary input:** [`Riley-Dorrington/job-board-aggregator`](https://github.com/Riley-Dorrington/job-board-aggregator) (MIT, updated daily) publishes the board lists it crawls:

| List | Boards (2026-11-28) | Already in our seeds |
|---|---|---|
| `data/greenhouse_companies.json` | 8,333 | 19 / 20 |
| `data/lever_companies.json` | 4,368 | 7 / 8 |
| `data/ashby_companies.json` | 3,161 | 4 / 5 |
| `data/workday_companies.json` | 11,944 (`tenant\|wdN\|site`) | n/a (no Workday fetcher yet) |

**Flow (`hiring-radar discover`, weekly workflow):**
1. Download the lists and keep the upstream commit SHA (stored as `discovered_via`, e.g. `job-board-aggregator@<sha>`).
2. Drop boards already in `companies.yaml` or already rejected (`data/discovery/rejected.csv`, so they are not re-checked every week).
3. Check each candidate politely with the normal fetcher (≤1 request/second per host, sequential per platform), at most `--budget` boards per platform per run. `discovery/checked.csv` on the data branch records every verdict and doubles as the cursor, so runs resume where they stopped. Verdicts expire and get re-checked: `no_india` after 90 days, `empty` after 30, `not_found` after 180, `error` after 7; `accepted` never.
4. Keep a board if **≥ 3 postings normalize to an Indian location**. Record `india_postings`, `bangalore_postings`, `total_postings`, `checked_at`.
5. Append accepted boards to `companies.yaml` (under a "pending review" marker, tagged `discovered`, with `discovered_via` set) on branch `discovery/proposed`, and open or update **one PR**. A human reviews it (company names guessed from tokens, merging duplicates, tags) before merging. Nothing is added silently. Rejected boards go in `data/discovery_blocklist.txt` and are never proposed again.
   - **Review flags** help the reviewer. They are hints and never reject a board on their own. `staffing-text`: at least 30% (and at least 3) of a board's descriptions use staffing phrases such as "for our client" or contract-to-hire. `staffing-name`: the token or name looks like a recruiter's. `gig`: titles such as AI trainer, annotator, freelance or hourly. `mass-posting`: 1,000+ open postings, to compare with company size. `possible-duplicate`: the name matches a company already listed. Flagged boards come first in the PR, and each flag is written into the `companies.yaml` comment. The flags were tuned on the first review (2026-11-28): they caught all 3 problem boards and flagged 2 of the 98 kept boards.
   - **Remote-open boards** (added 2026-11-28 for the personal feed, §15): a board with no India postings is still accepted when at least 3 of its postings are remote and explicitly open worldwide, APAC or Asia, with no country restriction in the description. A bare "Remote" does not count, because US companies use it for US-only remote. These boards are proposed with the tags `[discovered, remote]`. Boards rejected as `no_india` before this rule existed are checked once more.

**Schedule:** daily at 03:00 IST with a budget of 1,200 boards per platform (≈25 min at 1 request/second). The first full sweep takes about a week (Greenhouse is the longest at 8.3k boards); after that, runs only check new upstream boards and expired verdicts.

**Workday** joins discovery once the native fetcher exists (`POST {tenant}.wdN.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs`, checked live against NVIDIA on 2026-11-27).

### 4.2 Provenance tags

Every row records where it came from, so live data, backfilled data and discovered boards are never mixed silently:

| Field | Where | Values |
|---|---|---|
| `source` | `observations` | `live` (our collector) · `backfill:open-jobs-data` (§5.5) |
| `discovered_via` | `companies.yaml` → `board_runs` | `manual` · `probe-2026-11-27` · `job-board-aggregator@<sha>` |

Metrics default to `source = 'live'`. Backfill rows are opted into explicitly and drawn in a different style on the dashboard ("reconstructed from open-jobs-data").

**Validator job (weekly):** confirms each board returns HTTP 200. A board is marked `dead` after 3 consecutive weekly 404s. It also flags `india_presence` automatically if any posting normalizes to an Indian city. Boards with zero India postings for 90 days are dropped from the India-focused aggregates (but kept in the raw data).

**Discovery helper (CLI):** given a company careers URL, follow redirects and embedded iframes to find `boards.greenhouse.io/<token>`, `jobs.lever.co/<token>`, or `jobs.ashbyhq.com/<board>`, then open a PR to add the board.

---

## 5. Snapshot & diff (core logic)

### 5.1 Tables (DuckDB)

```sql
-- one row per board per run: proves what we did and did not see
board_runs(run_id, board_id, fetched_at, http_status, n_postings, ok BOOLEAN)

-- canonical posting identity
postings(posting_key PRIMARY KEY,         -- f"{platform}:{token}:{native_id}"
         company_slug, platform, native_id,
         title, url, platform_published_at,
         first_seen_at, last_seen_at,
         status,                           -- open | closed
         closed_at, reopen_count,
         fingerprint)                      -- for repost detection (§5.4)

-- append-only lifecycle log (drives every metric)
posting_events(posting_key, event, at, run_id)   -- opened | closed | reopened

-- enrichment (recomputed whenever the rules change; versioned)
posting_attrs(posting_key, city, country, remote_scope, role_family,
              seniority, skills LIST, comp_min, comp_max, comp_currency,
              enrich_version)
```

### 5.2 Diff algorithm (per board, per run)

```
seen_now   = set(posting_keys returned this run)
open_prev  = postings where board = b and status = 'open'

if board_run.ok is False:            # 4xx/5xx/timeout/malformed
    skip diff for this board         # a failed fetch is NEVER read as "all closed"
elif n_postings == 0 and prev_open >= 5:
    mark run suspicious, skip diff   # board emptied in one go: likely an outage or migration
else:
    new       = seen_now - known  → event 'opened'
    returning = seen_now ∩ closed → event 'reopened', reopen_count += 1
    missing   = open_prev - seen_now
    for p in missing:
        p.miss_streak += 1
        if p.miss_streak >= 2:       # grace period: 2 consecutive clean misses
            event 'closed' at p.last_seen_at   # close time = last time we saw it
    for p in seen_now: miss_streak = 0, last_seen_at = now
```

**Why this matters:** the most common way to produce bad trend data is to treat a fetch failure, or one flaky response, as mass closures. The grace period, the failed-run skip, and the "suspicious empty" guard keep that from happening. Each has a unit test.

### 5.3 Idempotency
A run is keyed by `run_id` (UTC date + attempt). Re-running a day replaces that run's `board_runs` rows and events, so a retried GitHub Action never double-counts.

### 5.4 Repost detection
Some companies close and repost the same role to bump it up the listings. `fingerprint = sha1(company_slug | normalized_title | city | seniority)`. An `opened` event whose fingerprint matches a posting closed within the last 30 days is tagged `repost=true`. Reposts are excluded from "new demand" metrics and counted separately (itself an interesting signal).

---

### 5.5 Backfill from open-jobs-data history

[`ConorsCode/open-jobs-data`](https://github.com/ConorsCode/open-jobs-data) commits a daily `data/jobs.csv` snapshot. Its git history holds **116 daily snapshots from 2026-08-03**: 37,642 postings across 378 companies today, of which 1,503 are in India and 925 in Bangalore.

**Import (`hiring-radar backfill open-jobs-data`, one-off, re-runnable):**
1. Walk `git log -- data/jobs.csv` and read one snapshot per UTC day (the last commit of that day).
2. Keep only companies that map to a board in `companies.yaml`, using `(platform, jobId)` → our `native_id`. Companies that don't map are listed in `reports/backfill_unmapped.csv`.
3. Write them as `observations/<date>.parquet` rows with `source = 'backfill:open-jobs-data'` for dates **before** our first live run (2026-11-27). Live data always wins; days we collected ourselves are never overwritten.
4. The diff engine (§5.2) then derives opened, closed and reopened events across the whole period, with the same guards (a company dropping to zero is quarantined, not mass-closed).

**Rules:**
- The upstream code is MIT, but the posting data belongs to the employers. We use backfill rows to compute metrics and never republish them as raw rows in the public dataset.
- Credit open-jobs-data in the README and on the dashboard.
- Its schema has no descriptions, so backfilled postings get enrichment from titles only.

## 6. Enrichment

All rules are data files in `data/rules/` with an `enrich_version`. Changing a rule triggers a backfill, never a silent mix of versions.

### 6.1 Location → city
- Alias table: `bengaluru|bangalore|blr|bengaluru urban|bangalore, karnataka|whitefield|koramangala|hsr` → `Bengaluru`. Same for Hyderabad, Pune, Chennai, Delhi NCR (Gurugram, Noida, New Delhi), Mumbai, and so on.
- State-only values (`"tamil nadu"`) → `city=null, state=TN`, counted in state-level rollups only.
- `remote_scope`: `remote-india` | `remote-global` | `onsite` | `hybrid`, from `workplaceType`/`isRemote` plus title and location text.
- Multi-location postings (Lever `allLocations`, Ashby `secondaryLocations`) are counted **fractionally**: 1/n per city. This avoids inflating city totals.
- Unmatched strings are logged to `reports/unmatched_locations.csv`, the to-do list for the alias table.

### 6.2 Role family & seniority (from title)
- Role families: an **open list** in `data/rules/roles.yaml`. It starts with backend, frontend, fullstack, mobile, data-eng, ML/AI, data-science, devops/SRE/platform, security, QA, embedded, EM, product, design, plus non-tech families (sales, marketing, ops, finance, HR, support). New profiles are added as YAML entries and backfilled (§6 versioning). Anything unmatched is `other`, never dropped.
- Seniority: intern, junior (SDE-1/Associate), mid (SDE-2), senior (SDE-3/Senior), staff+, manager+.
- Approach: ordered regex rules first (transparent and testable). An LLM classifier is used only on titles the regex can't resolve, with the result cached by normalized title, so cost scales with **unique titles**, not postings.

### 6.3 Skills
- A dictionary of about 300 skills with aliases (`k8s→kubernetes`, `golang→go`, `genai|llm|rag→llm`), matched on word boundaries against the title plus the plain-text description.
- Ambiguous tokens (`go`, `r`, `c`, `rust` in non-tech posts) count only when they appear in a tech-context window or in a "requirements" section.
- Evaluate it: hand-label 200 postings and report precision and recall in the README. This one table does more for credibility than anything else in the project.

### 6.4 Compensation
Ashby only, and only when `shouldDisplayCompensationOnJobPostings` is true. Normalize to an annual range in INR, keep the currency, never impute.

---

## 7. Metrics (exact definitions)

| Metric | Definition | Caveat shown on the dashboard |
|---|---|---|
| Active postings | Postings with `status=open` at week end | Postings ≠ headcount; one posting can be several hires |
| New postings | `opened` events in the week, excluding reposts | |
| Closed postings | `closed` events in the week | A closed posting may be filled, cancelled, or frozen |
| **Hiring velocity** | (new − closed) / active at the start of the week | Noisy for companies with fewer than 10 postings; hidden below that |
| **Time open** | Median days from `first_seen_at` to `closed_at`, estimated with **Kaplan–Meier** because still-open postings are right-censored | Proxy for time-to-fill, not the real thing |
| **Freeze signal** | Active postings down ≥ 50% over 4 weeks AND new postings down ≥ 70% over the same period, for companies with ≥ 10 postings at the start | A heuristic; labelled "signal", never "layoff" |
| Skill share | Share of new tech postings mentioning skill S, by city and quarter | Depends on dictionary coverage (§6.3) |
| City share | Fractional posting counts by city (§6.1) | |

Using Kaplan–Meier instead of a naive median is a deliberate portfolio point: a naive median of closed postings is biased toward short-lived roles.

---

## 8. Outputs

1. **Open dataset**, published weekly: `postings.parquet`, `posting_events.parquet`, `posting_attrs.parquet`, `weekly_metrics.parquet`, plus CSV mirrors, a `DATA_DICTIONARY.md`, and the CC BY 4.0 notice. Descriptions are not redistributed (only derived fields), which keeps the dataset small and respects the companies' copyright.
2. **Static dashboard** on GitHub Pages, built with Evidence.dev or Observable Framework (SQL over Parquet, no server). Pages:
   - Overview (active postings and velocity, top movers)
   - Companies (search, per-company timeline)
   - Skills (trends, by city)
   - Cities
   - Freeze watch
   - Method & data quality
3. **Weekly radar digest:** an auto-generated markdown post (top accelerating and freezing companies, rising skills) to Telegram and a blog/README section.
4. **Optional read API** (later): FastAPI over DuckDB, served read-only from the Parquet files.

---

## 9. Operations & data quality

- **Politeness:** 1 request/second per host, sequential per platform; `User-Agent: HiringRadar/0.x (+repo URL)`; one fetch per board per day.
- **Raw archive:** gzip of every raw response per board per day (makes reprocessing possible when parsers or rules change).
- **Run summary** (Telegram + `reports/runs.csv`): boards ok, failed and suspicious; postings opened, closed and reopened; unmatched locations; duration.
- **Guards:** pydantic validation at the boundary (bad records are quarantined, not dropped silently); per-board sanity (§5.2); a global guard that aborts publishing if total active postings move more than 30% day over day without a matching rise in board failures.
- **Dead-man's switch:** the dashboard footer shows "last successful run", and a GitHub Actions failure opens an issue.
- **Tests:** diff state machine (opened, missed once, missed twice, reopened, failed board, emptied board), alias tables, seniority rules, Kaplan–Meier against a known fixture, fetchers recorded against stored JSON.

---

## 10. Legal & ethics

- Uses only public job board APIs that companies publish so their jobs can be found. No login, no anti-bot evasion.
- Recruiter and hiring-manager names that appear in descriptions are never stored in derived data.
- Seed list credited per its license (open-jobs-data MIT; LastRound CC BY 4.0).
- Freeze signals are described as hiring-activity changes, never as claims about layoffs or company health.
- Companies can opt out by opening an issue; they are removed from the public outputs.

---

## 11. Repository layout

```
hiring-radar/
├─ data/
│  ├─ companies.yaml
│  └─ rules/ {cities.yaml, roles.yaml, seniority.yaml, skills.yaml}
├─ src/hiring_radar/
│  ├─ fetchers/ {greenhouse.py, lever.py, ashby.py, base.py}
│  ├─ models.py          # canonical Posting (pydantic)
│  ├─ store.py           # DuckDB schema + upserts
│  ├─ diff.py            # §5 state machine
│  ├─ enrich/ {location.py, role.py, skills.py, comp.py}
│  ├─ metrics.py         # §7 SQL + Kaplan–Meier
│  ├─ publish.py         # parquet/csv release + digest
│  └─ cli.py             # run | discover | validate-boards | backfill
├─ dashboard/            # Evidence.dev / Observable project
├─ tests/
└─ .github/workflows/ {daily.yml, weekly-publish.yml, validate-boards.yml}
```

---

## 12. Milestones

| # | Scope | Done when | Status |
|---|---|---|---|
| M1 | Fetchers (GH/Lever/Ashby), canonical model, Parquet store, 33 seed companies, daily workflow, run log, board health | Daily run stores snapshots; tests pass | ✅ 2026-11-27 |
| M1b | Provenance tags: `source` on observations, `discovered_via` on boards (§4.2) | Columns present from the second live day on | ✅ 2026-11-28 |
| M2 | Discovery (§4.1): aggregator lists → India check → `candidates.csv` → review PR; native Workday fetcher | First discovery PR merged; 150+ India boards tracked | ✅ 2026-11-28 (PR #5; 172 boards by 2026-12-03) |
| M2b | Second domain (finance, §15.1); Workday collected locally (§16.1); Oracle, Eightfold and SuccessFactors fetchers (§16.2–16.3) | Finance feed delivering; 17 finance employers (23 by 2026-12-05) | ✅ 2026-12-03 |
| **M3** | **Diff engine** + lifecycle events (§5.2) **+ backfill import** from open-jobs-data (§5.5) | State-machine tests pass; events back to 2026-08-03 for mapped companies | Next |
| M4 | Enrichment (city, role, seniority, skills) + 200-posting eval | Precision/recall table in README | |
| M5 | Metrics + Kaplan–Meier + Evidence.dev dashboard + first public dataset release | Dashboard live on Pages | |
| M6 | Scale to 300+ boards, weekly digest, storage move off git (HF/R2) | 4 consecutive weekly releases | |
| M7 (opt.) | SmartRecruiters/Workable fetchers, read API, LLM title classifier | | |

Discovery comes before the diff engine because history can't be backfilled for boards we aren't tracking: every week a company is missing from `companies.yaml` is a week of live history lost (the open-jobs-data backfill covers only its 378 companies).

The history is the product, so **start the daily cron at M1** even before the diff engine exists. Stored snapshots let M3–M5 be computed back to day one.

---

## 13. Decisions (2026-11-27)

1. **Public repo from day one.** The commit and data history is part of the portfolio.
2. **Dashboard: Evidence.dev** (SQL + markdown over Parquet; quickest path to M5).
3. **Keep every role, including non-tech.** The role taxonomy is an open, data-driven list (`data/rules/roles.yaml`): adding a job profile is a YAML entry plus a backfill, with no code change. Nothing is dropped at ingest.
4. **Separate repo** (`hiring-radar`); `http.py` copied from Blr-Watch.

## 14. M1 implementation notes

- **Storage as built:** Parquet files on an orphan `data` branch (not a DuckDB file), queried with DuckDB 2.x:
  - `observations/<date>.parquet` (~400 KB/day for 33 boards / 5.5k postings, without description text).
  - `descriptions/<date>.parquet`: content-addressed by SHA-1 and written only on first sighting (5.7 MB on day one, then only new text).
  - `board_runs/<date>.parquet`.
  At about 300 boards, expect roughly 4 MB/day of observations; compact them into monthly files once the branch passes about 1 GB.
- **First live run (2026-11-27):** 33/33 boards ok, 5,553 postings, 49.5 s at 1 request/second per host.
- **Compensation:** Ashby's `summaryComponents[compensationType=Salary]` is parsed; in practice almost no India postings publish it (1 of 286 on day one).

## 15. Personal feed (decided 2026-11-28)

The owner's goal comes first: a daily alert of **new jobs they can act on**. The public dataset is a by-product.

- **Segments** (`match.py`):
  - `india`: on-site or hybrid in the profile's cities, or remote anywhere in India.
  - `remote-global`: remote and open to India. This excludes "Remote – US" and any description that requires US, UK or EU residence or work authorization.
  - `gig`: contract, freelance, part-time or hourly work, or a board tagged `gig`. It must also be open to India.
- **Scoring is explainable.** Every point comes with a reason that appears in the alert:
  - a role keyword in the title, which is required;
  - required years compared with the profile range (too senior is dropped);
  - "Senior" in the title is a penalty;
  - each profile skill found in the description adds points;
  - stated pay adds points, and stated pay below the floor drops the job.
  - Excluded titles (Staff, Principal, Lead, Manager, QA and so on) are dropped.
  - The same title at the same company counts once.
- **New** means first seen today on a board tracked before today. A newly added board doesn't flood the feed (`--backlog` shows everything).
- **Privacy:** the profile lives in a gitignored `profile.yaml` locally and the `PROFILE_YAML` secret in CI. CI logs show only counts, because Actions logs of a public repo are public. The digest goes to Telegram.
- **Sources added for the remote and gig segments (2026-11-28):**
  - Remote job boards: Himalayas (India-eligible search, about 6.9k jobs, about 350 pages at 1.5 s, about 11 min), Jobicy (`india`, `anywhere`), Remote OK and Remotive.
  - Each feed is one board with many companies (`company_name` per posting), tagged `aggregator`.
  - Their terms allow reuse with credit and a link back, so `url` is always the board's own job page.
  - Gig and AI-data boards: Meridial (unblocked, tagged `gig`), xAI (AI Tutor roles posted as "Temporary"), Mercor, Invisible, Toloka, Scale AI and others.
  - Mercor's and Outlier's own task marketplaces have no public API, so they are not scraped.
- **Gig domain filter:** a title that matches only the gig role must also name a profile `gig_domains` word (coding, Python, SQL, data and so on). The marketplaces post hundreds of language, medicine and voice projects.
- **Next steps:** discovery should also accept boards that post remote-global jobs, not only India jobs. Then Workday for the GCCs.

### 15.1 Second profile and domain: finance (2026-12-03)

A second person's feed, for finance-operations roles (AP/AR, record-to-report, reporting, IB operations). It runs **in parallel with the tech radar and does not overlap with it**:

- **Boards:** `data/companies.finance.yaml`, separate from `data/companies.yaml`. A company already tracked as tech is not repeated there.
- **State:** `state/finance/` on the data branch (its own observations, descriptions, board runs and health). Tech metrics and the tech feed read only `state/` top-level tables, so finance postings never enter them.
- **Matching reads both snapshots.** The finance feed passes `--state state/finance` and `--state state` (each with its board list), so finance roles at companies tracked as tech (State Street, Target, Razorpay…) reach it too. It only reads; no board is fetched twice and nothing is written across domains. A snapshot missing for the day is skipped with a warning.
- **Profile:** `profiles/finance.yaml` locally (gitignored; `profiles/finance.example.yaml` is the committed template) and the `PROFILE_YAML_FINANCE` secret in CI. `inherit_roles: false` makes its `roles` replace the default tech roles instead of merging. `label` names the feed in the Telegram header.
- **Delivery:** `TELEGRAM_CHAT_ID_FINANCE` (same bot) and `SHEET_WEBHOOK_URL_FINANCE` / `SHEET_SECRET_FINANCE` / `SHEET_URL_FINANCE` for a separate Google Sheet running `scripts/sheet_sync.gs`. All are optional: while unset, the job runs and logs counts only.
- **CI:** a separate `finance` job in `daily.yml` (`needs: collect`, `if: always()`), on its own runner, so it has its own IP and Workday budget and runs even if the tech job failed.

## 16. Workday career sites (GCCs)

### 16.3 Refusals: what we do and don't do (2026-12-03)

When a source refuses us, we look for a route the site itself offers to automated clients, and we check robots.txt before using it. We never fake browser headers, rotate IPs or proxies, scrape behind a login, or use any path that robots.txt disallows.

- **Workday refuses GitHub's runners.** Its boards are collected from the owner's PC instead (§16.1).
- **Morgan Stanley (Eightfold).** The old `/api/apply/v2/jobs` endpoint answers "Not authorized for PCSX": the site has moved to Eightfold's newer search, and its own careers page uses `/api/pcsx/search`. robots.txt allows both `/api/pcsx` and `/api/apply`. `fetchers/eightfold.py` uses `/api/pcsx/search` with `location=India`, 10 jobs per page and a 1 s pause.
- **HSBC (SAP SuccessFactors, `apply.careers.hsbc.com`).** robots.txt disallows `/services/`, where the RSS feeds live, so they are not used. `fetchers/successfactors.py` reads `/sitemap.xml` instead, which robots.txt allows: one request a day. India jobs are the URLs ending in an Indian state code and a 6-digit PIN code, and titles are rebuilt from the URL words. (One RSS request was made by hand on 2026-12-03 before robots.txt was read; it is not used.)

### 16.2 Oracle Recruiting Cloud (2026-12-03)

Banks such as Goldman Sachs and JPMorgan run their careers sites on Oracle Recruiting Cloud. Those sites call a public, unauthenticated search API: `GET https://<host>/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&finder=findReqs;siteNumber=<site>,...`.

- `fetchers/oracle.py` uses a token of the form `<host>.oraclecloud.com/<site>`. It asks once for the location facets, then pages through only the country facet "India", 25 jobs per page with a 1 s pause between pages.
- The list includes a short description, which is used for skill matching. Full descriptions are not fetched (that would cost one request per job).
- An unknown site number answers 400, which is treated as not found.
- To find a company's host and site number, open its careers page; apply links contain `.../hcmUI/CandidateExperience/<lang>/sites/<site>`.
- First boards: Goldman Sachs `hdpc.fa.us2.oraclecloud.com/LateralHiring` (135 India jobs) and JPMorgan `jpmc.fa.oraclecloud.com/CX_1001` (251).
- Other banks checked on 2026-12-03:
  - Wells Fargo is on Workday's shared host. The Workday fetcher now accepts `wdN.myworkdaysite/<tenant>/<site>` tokens, e.g. `wd1.myworkdaysite/wf/WellsFargoJobs`.
  - Deutsche Bank is on Workday (`db.wd3/DBWebsite`).
  - HSBC's system could not be confirmed.
  - Morgan Stanley's Eightfold job API refuses automated reads ("Not authorized"), so it is left out.

### 16.1 Workday is collected locally (2026-12-03)

Workday refuses GitHub's runners: from 2026-11-30 on, all 23 tech Workday boards failed in CI every day with 429s and the circuit breaker, and the same happened in the `verify-boards` runs. Slower pacing does not help, because the refusal applies to the runners' shared cloud network, not to how fast we ask. Rotating IPs to get around it was ruled out.

- CI runs `hiring-radar run --skip-platforms workday` for both domains.
- `scripts/local_workday.ps1` runs on the owner's PC every day at 06:00 IST, before CI. It is a Windows scheduled task (`scripts/register_local_workday.ps1`), runs only while the owner is signed in, and catches up if the PC was off at 06:00. It collects only the Workday boards, about 27, sequentially with the usual pacing, into `workday/` (tech) and `finance-workday/` (finance) on the data branch, and pushes them with the owner's git credentials.
- The matchers read these folders alongside the CI snapshots (`matches` takes repeated `--state`). If the PC was off, that day's Workday snapshot is missing and is skipped with a warning. Its jobs are not lost: the Sheet sync covers every open match, and the next run's "new" compares against all earlier days.
- Both CI commit steps and the local script pull with rebase before pushing, and retry. They write different folders, so a rebase cannot conflict.

Added 2026-11-28. Many global companies' India centres (GCCs) hire through Workday, which none of the Greenhouse, Lever or Ashby boards cover. The fetcher (`fetchers/workday.py`) reads the public JSON behind `<tenant>.wdN.myworkdayjobs.com/<site>`. The board token is `<tenant>.wdN/<site>`.

- **India only.** The first request reads the site's facets. The fetcher selects the country value "India" and pages through only those jobs, 20 per page. Sites without a country facet (NVIDIA, Intel, PayPal) fall back to the Indian values of a city-level location facet. Multi-location jobs whose first location is abroad are kept and labelled "X (+ India, N locations)".
- **No descriptions.** Descriptions cost one request per job, so matching uses titles and locations only.
- **Throttling.** Workday throttles per client IP across all tenants. In the first live probe (35 sites from a residential IP), about half of all requests got a 429 even when spaced seconds apart, and 10 sites were refused for the whole of their ~160 s of retries. Requests are 2 s apart, 429s are retried 5 times with backoff starting at 5 s, and each board has a 7-minute budget. After 2 boards in a row fail on 429s, the rest are skipped for the day (circuit breaker). All Workday boards together get 25 minutes per run (`RUN_BUDGET_S`); boards left after that are skipped for the day, so boards with the most Bengaluru jobs come first in `companies.yaml`. Past the budget the board fails for the day instead of storing a partial list, which would read as jobs closing. "New" compares against all earlier days, so a missed day only delays jobs; it never re-announces them.
- **Seed list.** It holds only sites verified live with India jobs (23 on 2026-11-28; NXP, Philips and Broadcom were throttled every time, and Red Hat has no usable location facet). Add more by hand: the upstream discovery lists don't include Workday.

## 17. Google Sheet tracker

Added 2026-11-28. The Telegram digest shows each job once, and the sheet is where you go back to it. It is a private Google Sheet in the user's own Drive, with an Apps Script web app (`scripts/sheet_sync.gs`) that the daily run POSTs to, authenticated by a shared secret.

- **What the run sends.** Every open match (the backlog, not only today's new ones) goes to the sheet. New jobs are appended with Status `new`. Existing rows get Last seen, score and pay refreshed, and Status and Notes are never overwritten. Rows that stop appearing get a `Closed` date, which clears if the job comes back; a board that failed for a day can briefly close its jobs.
- **Feedback.** Any status other than `new` (interested, applied, interviewing, offer, rejected, not interested) keeps that job out of later Telegram digests. The script returns those keys in its reply.
- **Safety.** Text that starts with `=`, `+`, `-` or `@` is written as plain text, so a scraped title can't become a formula. If the sheet sync fails, it logs a warning and the digest still goes out. Logs show counts only.
- **Secrets.** `SHEET_WEBHOOK_URL`, `SHEET_SECRET` and `SHEET_URL` (the link in the digest). While they are unset, the step is skipped.

### 17.1 Dashboard tab

`buildDashboard()` in the Apps Script builds a Dashboard tab made only of formulas over the Matches tab, so it updates as the daily sync adds rows. It has five panels:
1. **Action queue:** the top 15 open jobs still marked `new`, by score.
2. **Funnel:** reviewed → applied → interviews → offers, with the conversion at each step.
3. **Follow-ups due:** applied or interviewing jobs whose status hasn't changed for 10+ days, or whose job has closed. This relies on `Status date`, which the `onEdit` simple trigger stamps whenever Status is changed by hand.
4. **Skills in demand:** for each profile skill, how many open matches mention it. It counts a hidden `Skills` column holding every matched skill, because the Why text lists only the first 6.
5. **New matches per day**, by segment, over the last 30 days.

The columns Status date, URL and Skills are appended after Key, so rows written by the first version keep their positions. The first sync day (2026-11-28) loaded the whole backlog, so it shows as a spike in panel 5.
