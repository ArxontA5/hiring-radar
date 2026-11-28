from datetime import date, datetime, timezone
from pathlib import Path

from hiring_radar.feed import digest, load_jobs, matches_for
from hiring_radar.match import Job, load_profile, rank, remote_open_to_india, required_years, score, segments
from hiring_radar.models import Posting
from hiring_radar.run import BoardRun
from hiring_radar.store import SnapshotStore

PROFILE = load_profile(None) | {"experience_years": [2, 5], "min_pay": {"INR_year": 1_500_000, "USD_hour": 20}}


def job(title="Backend Engineer", location="Bengaluru, India", **kw) -> Job:
    return Job(posting_key=kw.pop("key", title), company=kw.pop("company", "Acme"), title=title, url="u",
               location=location, **kw)


def test_segments() -> None:
    assert segments(job(), PROFILE) == ["india"]
    assert segments(job(location="Pune, India"), PROFILE) == []  # on-site outside Bengaluru
    assert segments(job(location="Pune, India", workplace_type="Remote"), PROFILE) == ["india"]
    assert segments(job(location="India"), PROFILE) == ["india"]  # city not stated: keep
    assert segments(job(location="Remote"), PROFILE) == ["remote-global"]
    assert segments(job(location="Remote - APAC"), PROFILE) == ["remote-global"]
    assert segments(job(location="Remote - USA"), PROFILE) == []
    assert segments(job(location="Remote - Brazil", employment_type="Contract"), PROFILE) == []
    assert segments(job(location="Remote", employment_type="Contract"), PROFILE) == ["remote-global", "gig"]
    assert segments(job(location="Hybrid - London", workplace_type="Hybrid"), PROFILE) == []


def test_remote_restrictions_in_description() -> None:
    assert not remote_open_to_india(job(location="Remote", description="You must be located in the US."))
    assert not remote_open_to_india(job(location="Remote", description="Requires US work authorization."))
    assert remote_open_to_india(job(location="Remote", description="Work from anywhere."))


def test_required_years() -> None:
    assert required_years("We need 3+ years of experience with Python") == 3
    assert required_years("Experience: 5-8 years in backend") == 5
    assert required_years("Founded 12 years ago") is None


def test_score_filters_and_explains() -> None:
    m = score(job("Data Engineer", description="3+ years experience. Python, SQL, Airflow."), PROFILE)
    assert m and "role: data" in m.reasons[0] and any("skills" in r for r in m.reasons)
    assert score(job("Staff Software Engineer"), PROFILE) is None
    assert score(job("Account Executive"), PROFILE) is None
    assert score(job("Backend Engineer", description="8+ years of experience"), PROFILE) is None
    low = job("Backend Engineer", comp_max=1_000_000, comp_currency="INR", comp_interval="1 YEAR")
    assert score(low, PROFILE) is None  # ₹10L < ₹15L floor
    ok = job("Backend Engineer", location="Remote", comp_min=25, comp_max=40, comp_currency="USD",
             comp_interval="1 HOUR")
    m = score(ok, PROFILE)
    assert m and m.pay == "$25–40/hr" and "pay stated" in m.reasons
    gig = job("AI Trainer - Python", location="Remote", employment_type="Contract")
    assert "gig" in score(gig, PROFILE).segments


def test_rank_dedupes_same_job_in_many_locations() -> None:
    jobs = [job("Backend Engineer", key="a"), job("Backend Engineer", key="b", location="Bangalore")]
    assert len(rank(jobs, PROFILE)) == 1


def _posting(native_id: str, title: str, loc: str, token: str = "acme") -> Posting:
    return Posting(company_slug=token, platform="lever", board_token=token, native_id=native_id, title=title,
                   url=f"https://x/{native_id}", location_raw=loc, description_text=f"{title}: python, sql")


def test_feed_only_new_postings_on_known_boards(tmp_path: Path) -> None:
    companies = tmp_path / "companies.yaml"
    companies.write_text("- { company: Acme, boards: [{ platform: lever, token: acme }] }\n"
                         "- { company: Newco, boards: [{ platform: lever, token: newco }] }\n", encoding="utf-8")
    store = SnapshotStore(tmp_path / "state")
    at = datetime(2026, 11, 28, tzinfo=timezone.utc)
    runs = [BoardRun("acme", "lever", "acme", "ok", 1, "", 1)]
    store.write_day(date(2026, 11, 27), at, [_posting("1", "Backend Engineer", "Bengaluru")], runs)
    store.write_day(date(2026, 11, 28), at, [
        _posting("1", "Backend Engineer", "Bengaluru"),          # seen yesterday
        _posting("2", "Data Engineer", "Bengaluru"),             # new on a known board
        _posting("9", "Python Developer", "Bengaluru", "newco"),  # board added today: backlog
    ], runs)
    new = load_jobs(tmp_path / "state", date(2026, 11, 28), companies)
    assert [j.title for j in new] == ["Data Engineer"] and "python" in new[0].description
    assert len(load_jobs(tmp_path / "state", date(2026, 11, 28), companies, include_backlog=True)) == 3
    ms = matches_for(tmp_path / "state", date(2026, 11, 28), companies, PROFILE)
    msgs = digest(ms, date(2026, 11, 28))
    assert len(msgs) == 1 and "Data Engineer — Acme (Bengaluru)" in msgs[0]
    assert "no new matches" in digest([], date(2026, 11, 28))[0]


def test_java_spring_postgres_keywords() -> None:
    m = score(job("Java Developer", description="3+ years experience with Spring Boot, PostgreSQL, JPA"), PROFILE)
    assert m and "role: backend" in m.reasons[0]
    assert any("spring boot" in r and "postgresql" in r for r in m.reasons)
    assert score(job("JavaScript Developer"), PROFILE) is None  # 'java' must not match JavaScript
