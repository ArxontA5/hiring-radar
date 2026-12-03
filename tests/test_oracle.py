"""Oracle Recruiting Cloud fetcher (banks: Goldman Sachs, JPMorgan...)."""

from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from hiring_radar.fetchers import FETCHERS, BoardNotFound, oracle
from hiring_radar.match import Job, load_profile, score
from hiring_radar.models import Board

TOKEN = "acme.fa.us2.oraclecloud.com/LateralHiring"
FACETS = [{"Id": 1, "Name": "United States", "TotalCount": 500},
          {"Id": 300000000228786, "Name": "India", "TotalCount": 30},
          {"Id": 3, "Name": "Bengaluru, Karnataka, India", "TotalCount": 28}]


def _req(i: int) -> dict:
    return {"Id": str(1000 + i), "Title": f"Controllers - Product Controllers - Analyst {i} - Bengaluru",
            "PrimaryLocation": "Bengaluru, Karnataka, India", "PrimaryLocationCountry": "IN",
            "PostedDate": "2026-12-01", "ShortDescriptionStr": "Month-end close, reconciliation, Excel.",
            "secondaryLocations": [{"Name": "Hyderabad, Telangana, India"}] if i == 0 else []}


def _board() -> Board:
    return Board(company="Acme Bank", company_slug="acme-bank", platform="oracle", token=TOKEN)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch) -> None:
    monkeypatch.setattr(oracle, "PAGE_DELAY_S", 0)


def _client(seen: list[str], india_count: int = 30, status: int = 200) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if status != 200:
            return httpx.Response(status, text="bad request")
        finder = parse_qs(urlparse(str(request.url)).query)["finder"][0]
        seen.append(finder)
        assert finder.startswith("findReqs;siteNumber=LateralHiring,")
        facets = [f for f in FACETS if f["Name"] != "India" or india_count]
        if "selectedLocationsFacet=300000000228786" not in finder:
            return httpx.Response(200, json={"items": [{"TotalJobsCount": 558, "locationsFacet": facets,
                                                        "requisitionList": []}]})
        offset = int(finder.split("offset=")[1].split(",")[0])
        reqs = [_req(i) for i in range(offset, min(offset + oracle.PAGE_SIZE, india_count))]
        return httpx.Response(200, json={"items": [{"TotalJobsCount": india_count, "requisitionList": reqs}]})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_pages_through_india_jobs_only() -> None:
    seen: list[str] = []
    postings = oracle.fetch(_client(seen), _board())
    assert len(postings) == 30 and len(seen) == 3  # facets + 2 pages of 25
    p = postings[0]
    assert p.platform == "oracle" and p.native_id == "1000"
    assert p.url == "https://acme.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/LateralHiring/job/1000"
    assert p.location_raw == "Bengaluru, Karnataka, India"
    assert "Hyderabad, Telangana, India" in p.locations_all and "India" in p.locations_all
    assert "reconciliation" in p.description_text and p.platform_published_at.year == 2026
    assert FETCHERS["oracle"] is oracle.fetch


def test_no_india_jobs_and_unknown_site() -> None:
    assert oracle.fetch(_client([], india_count=0), _board()) == []
    with pytest.raises(BoardNotFound):
        oracle.fetch(_client([], status=400), _board())
    with pytest.raises(ValueError):
        oracle.parse_token("not-a-token")


def test_finance_profile_matches_bank_controller_roles() -> None:
    fin = load_profile(Path(__file__).resolve().parents[1] / "profiles" / "finance.example.yaml")

    def job(title: str) -> Job:
        return Job(posting_key=title, company="Acme Bank", title=title, url="u",
                   location="Bengaluru, Karnataka, India")

    for t in ("Controllers - Investment Accounting - Associate - Bengaluru",
              "Controllers-Product Controllers-Senior Analyst- Bengaluru",
              "Global Banking & Markets Operations - Reg Reporting - Analyst - Bengaluru"):
        assert score(job(t), fin), t
    assert score(job("Financial Controller - India"), fin) is None
