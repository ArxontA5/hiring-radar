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


# ----------------------------------------------------------------- finance profile (second domain)

FINANCE_EXAMPLE = Path(__file__).resolve().parents[1] / "profiles" / "finance.example.yaml"


def test_inherit_roles_false_replaces_tech_roles(tmp_path: Path) -> None:
    p = tmp_path / "p.yaml"
    p.write_text("inherit_roles: false\nroles:\n  ap_ar: [accounts payable]\n", encoding="utf-8")
    assert load_profile(p)["roles"] == {"ap_ar": ["accounts payable"]}
    p.write_text("roles:\n  ap_ar: [accounts payable]\n", encoding="utf-8")  # default: merge
    assert {"backend", "ap_ar"} <= set(load_profile(p)["roles"])


def test_finance_profile_matches_finance_titles_only() -> None:
    fin = load_profile(FINANCE_EXAMPLE)
    for title in ("Accounts Payable Analyst", "Assistant Manager - Record to Report", "GL Accountant",
                  "Analyst, Trade Support"):
        assert score(job(title, description="3+ years of experience. SAP, reconciliation."), fin), title
    for title in ("Senior Manager - Finance", "Software Engineer", "Backend Engineer", "Finance Director"):
        assert score(job(title), fin) is None, title
    assert score(job("Accounts Payable Analyst", location="Chennai, India"), fin) is None
    assert score(job("Accounts Payable Analyst", location="Remote - APAC"), fin)  # remote roles open to India
    assert score(job("Accounts Payable Analyst", location="Remote - USA"), fin) is None
    # the tech profile is unaffected
    assert score(job("Accounts Payable Analyst"), PROFILE) is None
    assert score(job("Backend Engineer"), PROFILE)


def test_digest_label() -> None:
    assert digest([], date(2026, 12, 3), label="Finance")[0].startswith("🎯 Hiring Radar · Finance 2026-12-03")
    assert digest([], date(2026, 12, 3))[0].startswith("🎯 Hiring Radar 2026-12-03")


def test_finance_feed_reads_both_snapshots(tmp_path: Path) -> None:
    fin = load_profile(FINANCE_EXAMPLE)
    at = datetime(2026, 12, 3, tzinfo=timezone.utc)
    day = date(2026, 12, 3)
    tech_cos, fin_cos = tmp_path / "tech.yaml", tmp_path / "fin.yaml"
    tech_cos.write_text("- { company: Acme, boards: [{ platform: lever, token: acme }] }\n", encoding="utf-8")
    fin_cos.write_text("- { company: Ledgerco, boards: [{ platform: lever, token: ledgerco }] }\n", encoding="utf-8")
    SnapshotStore(tmp_path / "state").write_day(day, at, [
        _posting("1", "Backend Engineer", "Bengaluru"), _posting("2", "Accounts Payable Analyst", "Bengaluru")],
        [BoardRun("acme", "lever", "acme", "ok", 2, "", 1)])
    SnapshotStore(tmp_path / "state" / "finance").write_day(day, at, [
        _posting("3", "GL Accountant", "Bengaluru", "ledgerco")], [BoardRun("ledgerco", "lever", "ledgerco", "ok", 1, "", 1)])
    both = matches_for([tmp_path / "state" / "finance", tmp_path / "state"], day, [fin_cos, tech_cos], fin,
                       include_backlog=True)
    assert sorted((m.job.company, m.job.title) for m in both) == [
        ("Acme", "Accounts Payable Analyst"), ("Ledgerco", "GL Accountant")]
    # the tech feed never sees the finance snapshot
    tech = matches_for(tmp_path / "state", day, tech_cos, PROFILE, include_backlog=True)
    assert [m.job.title for m in tech] == ["Backend Engineer"]
    # a domain whose snapshot is missing today is skipped, not fatal
    only = matches_for([tmp_path / "state" / "finance", tmp_path / "nope"], day, [fin_cos, tech_cos], fin,
                       include_backlog=True)
    assert [m.job.title for m in only] == ["GL Accountant"]


def test_open_jobs_carry_forward_failed_or_skipped_fetches(tmp_path: Path) -> None:
    """The Sheet's open list must not close jobs because a board failed or a day's run was skipped."""
    companies = tmp_path / "companies.yaml"
    companies.write_text("- { company: Acme, boards: [{ platform: lever, token: acme }] }\n"
                         "- { company: Beta, boards: [{ platform: lever, token: beta }] }\n", encoding="utf-8")
    store = SnapshotStore(tmp_path / "state")
    at = datetime(2026, 12, 4, tzinfo=timezone.utc)
    store.write_day(date(2026, 12, 3), at, [
        _posting("1", "Backend Engineer", "Bengaluru"), _posting("2", "Data Engineer", "Bengaluru", "beta")],
        [BoardRun("acme", "lever", "acme", "ok", 1, "", 1), BoardRun("beta", "lever", "beta", "ok", 1, "", 1)])
    store.write_day(date(2026, 12, 4), at, [_posting("3", "Python Developer", "Bengaluru")],  # acme: 1 closed, 3 new
                    [BoardRun("acme", "lever", "acme", "ok", 1, "", 1),
                     BoardRun("beta", "lever", "beta", "error", 0, "429", 1)])         # beta refused today
    titles = lambda d, **kw: sorted(j.title for j in load_jobs(tmp_path / "state", d, companies,  # noqa: E731
                                                                 include_backlog=True, **kw))
    assert titles(date(2026, 12, 4)) == ["Python Developer"]                   # strict: today's rows only
    assert titles(date(2026, 12, 4), carry_days=3) == ["Data Engineer", "Python Developer"]
    assert titles(date(2026, 12, 5), carry_days=3) == ["Data Engineer", "Python Developer"]  # no run on the 5th
    assert titles(date(2026, 12, 7), carry_days=3) == ["Python Developer"]     # beta's 12-03 fetch is too old
    try:
        load_jobs(tmp_path / "state", date(2026, 12, 5), companies)
        raise AssertionError("strict mode must still require today's snapshot")
    except FileNotFoundError:
        pass
