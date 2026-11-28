from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from hiring_radar.companies import load_boards
from hiring_radar.discovery import (
    DISCOVERED_MARKER,
    Upstream,
    check_board,
    discover,
    is_due,
    load_blocklist,
    load_checked,
    parse_board_list,
    plan_checks,
    pr_body,
    review_flags,
)
from hiring_radar.geo import is_bangalore, is_india
from hiring_radar.models import Posting

NOW = datetime(2026, 11, 28, tzinfo=timezone.utc)

SEEDS = """defaults:
  discovered_via: probe-2026-11-27
companies:
- { company: Known, boards: [{ platform: lever, token: known }] }
"""


def _lever(locations: list[str]) -> list[dict]:
    return [
        {"id": f"j{i}", "text": f"Role {i}", "categories": {"location": loc, "allLocations": [loc]}}
        for i, loc in enumerate(locations)
    ]


BOARDS = {
    "indiaco": _lever(["Bengaluru, India", "Bangalore, Karnataka", "Pune", "Remote - US"]),
    "usco": _lever(["New York", "Indianapolis, Indiana", "Remote - US"]),  # 'Indiana' must not count
    "emptyco": [],
    # no India office, but remote roles open worldwide/APAC: remote foreign jobs open to India
    "remoteco": _lever(["Remote - Worldwide", "Remote, APAC", "Anywhere", "Remote - US"]),
    # bare "Remote" is how US companies say US-remote: not enough on its own
    "bareremote": _lever(["Remote", "Remote", "Remote", "San Francisco"]),
}


def _client_factory():
    def handler(request: httpx.Request) -> httpx.Response:
        token = request.url.path.rstrip("/").split("/")[-1]
        if token in BOARDS:
            return httpx.Response(200, json=BOARDS[token], request=request)
        if token == "flaky":
            return httpx.Response(200, json={"not": "a list"}, request=request)
        return httpx.Response(404, json={}, request=request)

    return lambda: httpx.Client(transport=httpx.MockTransport(handler))


def test_geo_matching_is_conservative() -> None:
    assert is_india("Remote - India") and is_india("Gurugram, Haryana") and is_india("Bangalore, IND")
    assert not is_india("Indianapolis, Indiana") and not is_india("Indiana")
    assert is_bangalore("BLR office") and not is_bangalore("Hyderabad")


def test_parse_board_list_dedupes_and_sorts() -> None:
    assert parse_board_list(["b", "a", " a ", 3, ""]) == ["a", "b"]
    with pytest.raises(ValueError):
        parse_board_list({"a": 1})


@pytest.mark.parametrize(
    "status,age_days,due",
    [("no_india", 10, False), ("no_india", 91, True), ("error", 8, True), ("error", 2, False),
     ("not_found", 179, False), ("accepted", 999, False)],
)
def test_recheck_windows(status: str, age_days: int, due: bool) -> None:
    row = {"status": status, "checked_at": (NOW - timedelta(days=age_days)).isoformat(),
           "remote_open_postings": "0"}
    assert is_due(row, NOW) is due
    assert is_due(None, NOW)


def test_plan_skips_known_blocked_and_recent_and_respects_budget() -> None:
    up = Upstream(sha="abc", boards={"lever": ["a", "b", "c", "known", "blocked", "recent"]})
    checked = {("lever", "recent"): {"status": "no_india", "checked_at": NOW.isoformat(),
                                     "remote_open_postings": "0"}}
    plan = plan_checks(up, {("lever", "known")}, {("lever", "blocked")}, checked, 2, NOW)
    assert plan == {"lever": ["a", "b"]}


def test_check_board_classifies() -> None:
    with _client_factory()() as client:
        res = {t: check_board(client, "lever", t, "job-board-aggregator@abc") for t in
               ("indiaco", "usco", "emptyco", "gone", "flaky")}
    assert res["indiaco"].status == "accepted" and res["indiaco"].india_postings == 3
    assert res["indiaco"].bangalore_postings == 2 and res["indiaco"].company_guess == "Indiaco"
    assert res["usco"].status == "no_india" and res["usco"].india_postings == 0
    assert res["emptyco"].status == "empty"
    assert res["gone"].status == "not_found"
    assert res["flaky"].status == "error" and "ValueError" in res["flaky"].error


def test_remote_open_boards_qualify_and_old_verdicts_are_rechecked() -> None:
    with _client_factory()() as client:
        remote = check_board(client, "lever", "remoteco", "x")
        bare = check_board(client, "lever", "bareremote", "x")
    assert remote.status == "accepted" and remote.india_postings == 0 and remote.remote_open_postings == 3
    assert bare.status == "no_india" and bare.remote_open_postings == 0
    # judged under the India-only rule (no remote_open_postings column yet): check once more
    assert is_due({"status": "no_india", "checked_at": NOW.isoformat()}, NOW)


def test_remote_only_board_is_proposed_with_remote_tag(tmp_path: Path) -> None:
    companies = tmp_path / "companies.yaml"
    companies.write_text(SEEDS, encoding="utf-8")
    up = Upstream(sha="abcdef1234567890", boards={"lever": ["remoteco"]})
    discover(companies, tmp_path / "state", tmp_path / "none.txt", budget_per_platform=5, write_companies=True,
             delay_s=0, client_factory=_client_factory(), upstream=up, now=NOW)
    board = {b.token: b for b in load_boards(companies)}["remoteco"]
    assert board.tags == ["discovered", "remote"]
    body = (tmp_path / "state" / "discovery" / "pr_body.md").read_text(encoding="utf-8")
    assert "remote-open" in body and "| 0 | 0 | 3 | 4 |" in body


