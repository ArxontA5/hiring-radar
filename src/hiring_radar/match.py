"""Personal job matching (design §15): score each new posting against one person's profile.

Three segments:
- india: located in India; on-site/hybrid only in the profile's cities, remote anywhere in India.
- remote-global: remote and open to someone in India (worldwide/APAC/unspecified), with no
  "must live in the US"-style restriction in the description.
- gig: contract, freelance, part-time or hourly work, or a board tagged `gig`.

Scores are explainable on purpose: every point comes with a reason that is shown in the alert.
The profile is private (a gitignored file locally, an Actions secret in CI); nothing here prints
matches unless asked, because Actions logs of a public repo are public.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .geo import is_bangalore, is_india

# --------------------------------------------------------------------------- profile

DEFAULT_PROFILE: dict = {
    "roles": {
        "backend": ["backend", "back-end", "back end", "python", "django", "fastapi", "flask", "api",
                    "software engineer", "software developer", "software development engineer", "sde",
                    "member of technical staff", "product engineer", "platform engineer", "full stack",
                    "full-stack", "fullstack", "golang", "node", "java", "spring", "spring boot",
                    "postgres", "postgresql"],
        "data": ["data engineer", "analytics engineer", "etl", "scraping", "crawler", "crawling",
                 "data platform", "data infrastructure", "data pipeline", "dataops", "big data"],
        "ai": ["ai engineer", "ml engineer", "machine learning engineer", "llm", "genai", "gen ai",
               "generative ai", "applied ai", "ai/ml", "ml/ai", "ai agent", "ai agents", "nlp engineer", "applied scientist"],
        # AI-training work; other contract jobs still match through the role keywords above
        "gig": ["ai trainer", "ai tutor", "annotator", "annotation", "rlhf", "evaluator", "rater",
                "data labeling", "prompt engineer", "ai training", "coding expert", "python expert",
                "software engineering expert", "model evaluation"],
    },
    # A title that only matches the `gig` role (e.g. "Freelance AI Trainer") must also name one of these
    # domains: AI-training marketplaces post hundreds of language, medicine and voice projects.
    "gig_domains": ["coding", "code", "software", "programming", "programmer", "developer", "python", "sql",
                    "javascript", "typescript", "java", "golang", "rust", "data", "machine learning", "ml",
                    "backend", "full stack", "full-stack", "devops", "computer science", "swe"],
    # Titles that are never a fit, whatever role keyword they also contain.
    "exclude_titles": ["intern", "internship", "staff", "principal", "director", "head of", "vp",
                       "vice president", "chief", "manager", "architect", "lead", "sales", "account executive",
                       "recruiter", "designer", "marketing", "legal", "counsel", "attorney", "lawyer", "android",
                       "ios", "qa", "test", "sdet", "embedded", "firmware", "hardware", "mechanical", "electrical"],
    "skills": ["python", "java", "spring", "spring boot", "hibernate", "jpa", "sql", "duckdb", "postgres",
               "postgresql", "airflow", "dbt", "spark", "kafka", "scraping",
               "playwright", "selenium", "fastapi", "django", "aws", "gcp", "docker", "llm", "rag",
               "langchain", "pandas", "etl", "api", "github actions"],
    # Neutral defaults; personal values live in the private profile (see profile.example.yaml).
    "experience_years": [0, 50],
    "onsite_cities": ["bengaluru"],
    "india_remote": True,
    "remote_global": True,
    "gigs": True,
    # Minimum pay; postings without stated pay are kept but get no pay bonus.
    "min_pay": {},
    "min_score": 40,
}

# rough FX to USD; only used to compare against a floor, never published
FX_TO_USD = {"USD": 1.0, "INR": 0.012, "EUR": 1.08, "GBP": 1.27, "CAD": 0.73, "AUD": 0.66, "SGD": 0.74}
HOURS_PER_YEAR = 2000


def load_profile(path: str | Path | None) -> dict:
    profile = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_PROFILE.items()}
    if path and Path(path).exists():
        overrides = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        # `inherit_roles: false` makes the profile's roles replace the (tech) defaults instead of merging,
        # so a profile for another field (e.g. finance) does not also match "software engineer".
        replace_roles = overrides.get("inherit_roles") is False
        for k, v in overrides.items():
            if k == "roles" and replace_roles:
                profile[k] = dict(v or {})
            elif isinstance(v, dict) and isinstance(profile.get(k), dict):
                profile[k] = {**profile[k], **v}
            else:
                profile[k] = v
    return profile


# --------------------------------------------------------------------------- segments

REMOTE_WORD = re.compile(r"\bremote\b|\banywhere\b|\bwork from home\b|\bwfh\b|\bdistributed\b", re.I)
OPEN_WORLD = re.compile(r"\b(anywhere|worldwide|global|globally|international|apac|asia|emea|india)\b", re.I)
# Country/region words that make a "Remote - X" location exclude India.
OTHER_PLACES = re.compile(
    r"\b(us|usa|u\.s\.|united states|america|canada|uk|united kingdom|england|ireland|europe|eu|germany|"
    r"france|spain|portugal|netherlands|poland|sweden|latam|latin america|mexico|brazil|argentina|colombia|"
    r"australia|new zealand|japan|singapore|philippines|california|new york|texas|washington|massachusetts)\b",
    re.I,
)
RESTRICTED = re.compile(
    r"(must (?:be|reside|live)[^.]{0,40}\b(?:in|within) (?:the )?(?:us|u\.s\.|united states|usa|canada|uk|"
    r"united kingdom|eu|europe|latam)\b|authori[sz]ed to work in (?:the )?(?:us|u\.s\.|united states|uk|canada)|"
    r"us work authori[sz]ation|(?:us|u\.s\.) citizens? (?:only|required)|security clearance|"
    r"based in (?:the )?(?:us|u\.s\.|united states|usa)\b|(?:pst|est|pt|et|cst) (?:time ?zone|hours) (?:required|overlap))",
    re.I,
)
GIG_TYPE = re.compile(r"contract|freelanc|part[- ]?time|temporary|hourly|gig|consultant", re.I)
# In titles "consultant" is usually a staff role, so only the unambiguous words count there.
GIG_TITLE = re.compile(r"\b(?:temporary|freelance|contract|contractor|part[- ]time|hourly)\b", re.I)


@dataclass
class Job:
    posting_key: str
    company: str
    title: str
    url: str
    location: str  # location_raw + all locations
    workplace_type: str = ""
    employment_type: str = ""
    description: str = ""
    comp_min: float | None = None
    comp_max: float | None = None
    comp_currency: str = ""
    comp_interval: str = ""
    board_tags: list[str] = field(default_factory=list)


def is_remote(job: Job) -> bool:
    wt = job.workplace_type.lower()
    if wt in ("remote",):
        return True
    if wt in ("hybrid", "onsite", "on-site"):
        return False
    return bool(REMOTE_WORD.search(job.location))


def remote_open_to_india(job: Job) -> bool:
    if not is_remote(job):
        return False
    if RESTRICTED.search(job.description or ""):
        return False
    places = [p.strip() for p in re.split(r"[;|/]|\s{2,}", job.location) if p.strip()] or [job.location]
    for place in places:
        if is_india(place) or OPEN_WORLD.search(place):
            return True
        # bare "Remote" (or empty) with no country named anywhere in the posting's location
        stripped = REMOTE_WORD.sub("", place).strip(" -,()")
        if not stripped and not OTHER_PLACES.search(job.location):
            return True
    return False


def segments(job: Job, profile: dict) -> list[str]:
    out = []
    loc = job.location
    if "aggregator" in job.board_tags:
        # remote job boards: "Remote - India" there means "open to India", i.e. a remote foreign job
        if profile.get("remote_global") and remote_open_to_india(job):
            out.append("remote-global")
    elif is_india(loc):
        cities = [c.lower() for c in profile.get("onsite_cities", [])]
        onsite_ok = ("bengaluru" in cities and is_bangalore(loc)) or any(c in loc.lower() for c in cities)
        # plain "India" with no city named: keep it rather than lose a possible Bengaluru job
        onsite_ok = onsite_ok or bool(re.fullmatch(r"[\s,;|]*india[\s,;|]*", loc, re.I))
        if onsite_ok or (profile.get("india_remote") and is_remote(job)):
            out.append("india")
    if profile.get("remote_global") and not out and remote_open_to_india(job):
        out.append("remote-global")
    if profile.get("gigs") and (
        "gig" in job.board_tags
        or GIG_TYPE.search(job.employment_type)
        or GIG_TITLE.search(job.title)
        or (job.comp_interval or "").upper().endswith("HOUR")
    ):
        if out:  # only gigs someone in India can take
            out.append("gig")
    return out


# --------------------------------------------------------------------------- scoring

YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-|–|to)?\s*(\d{1,2})?\s*\+?\s*(?:years|yrs)", re.I)


def required_years(text: str) -> int | None:
    """Smallest 'N years' requirement mentioned near experience wording, if any."""
    found = []
    for m in YEARS.finditer(text[:6000]):
        window = text[max(0, m.start() - 80): m.end() + 60].lower()
        if "experience" in window or "exp" in window:
            n = int(m.group(1))
            if 0 < n < 25:
                found.append(n)
    return min(found) if found else None


def annual_usd(amount: float | None, currency: str, interval: str) -> float | None:
    if amount is None or currency.upper() not in FX_TO_USD:
        return None
    iv = (interval or "").upper()
    mult = HOURS_PER_YEAR if iv.endswith("HOUR") else 12 if iv.endswith("MONTH") else 1
    return amount * mult * FX_TO_USD[currency.upper()]


def pay_floor_usd(currency: str, profile: dict) -> float:
    floors = profile.get("min_pay", {})
    if currency.upper() == "INR" and floors.get("INR_year"):
        return floors["INR_year"] * FX_TO_USD["INR"]
    return floors.get("USD_hour", 0) * HOURS_PER_YEAR


def _has(text: str, kw: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(kw.lower()) + r"(?![a-z0-9])", text) is not None


@dataclass
class Match:
    job: Job
    score: int
    segments: list[str]
    reasons: list[str]
    pay: str = ""
    skills: list[str] = field(default_factory=list)  # every profile skill found (reasons show 6)


def score(job: Job, profile: dict) -> Match | None:
    segs = segments(job, profile)
    if not segs:
        return None
    title = f" {job.title.lower()} "
    if any(_has(title, x.strip()) for x in profile["exclude_titles"]):
        return None
    roles = [r for r, kws in profile["roles"].items() if any(_has(title, k) for k in kws)]
    if roles == ["gig"] and not any(_has(title, d) for d in profile.get("gig_domains", [])):
        roles = []  # an AI-training project outside your domains (languages, medicine, voice...)
    if not roles:
        return None

    pts, reasons = 40, [f"role: {', '.join(roles)}"]
    desc = (job.description or "").lower()

    lo, hi = profile.get("experience_years", [0, 99])
    yrs = required_years(job.description or "")
    if yrs is not None:
        if yrs > hi + 1:
            return None
        if yrs > hi:
            pts -= 10
            reasons.append(f"asks {yrs}+ yrs (stretch)")
        elif yrs >= lo - 1:
            pts += 10
            reasons.append(f"asks {yrs}+ yrs")
    if _has(title, "senior") or _has(title, "sr."):
        pts -= 8
        reasons.append("senior title")

    skills = [s for s in profile.get("skills", []) if _has(desc, s)]
    if skills:
        pts += min(25, 4 * len(skills))
        reasons.append("skills: " + ", ".join(skills[:6]))

    pay = ""
    top = annual_usd(job.comp_max or job.comp_min, job.comp_currency, job.comp_interval)
    if top is not None:
        floor = pay_floor_usd(job.comp_currency, profile)
        if floor and top < floor:
            return None
        pts += 10
        pay = _fmt_pay(job)
        reasons.append("pay stated")

    if "remote-global" in segs:
        pts += 5
    if "gig" in segs and "gig" in roles:
        pts += 10
    return Match(job=job, score=max(0, min(100, pts)), segments=segs, reasons=reasons, pay=pay,
                 skills=skills)


def _fmt_pay(job: Job) -> str:
    cur = job.comp_currency.upper()
    iv = (job.comp_interval or "").upper()
    unit = "/hr" if iv.endswith("HOUR") else "/mo" if iv.endswith("MONTH") else "/yr"

    def n(x: float | None) -> str:
        if x is None:
            return "?"
        if cur == "INR" and unit == "/yr":
            return f"₹{x / 1e5:.0f}L"
        if x >= 1000:
            return f"{x / 1000:.0f}k"
        return f"{x:.0f}"

    sym = {"USD": "$", "EUR": "€", "GBP": "£", "INR": ""}.get(cur, cur + " ")
    if job.comp_min and job.comp_max and job.comp_min != job.comp_max:
        return f"{sym}{n(job.comp_min)}–{n(job.comp_max)}{unit}"
    return f"{sym}{n(job.comp_max or job.comp_min)}{unit}"


def rank(jobs: list[Job], profile: dict) -> list[Match]:
    out = [m for m in (score(j, profile) for j in jobs) if m and m.score >= profile.get("min_score", 0)]
    out.sort(key=lambda m: (-m.score, m.job.company, m.job.title))
    # one entry per company + title: the same job is often posted once per location
    seen, unique = set(), []
    for m in out:
        key = (m.job.company.lower(), re.sub(r"\W+", " ", m.job.title.lower()).strip())
        if key not in seen:
            seen.add(key)
            unique.append(m)
    return unique
