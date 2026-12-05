"""Eightfold (Morgan Stanley) and SuccessFactors sitemap (HSBC) fetchers."""

import httpx
import pytest

from hiring_radar.fetchers import FETCHERS, BoardNotFound, eightfold, successfactors
from hiring_radar.models import Board


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch) -> None:
    monkeypatch.setattr(eightfold, "PAGE_DELAY_S", 0)


# ----------------------------------------------------------------------------- eightfold

EF_TOKEN = "acme.eightfold.ai/acme.com"


def _pos(i: int, loc: str = "Bengaluru, Karnataka, India") -> dict:
    return {"id": 5000 + i, "displayJobId": f"JR{i}", "name": f"Fund Accounting Analyst {i}", "locations": [loc],
            "postedTs": 1795392000, "department": "Finance", "workLocationOption": "Hybrid",
            "positionUrl": f"/careers/job/{5000 + i}"}


def test_eightfold_pages_and_keeps_india_only() -> None:
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/pcsx/search"
        q = request.url.params
        assert q["domain"] == "acme.com" and q["location"] == "India"
        start = int(q["start"])
        seen.append(start)
        page = [_pos(i) for i in range(start, min(start + 10, 14))]
        if start == 0:
            page[1] = _pos(1, "Singapore")  # the India search also returns some non-India jobs
        return httpx.Response(200, json={"status": 200, "data": {"count": 14, "positions": page}})

    board = Board(company="Acme", company_slug="acme", platform="eightfold", token=EF_TOKEN)
    ps = eightfold.fetch(httpx.Client(transport=httpx.MockTransport(handler)), board)
    assert seen == [0, 10] and len(ps) == 13
    p = ps[0]
    assert p.platform == "eightfold" and p.native_id == "JR0" and p.url == "https://acme.eightfold.ai/careers/job/5000"
    assert p.workplace_type == "hybrid" and p.platform_published_at.year == 2026
    assert FETCHERS["eightfold"] is eightfold.fetch


def test_eightfold_refused_is_not_found() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403, json={"message": "no"})))
    board = Board(company="Acme", company_slug="acme", platform="eightfold", token=EF_TOKEN)
    with pytest.raises(BoardNotFound):
        eightfold.fetch(client, board)
    with pytest.raises(ValueError):
        eightfold.parse_token("acme.com")


# ----------------------------------------------------------------------------- successfactors

SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://apply.careers.acme.com/job/Bangalore-Senior-Fund-Administrator-Traditional-Fund-Accounting-KA-560103/1358907957/</loc><lastmod>2026-11-28</lastmod></url>
<url><loc>https://apply.careers.acme.com/job/Hyderabad-Analyst%2C-Accounts-Payable-TS-500081/1348823657/</loc><lastmod>2026-11-30</lastmod></url>
<url><loc>https://apply.careers.acme.com/job/Kowloon-City-Head-of-Digital-Delivery%2C-HK-Kowl/1364882757/</loc></url>
<url><loc>https://apply.careers.acme.com/job/London-Analyst-LND-EC2V/1364800000/</loc></url>
<url><loc>https://apply.careers.acme.com/content/About-Us/</loc></url>
</urlset>"""


def test_successfactors_reads_india_jobs_from_sitemap() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/sitemap.xml"  # never the robots-disallowed /services/ feeds
        return httpx.Response(200, text=SITEMAP)

    board = Board(company="Acme Bank", company_slug="acme-bank", platform="successfactors",
                  token="apply.careers.acme.com")
    ps = successfactors.fetch(httpx.Client(transport=httpx.MockTransport(handler)), board)
    assert [(p.native_id, p.title, p.location_raw) for p in ps] == [
        ("1358907957", "Senior Fund Administrator Traditional Fund Accounting", "Bangalore, India"),
        ("1348823657", "Analyst, Accounts Payable", "Hyderabad, India"),
    ]
    assert ps[0].platform_published_at.day == 28 and "India" in ps[0].locations_all
    assert FETCHERS["successfactors"] is successfactors.fetch


def test_successfactors_job_url_parsing() -> None:
    assert successfactors.parse_job_url("https://x/job/Pune-Payroll-Specialist-MH-411014/123/") == \
        ("123", "Pune", "Payroll Specialist")
    assert successfactors.parse_job_url("https://x/job/Singapore-Analyst-SG-018983/9/") is None
    assert successfactors.parse_job_url("https://x/job/Some-Town-Clerk-KA-560001/7/")[1] == ""


def test_successfactors_city_prefixed_slugs() -> None:
    p = successfactors.parse_job_url
    assert p("https://jobs.cargill.com/job/Bangalore-RTR-Accountant-Analyst-Karn-560087/1330985057") ==         ("1330985057", "Bangalore", "RTR Accountant Analyst")
    assert p("https://jobs.netapp.com/job/Bangalore%2C-Karnataka-Financial-Analyst/1405551500/") ==         ("1405551500", "Bangalore", "Financial Analyst")
    assert p("https://jobs.standardchartered.com/job/Chennai-Analyst%2C-Hedge-Accounting/42/") ==         ("42", "Chennai", "Analyst, Hedge Accounting")
    assert p("https://jobs.cargill.com/job/Arjona-Operador-Empaque-Arjona-Boli-131020/1371981357/") is None
    assert p("https://jobs.standardchartered.com/job/Singapore-Director-(SingaporeIndia)/1375303157/") is None
    assert p("https://x/job/Hyderabad-Clerk-SD-710000/5/") is None  # another country's state + postcode
