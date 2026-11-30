Automated discovery from [Riley-Dorrington/job-board-aggregator](https://github.com/Riley-Dorrington/job-board-aggregator) (`job-board-aggregator@10ae0e84f641`).

Proposes **199** boards with at least 3 India postings or 3 remote postings open worldwide/APAC (tagged `remote`).

**10 flagged for a closer look** (listed first). Flags are hints, not verdicts:
- `mass-posting`: 1000+ open postings: compare with company size (ghost or evergreen posts?)
- `staffing-name`: name or board token looks like a recruiter or staffing firm
- `staffing-text`: descriptions read like a staffing firm ("for our client", contract-to-hire, payroll)

Review before merging:
- fix company names guessed from board tokens
- merge duplicates (one company, several boards) into a single entry
- to reject a board, delete its line here **and** add `platform:token` to `data/discovery_blocklist.txt` so it isn't proposed again

| company (guess) | board | India | Bengaluru | remote-open | total | flags |
|---|---|---|---|---|---|---|
| Paytmpayments | `lever:paytmpayments` | 771 | 72 | 0 | 1151 | `mass-posting` |
| Jobgether | `lever:jobgether` | 164 | 0 | 0 | 3621 | `mass-posting` |
| Ensono | `greenhouse:ensono` | 35 | 5 | 0 | 78 | `staffing-text` |
| Riveron | `ashby:riveron` | 31 | 25 | 0 | 59 | `staffing-text` |
| Burson | `greenhouse:bursonglobalcareers` | 26 | 4 | 0 | 191 | `staffing-text` |
| Codal | `greenhouse:codalinc` | 8 | 0 | 0 | 22 | `staffing-text` |
| Code and Theory | `greenhouse:codeandtheory` | 5 | 5 | 0 | 47 | `staffing-text` |
| Equal Experts | `greenhouse:equalexperts` | 4 | 4 | 0 | 16 | `staffing-text` |
| Axiom Talent Platform | `greenhouse:axiomtalentplatform` | 0 | 0 | 12 | 207 | `staffing-name` |
| Carvana | `greenhouse:carvana` | 0 | 0 | 21 | 1552 | `mass-posting` |
| Lilt Production | `ashby:lilt-production` | 158 | 0 | 1 | 455 |  |
| Capco | `greenhouse:capco` | 140 | 76 | 0 | 710 |  |
| Gohighlevel | `lever:gohighlevel` | 68 | 0 | 0 | 96 |  |
| Omnidesigntech | `lever:omnidesigntech` | 38 | 35 | 0 | 56 |  |
| Ethos Life | `greenhouse:ethoslife` | 37 | 37 | 0 | 72 |  |
| Extremenetworks | `lever:extremenetworks` | 37 | 30 | 0 | 70 |  |
| Coupang | `greenhouse:coupang` | 36 | 35 | 0 | 666 |  |
| Emergent Labs | `greenhouse:emergentlabsinc` | 35 | 35 | 0 | 38 |  |
| Fictiv | `greenhouse:fictiv` | 34 | 29 | 0 | 97 |  |
| Netgear | `ashby:netgear` | 32 | 16 | 0 | 52 |  |
| Opengov | `ashby:opengov` | 30 | 0 | 0 | 90 |  |
| Cohere Health | `greenhouse:coherehealth` | 29 | 0 | 0 | 54 |  |
| Energy Exemplar | `greenhouse:energyexemplarllc` | 27 | 9 | 0 | 48 |  |
| Celonis | `greenhouse:celonis` | 26 | 26 | 0 | 256 |  |
| ‎ConnectWise | `greenhouse:connectwise` | 26 | 6 | 0 | 58 |  |
| Cloudflare | `greenhouse:cloudflare` | 25 | 0 | 0 | 532 |  |
| Fivetran | `greenhouse:fivetran` | 25 | 25 | 9 | 200 |  |
| Coupang Internal | `greenhouse:coupanginternal` | 24 | 24 | 0 | 421 |  |
| Mactores | `lever:mactores` | 24 | 0 | 0 | 27 |  |
| Getwingapp | `lever:getwingapp` | 23 | 3 | 0 | 386 |  |
| Lumilens | `ashby:lumilens` | 20 | 20 | 0 | 161 |  |
| Five9 | `greenhouse:five9` | 20 | 12 | 0 | 84 |  |
| Portagepointpartners | `lever:portagepointpartners` | 19 | 0 | 0 | 46 |  |
| eClinical Solutions | `greenhouse:eclinicalsolutions` | 17 | 17 | 0 | 27 |  |
| Fresh Prints | `greenhouse:freshprints` | 17 | 0 | 0 | 27 |  |
| Jumpcloud | `lever:jumpcloud` | 16 | 16 | 0 | 34 |  |
| Levelai | `lever:levelai` | 16 | 11 | 0 | 19 |  |
| Nightfall Ai | `ashby:nightfall-ai` | 15 | 15 | 0 | 24 |  |
| Cognite - AI for Industry | `greenhouse:cognite` | 15 | 15 | 0 | 62 |  |
| DeepIntent | `greenhouse:deepintent` | 15 | 0 | 0 | 22 |  |
| Galaxy | `greenhouse:galaxydigitalservices` | 15 | 0 | 0 | 51 |  |
| Ion | `lever:ion` | 15 | 1 | 0 | 102 |  |
| Keyloop | `lever:keyloop` | 15 | 0 | 0 | 52 |  |
| Nium | `lever:nium` | 15 | 4 | 0 | 37 |  |
| Signoz | `ashby:signoz` | 14 | 0 | 0 | 15 |  |
| Cleo (India) | `greenhouse:cleoindia` | 14 | 14 | 0 | 14 |  |
| CloudSEK | `greenhouse:cloudsek` | 14 | 14 | 0 | 18 |  |
| EnCharge AI | `greenhouse:enchargeai36` | 14 | 8 | 0 | 25 |  |
| Ethernovia, Inc. | `greenhouse:ethernovia` | 14 | 0 | 0 | 31 |  |
| Openai | `ashby:openai` | 13 | 7 | 0 | 877 |  |
| DigitalOcean | `greenhouse:digitalocean98` | 13 | 8 | 0 | 121 |  |
| DoorDash India | `greenhouse:doordashindia` | 13 | 0 | 0 | 13 |  |
| Endpointclinical | `lever:endpointclinical` | 13 | 7 | 0 | 22 |  |
| Nivoda | `ashby:nivoda` | 12 | 0 | 0 | 31 |  |
| Plane | `ashby:plane` | 12 | 0 | 0 | 35 |  |
| Snowflake | `ashby:snowflake` | 12 | 5 | 0 | 380 |  |
| Conga | `greenhouse:conga` | 12 | 12 | 0 | 47 |  |
| Neuron7 | `lever:neuron7` | 12 | 12 | 0 | 20 |  |
| Kong | `ashby:kong` | 11 | 7 | 0 | 121 |  |
| Lyric | `ashby:lyric` | 11 | 10 | 0 | 20 |  |
| Couchbase, Inc. | `greenhouse:couchbaseinc` | 11 | 11 | 0 | 19 |  |
| Galepartners | `lever:galepartners` | 11 | 11 | 0 | 11 |  |
| Kobie | `lever:kobie` | 11 | 11 | 0 | 30 |  |
| Perforce | `lever:perforce` | 11 | 0 | 0 | 17 |  |
| The Flex | `ashby:the-flex` | 10 | 0 | 0 | 21 |  |
| Commvault | `greenhouse:commvault` | 10 | 8 | 0 | 58 |  |
| Crunchyroll, LLC | `greenhouse:crunchyroll` | 10 | 0 | 0 | 95 |  |
| dunnhumby | `greenhouse:dunnhumby` | 10 | 0 | 0 | 54 |  |
| Entrata | `lever:entrata` | 10 | 0 | 0 | 27 |  |
| Parallelwireless | `lever:parallelwireless` | 10 | 10 | 0 | 55 |  |
| Pattern | `lever:pattern` | 10 | 0 | 0 | 87 |  |
| Pditechnologies | `lever:pditechnologies` | 10 | 6 | 0 | 32 |  |
| Junipersquare | `ashby:junipersquare` | 9 | 3 | 0 | 49 |  |
| ChargePoint | `greenhouse:chargepoint` | 9 | 4 | 0 | 38 |  |
| Conviva | `greenhouse:conviva` | 9 | 9 | 0 | 19 |  |
| Resilinc | `lever:resilinc` | 9 | 1 | 0 | 14 |  |
| Siteminder | `ashby:siteminder` | 8 | 0 | 0 | 37 |  |
| Span | `ashby:span` | 8 | 8 | 0 | 31 |  |
| CommerceIQ | `greenhouse:commerceiq` | 8 | 8 | 0 | 14 |  |
| Definitive Healthcare, India | `greenhouse:definitivehcindia` | 8 | 8 | 0 | 8 |  |
| Enterpret | `greenhouse:enterpret` | 8 | 8 | 0 | 16 |  |
| Contentstack | `greenhouse:contentstack` | 7 | 1 | 1 | 12 |  |
| Cordance | `greenhouse:cordance` | 7 | 0 | 0 | 10 |  |
| Datadog | `greenhouse:datadog` | 7 | 6 | 0 | 392 |  |
| Gushwork | `lever:gushwork` | 7 | 7 | 0 | 11 |  |
| Merklescience | `lever:merklescience` | 7 | 7 | 0 | 25 |  |
| Hinge Health | `ashby:hinge-health` | 6 | 6 | 0 | 83 |  |
| Hirehangar | `ashby:hirehangar` | 6 | 0 | 0 | 118 |  |
| Skyflow | `ashby:skyflow` | 6 | 0 | 0 | 17 |  |
| Tilthq | `ashby:tilthq` | 6 | 4 | 0 | 25 |  |
| ClearView Healthcare Partners | `greenhouse:clearviewhealthcarepartners` | 6 | 0 | 0 | 25 |  |
| ClinChoice | `greenhouse:clinchoice` | 6 | 4 | 1 | 65 |  |
| Convera | `greenhouse:convera` | 6 | 0 | 0 | 49 |  |
| DigiCert | `greenhouse:digicert` | 6 | 6 | 0 | 49 |  |
| Endor Labs | `greenhouse:endorlabs` | 6 | 6 | 0 | 37 |  |
| Floqast | `lever:floqast` | 6 | 0 | 0 | 40 |  |
| Modeln | `lever:modeln` | 6 | 0 | 0 | 11 |  |
| Protolabs | `lever:protolabs` | 6 | 0 | 0 | 69 |  |
| Josys | `ashby:josys` | 5 | 5 | 0 | 19 |  |
| Menlosecurity | `ashby:menlosecurity` | 5 | 0 | 2 | 24 |  |
| Neuralconcept | `ashby:neuralconcept` | 5 | 2 | 0 | 41 |  |
| Pebl | `ashby:pebl` | 5 | 5 | 1 | 37 |  |
| Poshmark | `ashby:poshmark` | 5 | 0 | 0 | 21 |  |
| Deliveroo | `greenhouse:deliveroo` | 5 | 0 | 0 | 198 |  |
| DriveWealth | `greenhouse:drivewealth` | 5 | 0 | 0 | 28 |  |
| Eudia | `greenhouse:eudia` | 5 | 5 | 0 | 11 |  |
| FourKites | `greenhouse:fourkites` | 5 | 0 | 0 | 11 |  |
| Fireworkhq | `lever:fireworkhq` | 5 | 0 | 0 | 22 |  |
| Kenko | `lever:kenko` | 5 | 5 | 0 | 5 |  |
| Lyrahealth | `lever:lyrahealth` | 5 | 0 | 0 | 419 |  |
| Matillion | `lever:matillion` | 5 | 0 | 0 | 18 |  |
| Megaport | `lever:megaport` | 5 | 0 | 0 | 62 |  |
| Moonpay | `lever:moonpay` | 5 | 5 | 0 | 22 |  |
| Netomi | `lever:netomi` | 5 | 0 | 0 | 17 |  |
| Omnidian | `lever:omnidian` | 5 | 5 | 0 | 10 |  |
| Portcast | `lever:portcast` | 5 | 5 | 0 | 7 |  |
| Lgads | `ashby:lgads` | 4 | 4 | 0 | 14 |  |
| Solvd | `ashby:solvd` | 4 | 0 | 0 | 22 |  |
| CrashPlan | `greenhouse:crashplan` | 4 | 4 | 0 | 4 |  |
| DISCO | `greenhouse:disco` | 4 | 0 | 0 | 35 |  |
| Easyship | `greenhouse:easyship` | 4 | 4 | 0 | 18 |  |
| Encora | `greenhouse:encora10` | 4 | 3 | 0 | 296 |  |
| Flexport | `greenhouse:flexport` | 4 | 0 | 0 | 207 |  |
| Forma.ai | `greenhouse:formaaiinc` | 4 | 0 | 0 | 19 |  |
| FormativGroup | `greenhouse:formativgroup` | 4 | 0 | 0 | 20 |  |
| Emma Sleep | `lever:emma-sleep` | 4 | 0 | 0 | 73 |  |
| Findem | `lever:findem` | 4 | 4 | 0 | 7 |  |
| Firemon | `lever:firemon` | 4 | 1 | 0 | 17 |  |
| Outreach | `lever:outreach` | 4 | 0 | 0 | 15 |  |
| Loopio | `ashby:loopio` | 3 | 0 | 0 | 14 |  |
| Nexus Cognitive | `ashby:nexus-cognitive` | 3 | 0 | 0 | 10 |  |
| Passage | `ashby:passage` | 3 | 0 | 0 | 9 |  |
| Protegrity | `ashby:protegrity` | 3 | 0 | 0 | 8 |  |
| Sieve | `ashby:sieve` | 3 | 0 | 1 | 17 |  |
| Socure | `ashby:socure` | 3 | 1 | 0 | 80 |  |
| Deepwatch India | `greenhouse:deepwatchindia` | 3 | 3 | 0 | 3 |  |
| EDB | `greenhouse:edb` | 3 | 0 | 1 | 32 |  |
| Envoy Global, Inc. | `greenhouse:envoyglobalinc` | 3 | 0 | 0 | 18 |  |
| Epic Kids Inc. | `greenhouse:epickids` | 3 | 0 | 0 | 12 |  |
| Esri | `greenhouse:esri` | 3 | 0 | 0 | 474 |  |
| energytec.ai | `greenhouse:etec` | 3 | 0 | 0 | 3 |  |
| FalconX | `greenhouse:falconx` | 3 | 3 | 0 | 14 |  |
| Fastly | `greenhouse:fastly` | 3 | 1 | 0 | 51 |  |
| Gather AI | `greenhouse:gatherai` | 3 | 0 | 0 | 5 |  |
| Energyrecovery | `lever:energyrecovery` | 3 | 0 | 0 | 4 |  |
| Factor | `lever:factor` | 3 | 3 | 0 | 13 |  |
| Greenlight | `lever:greenlight` | 3 | 3 | 0 | 13 |  |
| Reply | `lever:reply` | 3 | 0 | 0 | 48 |  |
| Alpaca | `greenhouse:alpaca` | 2 | 0 | 26 | 68 |  |
| Deepgram | `ashby:deepgram` | 1 | 0 | 4 | 40 |  |
| Chainguard | `greenhouse:chainguard` | 1 | 0 | 4 | 104 |  |
| Cresta | `greenhouse:cresta` | 1 | 0 | 14 | 79 |  |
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
| Moxie | `ashby:moxie` | 0 | 0 | 4 | 6 |  |
| Oyster | `ashby:oyster` | 0 | 0 | 5 | 15 |  |
| Polygon Labs | `ashby:polygon-labs` | 0 | 0 | 3 | 7 |  |
| Poolside | `ashby:poolside` | 0 | 0 | 3 | 4 |  |
| Railway | `ashby:railway` | 0 | 0 | 6 | 7 |  |
| Reteam | `ashby:reteam` | 0 | 0 | 16 | 99 |  |
| Revenuecat | `ashby:revenuecat` | 0 | 0 | 11 | 11 |  |
| Rwazi | `ashby:rwazi` | 0 | 0 | 25 | 25 |  |
| Semgrep | `ashby:semgrep` | 0 | 0 | 3 | 16 |  |
| Skelar | `ashby:skelar` | 0 | 0 | 12 | 128 |  |
| Supabase | `ashby:supabase` | 0 | 0 | 59 | 82 |  |
| Altana | `greenhouse:altanaai` | 0 | 0 | 6 | 32 |  |
| Amplemarket | `greenhouse:amplemarket` | 0 | 0 | 7 | 15 |  |
| Aptos | `greenhouse:aptoslabs` | 0 | 0 | 3 | 7 |  |
| BlackSky | `greenhouse:blacksky` | 0 | 0 | 5 | 39 |  |
| Canonical | `greenhouse:canonical` | 0 | 0 | 10 | 319 |  |
| Clever | `greenhouse:clever` | 0 | 0 | 7 | 9 |  |
| Collegium Pharmaceutical | `greenhouse:collegiumpharma` | 0 | 0 | 5 | 6 |  |
| MetaMask | `greenhouse:consensys` | 0 | 0 | 10 | 12 |  |
| Customer.io | `greenhouse:customerio` | 0 | 0 | 7 | 22 |  |
| Diligent Robotics | `greenhouse:diligentrobotics` | 0 | 0 | 3 | 9 |  |
| DoiT | `greenhouse:doitintl` | 0 | 0 | 29 | 41 |  |
| Entersekt | `greenhouse:entersekt` | 0 | 0 | 4 | 4 |  |
| Enveritas | `greenhouse:enveritas` | 0 | 0 | 3 | 3 |  |
| FirstPrinciples | `greenhouse:firstprinciples` | 0 | 0 | 4 | 6 |  |
| Flex | `greenhouse:flex` | 0 | 0 | 4 | 38 |  |
| Certik | `lever:certik` | 0 | 0 | 3 | 28 |  |
| Coinmarketcap | `lever:coinmarketcap` | 0 | 0 | 8 | 8 |  |
| Cscgeneration 2 | `lever:cscgeneration-2` | 0 | 0 | 3 | 452 |  |
| Distru | `lever:distru` | 0 | 0 | 3 | 5 |  |
| Futureof Life | `lever:futureof-life` | 0 | 0 | 3 | 11 |  |
| Gate | `lever:gate` | 0 | 0 | 24 | 24 |  |
| Lsaweb | `lever:lsaweb` | 0 | 0 | 12 | 146 |  |
| Massive Rocket | `lever:massive-rocket` | 0 | 0 | 25 | 25 |  |
| Metabase | `lever:metabase` | 0 | 0 | 12 | 21 |  |
| Nibiru | `lever:nibiru` | 0 | 0 | 8 | 9 |  |

Run stats: `{"upstream": "job-board-aggregator@10ae0e84f641", "checked_this_run": 3600, "by_status": {"no_india": 1707, "not_found": 1441, "empty": 333, "accepted": 119}, "accepted_total": 300, "remaining_unchecked": {"greenhouse": 5294, "lever": 1138, "ashby": 317}, "proposed": 199}`