def test_discover_end_to_end_proposes_and_resumes(tmp_path: Path) -> None:
    companies = tmp_path / "companies.yaml"
    companies.write_text(SEEDS, encoding="utf-8")
    blocklist = tmp_path / "blocklist.txt"
    blocklist.write_text("lever:blockedco  # reviewer said no\n", encoding="utf-8")
    up = Upstream(sha="abcdef1234567890", boards={"lever": ["indiaco", "usco", "known", "blockedco", "gone"]})

    stats = discover(companies, tmp_path / "state", blocklist, budget_per_platform=2, write_companies=True,
                     delay_s=0, client_factory=_client_factory(), upstream=up, now=NOW)
    assert stats["checked_this_run"] == 2 and stats["remaining_unchecked"] == {"lever": 1}
    assert stats["proposed"] == 1  # indiaco accepted; usco rejected

    text = companies.read_text(encoding="utf-8")
    assert DISCOVERED_MARKER in text and "job-board-aggregator@abcdef123456" in text
    boards = {b.token: b for b in load_boards(companies)}
    assert boards["indiaco"].discovered_via == "job-board-aggregator@abcdef123456"
    assert boards["indiaco"].tags == ["discovered"]
    assert boards["known"].discovered_via == "probe-2026-11-27"
    assert (tmp_path / "state" / "discovery" / "pr_body.md").exists()

    # second run resumes where the first stopped and never re-proposes what is already listed
    stats2 = discover(companies, tmp_path / "state", blocklist, budget_per_platform=2, write_companies=True,
                      delay_s=0, client_factory=_client_factory(), upstream=up, now=NOW)
    assert stats2["checked_this_run"] == 1 and stats2["proposed"] == 0
    assert companies.read_text(encoding="utf-8").count('token: "indiaco"') == 1
    checked = load_checked(tmp_path / "state" / "discovery" / "checked.csv")
    assert {k[1]: v["status"] for k, v in checked.items()} == {
        "indiaco": "accepted", "usco": "no_india", "gone": "not_found"
    }


def test_blocklist_parsing(tmp_path: Path) -> None:
    f = tmp_path / "b.txt"
    f.write_text("# header\nlever:Foo\n\ngreenhouse:bar # note\nnonsense\n", encoding="utf-8")
    assert load_blocklist(f) == {("lever", "foo"), ("greenhouse", "bar")}


def _p(title: str, desc: str = "") -> Posting:
    return Posting(platform="lever", board_token="t", company_slug="t", native_id=title, title=title, url="u",
                   description_text=desc)


def test_review_flags() -> None:
    staffing = [_p(f"Engineer {i}", "We are hiring for our client, a US bank. Contract-to-hire.") for i in range(4)]
    assert review_flags(staffing + [_p("x")] * 2, "acme", "Acme") == ["staffing-text"]
    assert review_flags([_p("Engineer")] * 5, "bullpen-talent", "Bullpen Talent") == ["staffing-name"]
    gig = [_p(f"AI Trainer - Physics {i}") for i in range(5)] + [_p("Freelance Annotator"), _p("Engineer")]
    assert review_flags(gig, "agency", "Meridial") == ["gig"]
    assert review_flags([_p(f"Role {i}") for i in range(1000)], "big", "Big") == ["mass-posting"]
    # boilerplate on a product company's board, and too few hits, stay quiet
    product = [_p(f"Engineer {i}", "Our clients include banks. No recruitment agencies, please.") for i in range(9)]
    assert review_flags(product + [_p("Rater", "for our client")] * 2, "coupa", "Coupa") == []
    assert review_flags([], "x", "X") == []


def test_flags_reach_checked_csv_yaml_and_pr_body(tmp_path: Path) -> None:
    companies = tmp_path / "companies.yaml"
    companies.write_text(SEEDS, encoding="utf-8")
    BOARDS["acmeco"] = [
        {"id": f"s{i}", "text": f"Engineer {i}", "categories": {"location": "Bengaluru, India"},
         "descriptionPlain": "Hiring for our client, contract-to-hire."}
        for i in range(4)
    ]
    BOARDS["known2"] = _lever(["Bengaluru, India"] * 3)
    try:
        up = Upstream(sha="abcdef1234567890", boards={"lever": ["indiaco", "acmeco", "known2"]})
        # a second board whose guessed name equals an existing company is a possible duplicate
        companies.write_text(SEEDS.replace("company: Known,", "company: Known2,"), encoding="utf-8")
        stats = discover(companies, tmp_path / "state", tmp_path / "none.txt", budget_per_platform=5,
                         write_companies=True, delay_s=0, client_factory=_client_factory(), upstream=up, now=NOW)
    finally:
        del BOARDS["acmeco"], BOARDS["known2"]
    assert stats["proposed"] == 3
    checked = load_checked(tmp_path / "state" / "discovery" / "checked.csv")
    assert checked[("lever", "acmeco")]["flags"] == "staffing-text"
    assert checked[("lever", "indiaco")]["flags"] == ""
    text = companies.read_text(encoding="utf-8")
    assert "REVIEW: staffing-text" in text and "REVIEW: possible-duplicate" in text
    body = (tmp_path / "state" / "discovery" / "pr_body.md").read_text(encoding="utf-8")
    assert "**2 flagged for a closer look**" in body and "`staffing-text`:" in body
    table = body.split("|---|---|---|---|---|---|")[1]
    assert table.index("acmeco") < table.index("indiaco")  # flagged rows first


def test_pr_body_without_flags() -> None:
    row = {"company_guess": "A", "platform": "lever", "token": "a", "india_postings": 3,
           "bangalore_postings": 1, "total_postings": 5}
    assert "No board was flagged" in pr_body([row], "x@y", {})
