Automated discovery from [Riley-Dorrington/job-board-aggregator](https://github.com/Riley-Dorrington/job-board-aggregator) (`job-board-aggregator@c8a1e38312fc`).

Proposes **101** boards with at least 3 India postings. Review before merging:
- fix company names guessed from board tokens
- merge duplicates (one company, several boards) into a single entry
- to reject a board, delete its line here **and** add `platform:token` to `data/discovery_blocklist.txt` so it isn't proposed again

| company (guess) | board | India | Bengaluru | total |
|---|---|---|---|---|
| Brillio 2 | `lever:brillio-2` | 164 | 131 | 212 |
| Meridial | `greenhouse:agency` | 51 | 0 | 827 |
| Beghouconsulting | `lever:beghouconsulting` | 38 | 11 | 55 |
| Anaplan | `greenhouse:anaplan` | 34 | 0 | 133 |
| Arcana Analytics | `greenhouse:arcanaanalytics` | 29 | 29 | 29 |
| AlphaSense | `greenhouse:alphasense` | 26 | 8 | 165 |
| AlphaSense India | `greenhouse:alphasenseindia` | 26 | 8 | 26 |
| Bjakcareer | `ashby:bjakcareer` | 24 | 0 | 1581 |
| Dozee | `lever:dozee` | 24 | 14 | 32 |
| Drivetrain | `lever:drivetrain` | 24 | 0 | 37 |
| Addepar | `greenhouse:addepar1` | 21 | 0 | 119 |
| Dnb | `lever:dnb` | 20 | 1 | 93 |
| G2 | `ashby:g2` | 19 | 16 | 44 |
| Cargo Partner | `lever:cargo-partner` | 18 | 1 | 80 |
| Astera Labs | `greenhouse:asteralabs` | 17 | 16 | 181 |
| Avathon | `greenhouse:avathon` | 17 | 17 | 55 |
| Bureau | `ashby:bureau` | 16 | 13 | 17 |
| Agoda | `greenhouse:agoda` | 16 | 0 | 328 |
| Arcesium LLC | `greenhouse:arcesiumllc` | 16 | 14 | 44 |
| AST SpaceMobile | `greenhouse:astspacemobile` | 16 | 0 | 274 |
| Bitwarden | `greenhouse:bitwarden` | 16 | 0 | 40 |
| Bottomline | `greenhouse:bottomlinetechnologies` | 16 | 0 | 45 |
| Acceldata | `lever:acceldata` | 16 | 16 | 41 |
| Appian Corporation | `greenhouse:appian` | 15 | 0 | 158 |
| Axi | `greenhouse:axicorpfinancialservicesptyltd` | 15 | 14 | 31 |
| Handshake | `ashby:handshake` | 14 | 0 | 71 |
| AiDASH, Inc. | `greenhouse:aidashinc` | 12 | 8 | 22 |
| BitGo | `greenhouse:bitgo` | 12 | 0 | 60 |
| 6sense | `greenhouse:6sense` | 11 | 11 | 36 |
| Acurus Solutions Private Limited | `greenhouse:acurussolutions` | 11 | 0 | 11 |
| Inizio Ignite | `greenhouse:ashfieldadvisory` | 11 | 0 | 19 |
| Blink Health | `greenhouse:blinkhealth` | 11 | 0 | 63 |
| Cin7 | `lever:cin7` | 11 | 0 | 17 |
| Coupa | `lever:coupa` | 11 | 7 | 42 |
| Airwallex | `ashby:airwallex` | 10 | 10 | 502 |
| 66degrees | `greenhouse:66degrees` | 10 | 3 | 19 |
| Abnormal | `greenhouse:abnormalsecurity` | 10 | 10 | 83 |
| AirTrunk | `greenhouse:airtrunk` | 10 | 0 | 69 |
| Amtech Software | `greenhouse:amtechsoftware` | 10 | 10 | 13 |
| Balbix | `lever:balbix` | 10 | 1 | 11 |
| Cyberhaven | `ashby:cyberhaven` | 9 | 7 | 37 |
| Bpmcpa | `lever:bpmcpa` | 9 | 9 | 49 |
| Amperos | `ashby:amperos` | 8 | 0 | 21 |
| Coram Ai | `ashby:coram-ai` | 8 | 8 | 41 |
| Harvey | `ashby:harvey` | 8 | 8 | 387 |
| Baya Systems | `greenhouse:bayasystems` | 8 | 8 | 25 |
| Britive | `greenhouse:britive` | 8 | 8 | 14 |
| Aeva | `lever:aeva` | 8 | 8 | 50 |
| Aleph | `lever:aleph` | 8 | 0 | 178 |
| Aspora | `ashby:aspora` | 7 | 7 | 11 |
| Elevenlabs | `ashby:elevenlabs` | 7 | 0 | 108 |
| Anthropic | `greenhouse:anthropic` | 7 | 7 | 634 |
| AppViewX | `greenhouse:appviewx` | 7 | 2 | 18 |
| Billtrust India Careers | `greenhouse:billtrust1` | 7 | 0 | 7 |
| Ivanti | `greenhouse:a3c41b8b71eff8c4` | 6 | 2 | 15 |
| Abacus Insights | `greenhouse:abacusinsights` | 6 | 0 | 16 |
| Apollo.io | `greenhouse:apolloio` | 6 | 6 | 45 |
| ArmorCode Inc. | `greenhouse:armorcode` | 6 | 6 | 11 |
| Aviatrix | `greenhouse:aviatrix` | 6 | 6 | 19 |
| Aeratechnology | `lever:aeratechnology` | 6 | 0 | 20 |
| Cyara | `lever:cyara` | 6 | 0 | 11 |
| Cyderes | `lever:cyderes` | 6 | 6 | 8 |
| 3Y Health | `ashby:3y-health` | 5 | 5 | 39 |
| Anyscale | `ashby:anyscale` | 5 | 5 | 24 |
| Coderabbit | `ashby:coderabbit` | 5 | 5 | 60 |
| Cursor | `ashby:cursor` | 5 | 4 | 87 |
| AlphaGrep Securities | `greenhouse:alphagrepsecurities` | 5 | 1 | 12 |
| Azurity Pharmaceuticals - India | `greenhouse:azuritypharmaceuticalsindia` | 5 | 0 | 5 |
| Black Duck Software, Inc. | `greenhouse:blackduck` | 5 | 5 | 42 |
| Blenheim Chalcot India | `greenhouse:blenheimchalcotindia` | 5 | 0 | 5 |
| Bloomreach | `greenhouse:bloomreach` | 5 | 0 | 56 |
| Appzen | `lever:appzen` | 5 | 0 | 15 |
| Cagents | `lever:cagents` | 5 | 0 | 96 |
| Egen | `lever:egen` | 5 | 0 | 22 |
| Elfbeauty | `lever:elfbeauty` | 5 | 0 | 62 |
| Adaption | `ashby:adaption` | 4 | 0 | 12 |
| Altimate | `ashby:altimate` | 4 | 4 | 6 |
| Ciroos | `ashby:ciroos` | 4 | 4 | 7 |
| Commure | `ashby:commure` | 4 | 1 | 72 |
| Demandbase | `ashby:demandbase` | 4 | 0 | 13 |
| Hackerone | `ashby:hackerone` | 4 | 0 | 13 |
| AKKO | `greenhouse:akko` | 4 | 0 | 8 |
| AppsFlyer | `greenhouse:appsflyer` | 4 | 4 | 52 |
| Atari | `greenhouse:atariinc` | 4 | 0 | 22 |
| Brevo | `lever:brevo` | 4 | 0 | 19 |
| Cambiumnetworks | `lever:cambiumnetworks` | 4 | 4 | 4 |
| Clovirtualfashion | `lever:clovirtualfashion` | 4 | 4 | 43 |
| Cprime | `lever:cprime` | 4 | 0 | 7 |
| Dexcarehealth | `lever:dexcarehealth` | 4 | 4 | 4 |
| Articul8 | `ashby:articul8` | 3 | 3 | 20 |
| Broccoli | `ashby:broccoli` | 3 | 3 | 21 |
| Bullpen Talent | `ashby:bullpen-talent` | 3 | 0 | 10 |
| Cognition | `ashby:cognition` | 3 | 0 | 120 |
| Cube | `ashby:cube` | 3 | 3 | 16 |
| Diagrid | `ashby:diagrid` | 3 | 3 | 7 |
| Acumen | `greenhouse:acumen` | 3 | 2 | 9 |
| Aiviq - UK | `greenhouse:aiviq` | 3 | 0 | 5 |
| Brandtech+ | `greenhouse:brandtechplus` | 3 | 0 | 16 |
| Azul | `lever:azul` | 3 | 3 | 15 |
| Crypto | `lever:crypto` | 3 | 3 | 94 |
| Doxel | `lever:doxel` | 3 | 3 | 15 |

Run stats: `{"upstream": "job-board-aggregator@c8a1e38312fc", "checked_this_run": 3600, "by_status": {"not_found": 1497, "no_india": 1725, "accepted": 101, "empty": 277}, "accepted_total": 101, "remaining_unchecked": {"greenhouse": 7114, "lever": 3161, "ashby": 1957}, "proposed": 101}`
