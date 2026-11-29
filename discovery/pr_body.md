Automated discovery from [Riley-Dorrington/job-board-aggregator](https://github.com/Riley-Dorrington/job-board-aggregator) (`job-board-aggregator@a72144a0e21d`).

Proposes **80** boards with at least 3 India postings or 3 remote postings open worldwide/APAC (tagged `remote`).

**6 flagged for a closer look** (listed first). Flags are hints, not verdicts:
- `mass-posting`: 1000+ open postings: compare with company size (ghost or evergreen posts?)
- `staffing-name`: name or board token looks like a recruiter or staffing firm
- `staffing-text`: descriptions read like a staffing firm ("for our client", contract-to-hire, payroll)

Review before merging:
- fix company names guessed from board tokens
- merge duplicates (one company, several boards) into a single entry
- to reject a board, delete its line here **and** add `platform:token` to `data/discovery_blocklist.txt` so it isn't proposed again

| company (guess) | board | India | Bengaluru | remote-open | total | flags |
|---|---|---|---|---|---|---|
| Jobgether | `lever:jobgether` | 164 | 0 | 0 | 3621 | `mass-posting` |
| Burson | `greenhouse:bursonglobalcareers` | 26 | 4 | 0 | 191 | `staffing-text` |
| Codal | `greenhouse:codalinc` | 8 | 0 | 0 | 22 | `staffing-text` |
| Code and Theory | `greenhouse:codeandtheory` | 5 | 5 | 0 | 47 | `staffing-text` |
| Axiom Talent Platform | `greenhouse:axiomtalentplatform` | 0 | 0 | 12 | 207 | `staffing-name` |
| Carvana | `greenhouse:carvana` | 0 | 0 | 21 | 1552 | `mass-posting` |
| Lilt Production | `ashby:lilt-production` | 158 | 0 | 1 | 455 |  |
| Capco | `greenhouse:capco` | 140 | 76 | 0 | 710 |  |
| Gohighlevel | `lever:gohighlevel` | 68 | 0 | 0 | 96 |  |
| Extremenetworks | `lever:extremenetworks` | 37 | 30 | 0 | 70 |  |
| Cohere Health | `greenhouse:coherehealth` | 29 | 0 | 0 | 54 |  |
| Celonis | `greenhouse:celonis` | 26 | 26 | 0 | 256 |  |
| ‎ConnectWise | `greenhouse:connectwise` | 26 | 6 | 0 | 58 |  |
| Cloudflare | `greenhouse:cloudflare` | 25 | 0 | 0 | 532 |  |
| Getwingapp | `lever:getwingapp` | 23 | 3 | 0 | 386 |  |
| Lumilens | `ashby:lumilens` | 20 | 20 | 0 | 161 |  |
| Jumpcloud | `lever:jumpcloud` | 16 | 16 | 0 | 34 |  |
| Cognite - AI for Industry | `greenhouse:cognite` | 15 | 15 | 0 | 62 |  |
| Ion | `lever:ion` | 15 | 1 | 0 | 102 |  |
| Keyloop | `lever:keyloop` | 15 | 0 | 0 | 52 |  |
| Cleo (India) | `greenhouse:cleoindia` | 14 | 14 | 0 | 14 |  |
| CloudSEK | `greenhouse:cloudsek` | 14 | 14 | 0 | 18 |  |
| Endpointclinical | `lever:endpointclinical` | 13 | 7 | 0 | 22 |  |
| Conga | `greenhouse:conga` | 12 | 12 | 0 | 47 |  |
| Kong | `ashby:kong` | 11 | 7 | 0 | 121 |  |
| Lyric | `ashby:lyric` | 11 | 10 | 0 | 20 |  |
| Galepartners | `lever:galepartners` | 11 | 11 | 0 | 11 |  |
| Commvault | `greenhouse:commvault` | 10 | 8 | 0 | 58 |  |
| Entrata | `lever:entrata` | 10 | 0 | 0 | 27 |  |
| Junipersquare | `ashby:junipersquare` | 9 | 3 | 0 | 49 |  |
| ChargePoint | `greenhouse:chargepoint` | 9 | 4 | 0 | 38 |  |
| Conviva | `greenhouse:conviva` | 9 | 9 | 0 | 19 |  |
| CommerceIQ | `greenhouse:commerceiq` | 8 | 8 | 0 | 14 |  |
| Contentstack | `greenhouse:contentstack` | 7 | 1 | 1 | 12 |  |
| Gushwork | `lever:gushwork` | 7 | 7 | 0 | 11 |  |
| Hinge Health | `ashby:hinge-health` | 6 | 6 | 0 | 83 |  |
| Hirehangar | `ashby:hirehangar` | 6 | 0 | 0 | 118 |  |
| ClearView Healthcare Partners | `greenhouse:clearviewhealthcarepartners` | 6 | 0 | 0 | 25 |  |
| ClinChoice | `greenhouse:clinchoice` | 6 | 4 | 1 | 65 |  |
| Convera | `greenhouse:convera` | 6 | 0 | 0 | 49 |  |
| Floqast | `lever:floqast` | 6 | 0 | 0 | 40 |  |
| Josys | `ashby:josys` | 5 | 5 | 0 | 19 |  |
| Fireworkhq | `lever:fireworkhq` | 5 | 0 | 0 | 22 |  |
| Kenko | `lever:kenko` | 5 | 5 | 0 | 5 |  |
| Lgads | `ashby:lgads` | 4 | 4 | 0 | 14 |  |
| Emma Sleep | `lever:emma-sleep` | 4 | 0 | 0 | 73 |  |
| Findem | `lever:findem` | 4 | 4 | 0 | 7 |  |
| Firemon | `lever:firemon` | 4 | 1 | 0 | 17 |  |
| Loopio | `ashby:loopio` | 3 | 0 | 0 | 14 |  |
| Energyrecovery | `lever:energyrecovery` | 3 | 0 | 0 | 4 |  |
| Factor | `lever:factor` | 3 | 3 | 0 | 13 |  |
| Greenlight | `lever:greenlight` | 3 | 3 | 0 | 13 |  |
| Alpaca | `greenhouse:alpaca` | 2 | 0 | 26 | 68 |  |
| Deepgram | `ashby:deepgram` | 1 | 0 | 4 | 40 |  |
| Chainguard | `greenhouse:chainguard` | 1 | 0 | 4 | 104 |  |
| Alan | `ashby:alan` | 0 | 0 | 28 | 140 |  |
| Breakmark | `ashby:breakmark` | 0 | 0 | 11 | 52 |  |
| Camunda | `ashby:camunda` | 0 | 0 | 3 | 53 |  |
| Centreforeffectivealtruism | `ashby:centreforeffectivealtruism` | 0 | 0 | 3 | 3 |  |
| Clipboard | `ashby:clipboard` | 0 | 0 | 5 | 32 |  |
| Dash0 | `ashby:dash0` | 0 | 0 | 3 | 6 |  |
| Flipper | `ashby:flipper` | 0 | 0 | 3 | 5 |  |
| Gradient | `ashby:gradient` | 0 | 0 | 5 | 5 |  |
| Holywater | `ashby:holywater` | 0 | 0 | 4 | 24 |  |
| Improbable | `ashby:improbable` | 0 | 0 | 4 | 4 |  |
| Livekit | `ashby:livekit` | 0 | 0 | 5 | 30 |  |
| Altana | `greenhouse:altanaai` | 0 | 0 | 6 | 32 |  |
| Amplemarket | `greenhouse:amplemarket` | 0 | 0 | 7 | 15 |  |
| Aptos | `greenhouse:aptoslabs` | 0 | 0 | 3 | 7 |  |
| BlackSky | `greenhouse:blacksky` | 0 | 0 | 5 | 39 |  |
| Canonical | `greenhouse:canonical` | 0 | 0 | 10 | 319 |  |
| Clever | `greenhouse:clever` | 0 | 0 | 7 | 9 |  |
| Collegium Pharmaceutical | `greenhouse:collegiumpharma` | 0 | 0 | 5 | 6 |  |
| MetaMask | `greenhouse:consensys` | 0 | 0 | 10 | 12 |  |
| Certik | `lever:certik` | 0 | 0 | 3 | 28 |  |
| Coinmarketcap | `lever:coinmarketcap` | 0 | 0 | 8 | 8 |  |
| Cscgeneration 2 | `lever:cscgeneration-2` | 0 | 0 | 3 | 452 |  |
| Distru | `lever:distru` | 0 | 0 | 3 | 5 |  |
| Futureof Life | `lever:futureof-life` | 0 | 0 | 3 | 11 |  |
| Gate | `lever:gate` | 0 | 0 | 24 | 24 |  |

Run stats: `{"upstream": "job-board-aggregator@a72144a0e21d", "checked_this_run": 3600, "by_status": {"no_india": 2528, "accepted": 80, "not_found": 865, "empty": 127}, "accepted_total": 181, "remaining_unchecked": {"greenhouse": 6494, "lever": 2338, "ashby": 1517}, "proposed": 80}`
