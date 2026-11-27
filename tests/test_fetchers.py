import json
from pathlib import Path

import httpx
import pytest

from hiring_radar.fetchers import FETCHERS, BoardNotFound
from hiring_radar.fetchers.base import html_to_text
from hiring_radar.models import Board

FIXTURES = Path(__file__).parent / "fixtures"


def _client(payload, status: int = 200) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=payload, request=request)

    return httpx.Client(transport=httpx.MockTransport(handler))


def _board(platform: str) -> Board:
    return Board(company="Acme", company_slug="acme", platform=platform, token="acme")


def _load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_greenhouse_normalizes_and_skips_bad_rows() -> None:
    postings = FETCHERS["greenhouse"](_client(_load("greenhouse.json")), _board("greenhouse"))
    assert [p.native_id for p in postings] == ["7001", "7003"]  # empty title dropped
    p = postings[0]
    assert p.posting_key == "greenhouse:acme:7001"
    assert p.location_raw == "Bengaluru, India"
    assert p.locations_all == ["Bengaluru, India", "Bengaluru, Karnataka, India"]
    assert p.department == "Engineering / Payments"
    assert p.platform_published_at.isoformat() == "2026-10-08T09:10:53-04:00"
    assert "Go" in p.description_text and "<" not in p.description_text and "&amp;" not in p.description_text
    assert postings[1].location_raw == ""  # null location tolerated


def test_lever_normalizes_lists_and_epoch() -> None:
    postings = FETCHERS["lever"](_client(_load("lever.json")), _board("lever"))
    assert len(postings) == 1
    p = postings[0]
    assert p.title == "SDE-2, Platform"
    assert p.locations_all == ["Bangalore, Karnataka", "Remote - India"]
    assert p.employment_type == "Full Time Employee"
    assert p.is_remote is False and p.workplace_type == "hybrid"
    assert p.platform_published_at.year == 2025
    assert "Kafka" in p.description_text and "Requirements" in p.description_text


def test_ashby_parses_salary_and_respects_is_listed() -> None:
    postings = FETCHERS["ashby"](_client(_load("ashby.json")), _board("ashby"))
    assert [p.native_id for p in postings] == ["uuid-1", "uuid-3"]
    p = postings[0]
    assert (p.comp_min, p.comp_max, p.comp_currency, p.comp_interval) == (4_000_000, 6_000_000, "INR", "1 YEAR")
    assert p.locations_all == ["Bengaluru", "Remote (India)"]
    assert postings[1].comp_min is None


@pytest.mark.parametrize("platform", ["greenhouse", "lever", "ashby"])
def test_404_raises_board_not_found(platform: str) -> None:
    with pytest.raises(BoardNotFound):
        FETCHERS[platform](_client({"error": "nope"}, status=404), _board(platform))


@pytest.mark.parametrize("platform,payload", [("greenhouse", []), ("lever", {"jobs": []}), ("ashby", [])])
def test_unexpected_shape_raises(platform: str, payload) -> None:
    with pytest.raises(ValueError):
        FETCHERS[platform](_client(payload), _board(platform))


def test_html_to_text_handles_double_escaped_html() -> None:
    assert html_to_text("&lt;p&gt;A &amp;amp; B&lt;/p&gt;&lt;p&gt;C&lt;/p&gt;") == "A & B\nC"
