import json
from datetime import datetime, timezone

import httpx
import pytest

from hiring_radar.fetchers import BoardNotFound, workday
from hiring_radar.geo import is_bangalore, is_india, location_text
from hiring_radar.models import Board

TOKEN = "acme.wd5/AcmeCareers"
FACETS = [{"facetParameter": "locationMainGroup", "values": [
    {"facetParameter": "locationCountry", "values": [
        {"descriptor": "United States of America", "id": "us1", "count": 900},
        {"descriptor": "India", "id": "in1", "count": 25},
    ]},
]}]


def _job(i: int, loc: str = "Bengaluru, India") -> dict:
    return {"title": f"Software Engineer {i}", "externalPath": f"/job/Bengaluru-Karnataka-India/SE_JR{i}",
            "locationsText": loc, "postedOn": "Posted 3 Days Ago", "bulletFields": [f"JR{i}"]}


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch) -> None:
    monkeypatch.setattr(workday, "PAGE_DELAY_S", 0)
    monkeypatch.setattr(workday, "BACKOFF_BASE_S", 0)
    monkeypatch.setattr(workday, "_run_started", None)
    monkeypatch.setattr(workday, "_throttled_in_a_row", 0)


def test_circuit_breaker_stops_after_two_throttled_boards(monkeypatch) -> None:
    monkeypatch.setattr(workday, "MAX_ATTEMPTS", 1)
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(429, text="busy")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    for _ in range(2):
        with pytest.raises(httpx.HTTPStatusError):
            workday.fetch(client, _board())
    with pytest.raises(TimeoutError, match="throttled 2 boards"):
        workday.fetch(client, _board())
    assert calls["n"] == 2  # the third board never hit the network


def test_run_budget_skips_remaining_boards(monkeypatch) -> None:
    monkeypatch.setattr(workday, "_run_started", -1e9)  # budget long spent
    with pytest.raises(TimeoutError, match="run budget"):
        workday.fetch(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))), _board())


def _board() -> Board:
    return Board(company="Acme", company_slug="acme", platform="workday", token=TOKEN)


def test_fetch_selects_india_facet_and_pages() -> None:
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/wday/cxs/acme/AcmeCareers/jobs"
        body = json.loads(request.content)
        seen.append(body)
        if not body["appliedFacets"]:
            return httpx.Response(200, json={"total": 925, "facets": FACETS, "jobPostings": []})
        assert body["appliedFacets"] == {"locationCountry": ["in1"]}
        start = body["offset"]
        jobs = [_job(i, "2 Locations" if i == 0 else "Bengaluru, India") for i in range(start, min(start + 20, 25))]
        return httpx.Response(200, json={"total": 25 if start == 0 else 0, "jobPostings": jobs})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    ps = workday.fetch(client, _board())
    assert len(ps) == 25 and [b["offset"] for b in seen] == [0, 0, 20]
    first = ps[0]
    assert first.native_id == "JR0" and first.url == "https://acme.wd5.myworkdayjobs.com/AcmeCareers" + _job(0)["externalPath"]
    assert first.location_raw == "Bengaluru Karnataka India"  # "2 Locations" replaced by the path's city
    assert is_india(location_text(first)) and is_bangalore(location_text(first))
    assert first.platform_published_at is not None


def test_retries_throttling_then_succeeds() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] % 2:  # every other request is throttled, as observed live
            return httpx.Response(429, text="<html>busy</html>")
        body = json.loads(request.content)
        if not body["appliedFacets"]:
            return httpx.Response(200, json={"facets": FACETS})
        return httpx.Response(200, json={"total": 1, "jobPostings": [_job(1)]})

    assert len(workday.fetch(httpx.Client(transport=httpx.MockTransport(handler)), _board())) == 1


def test_no_india_jobs_vs_no_country_facet() -> None:
    def site(facets):
        return httpx.Client(transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"total": 5, "facets": facets, "jobPostings": []})))

    us_only = [{"facetParameter": "locationCountry", "values": [{"descriptor": "Canada", "id": "c"}]}]
    assert workday.fetch(site(us_only), _board()) == []
    with pytest.raises(ValueError, match="country facet"):
        workday.fetch(site([{"facetParameter": "timeType", "values": []}]), _board())


def test_city_facet_fallback_when_no_country_facet() -> None:
    cities = [{"facetParameter": "locationHierarchy1", "values": [
        {"descriptor": "India, Bengaluru", "id": "blr"}, {"descriptor": "India, Hyderabad", "id": "hyd"},
        {"descriptor": "US, CA, Santa Clara", "id": "sc"}, {"descriptor": "Indiana, Indianapolis", "id": "ind"}]}]
    applied = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if not body["appliedFacets"]:
            return httpx.Response(200, json={"facets": cities})
        applied.append(body["appliedFacets"])
        return httpx.Response(200, json={"total": 1, "jobPostings": [_job(1)]})

    assert len(workday.fetch(httpx.Client(transport=httpx.MockTransport(handler)), _board())) == 1
    assert applied == [{"locationHierarchy1": ["blr", "hyd"]}]  # Indiana is not India


def test_unknown_site_is_not_found_and_bad_token_rejected() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(422, json={})))
    with pytest.raises(BoardNotFound):
        workday.fetch(client, _board())
    with pytest.raises(ValueError):
        workday.parse_token("https://acme.wd5.myworkdayjobs.com/AcmeCareers")


def test_posted_at() -> None:
    now = datetime(2026, 11, 28, 15, tzinfo=timezone.utc)
    assert workday.posted_at("Posted Today", now).day == 28
    assert workday.posted_at("Posted Yesterday", now).day == 27
    assert workday.posted_at("Posted 3 Days Ago", now).day == 25
    assert workday.posted_at("Posted 30+ Days Ago", now) is None


def test_board_over_time_budget_fails_instead_of_storing_partial(monkeypatch) -> None:
    monkeypatch.setattr(workday, "BOARD_BUDGET_S", -1)
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"facets": FACETS, "total": 99, "jobPostings": [_job(1)] * 20})))
    with pytest.raises(TimeoutError):
        workday.fetch(client, _board())


def test_shared_host_token() -> None:
    tok = "wd1.myworkdaysite/wf/WellsFargoJobs"
    assert workday.parse_token(tok) == ("wf", "wd1", "WellsFargoJobs")
    assert workday._api_url(tok) == "https://wd1.myworkdaysite.com/wday/cxs/wf/WellsFargoJobs/jobs"
    assert workday.site_url(tok) == "https://wd1.myworkdaysite.com/recruiting/wf/WellsFargoJobs"
    # the usual form is unchanged
    assert workday._api_url(TOKEN) == "https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/AcmeCareers/jobs"
    with pytest.raises(ValueError):
        workday.parse_token("wd1.myworkdaysite/onlytenant")
