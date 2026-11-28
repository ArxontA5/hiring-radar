import httpx

from hiring_radar.fetchers import remote_boards
from hiring_radar.match import Job, load_profile, segments
from hiring_radar.models import Board

PROFILE = load_profile(None)


def _client(routes: dict) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        for prefix, payload in routes.items():
            if str(request.url).startswith(prefix):
                return httpx.Response(200, json=payload(request) if callable(payload) else payload, request=request)
        return httpx.Response(404, json={}, request=request)

    return httpx.Client(transport=httpx.MockTransport(handler))


def _board(platform: str, token: str) -> Board:
    return Board(company=platform, company_slug=platform, platform=platform, token=token, tags=["aggregator"])


def test_himalayas_pages_and_maps(monkeypatch) -> None:
    monkeypatch.setattr(remote_boards, "PAGE_DELAY_S", 0)

    def page(request: httpx.Request) -> dict:
        n = int(request.url.params["page"])
        jobs = [{"guid": f"https://himalayas.app/j/{n}-{i}", "title": f"Python Developer {n}-{i}",
                 "companyName": "Acme", "locationRestrictions": ["India", "Nepal"] if i else [],
                 "employmentType": "Contractor", "minSalary": 30, "maxSalary": 50, "currency": "USD",
                 "salaryPeriod": "hourly", "pubDate": 1795858473, "description": "<p>Python &amp; SQL</p>"}
                for i in range(20 if n == 1 else 5)]
        return {"totalCount": 25, "jobs": jobs}

    ps = remote_boards.himalayas(_client({"https://himalayas.app/jobs/api/search": page}),
                                 _board("himalayas", "country=India"))
    assert len(ps) == 25
    assert ps[0].location_raw == "Remote - Worldwide" and ps[1].location_raw == "Remote - India + 1 other countries"
    assert ps[1].company_name == "Acme" and ps[1].comp_interval == "1 HOUR" and ps[1].description_text == "Python & SQL"


def test_himalayas_keeps_pages_when_a_late_page_fails(monkeypatch) -> None:
    monkeypatch.setattr(remote_boards, "PAGE_DELAY_S", 0)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params["page"] == "1":
            jobs = [{"guid": f"g{i}", "title": "Data Engineer"} for i in range(20)]
            return httpx.Response(200, json={"totalCount": 100, "jobs": jobs}, request=request)
        raise httpx.ConnectError("unreachable", request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert len(remote_boards.himalayas(client, _board("himalayas", "country=India"))) == 20


def test_jobicy_follows_cursor(monkeypatch) -> None:
    monkeypatch.setattr(remote_boards, "PAGE_DELAY_S", 0)

    def page(request: httpx.Request) -> dict:
        second = "cursor" in request.url.params
        return {"hasMore": not second, "nextCursor": "" if second else "abc",
                "jobs": [{"id": 2 if second else 1, "jobTitle": "Backend Engineer", "companyName": "Co",
                          "jobGeo": "Anywhere", "jobType": ["Full-Time"], "url": "https://jobicy.com/j"}]}

    ps = remote_boards.jobicy(_client({"https://jobicy.com/api/jobs": page}), _board("jobicy", "anywhere"))
    assert [p.native_id for p in ps] == ["1", "2"] and ps[0].location_raw == "Remote - Anywhere"


def test_remoteok_skips_terms_notice_and_reads_salary() -> None:
    payload = [{"legal": "terms"}, {"id": "9", "position": "Data Engineer", "company": "X", "location": "",
                                    "salary_min": 60000, "salary_max": 90000, "url": "https://remoteok.com/9",
                                    "tags": ["python", "contract"]}]
    ps = remote_boards.remoteok(_client({"https://remoteok.com/api": payload}), _board("remoteok", "all"))
    assert len(ps) == 1 and ps[0].location_raw == "Remote - Worldwide"
    assert ps[0].comp_currency == "USD" and ps[0].employment_type == "Contract"


def test_remotive_maps_location() -> None:
    payload = {"jobs": [{"id": 5, "title": "ML Engineer", "company_name": "Y", "url": "https://remotive.com/5",
                         "candidate_required_location": "USA", "job_type": "full_time"}]}
    ps = remote_boards.remotive(_client({"https://remotive.com/api/remote-jobs": payload}), _board("remotive", "all"))
    assert ps[0].location_raw == "Remote - USA" and ps[0].employment_type == "full time"


def test_aggregator_jobs_are_remote_global_not_india() -> None:
    def job(loc: str, **kw) -> Job:
        return Job(posting_key="k", company="Acme", title="Backend Engineer", url="u", location=loc,
                   workplace_type="Remote", board_tags=["aggregator", "remote"], **kw)

    assert segments(job("Remote - India + 3 other countries"), PROFILE) == ["remote-global"]
    assert segments(job("Remote - Worldwide"), PROFILE) == ["remote-global"]
    assert segments(job("Remote - USA"), PROFILE) == []
    assert segments(job("Remote - Anywhere", employment_type="Contractor"), PROFILE) == ["remote-global", "gig"]
    # gig words in a title count; "Consultant" alone does not
    xai = Job(posting_key="x", company="xAI", title="AI Tutor, Python - Temporary", url="u", location="Remote")
    assert "gig" in segments(xai, PROFILE)
    staff = Job(posting_key="y", company="Z", title="Senior Consultant", url="u", location="Remote")
    assert "gig" not in segments(staff, PROFILE)


def test_gig_titles_need_a_matching_domain() -> None:
    from hiring_radar.match import score

    def gig(title: str) -> Job:
        return Job(posting_key=title, company="Meridial", title=title, url="u", location="Remote",
                   board_tags=["gig"])

    assert score(gig("SQL Coding Specialist - Freelance AI Trainer Project"), PROFILE)
    assert score(gig("Python Expert - AI Trainer"), PROFILE)
    assert score(gig("Tamil Language Specialist - Freelance AI Trainer Project"), PROFILE) is None
    assert score(gig("Medical Doctor (US) - Freelance AI Trainer Project"), PROFILE) is None
