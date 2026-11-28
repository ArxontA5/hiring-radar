import json
from datetime import date

import httpx
import pytest

from hiring_radar.feed import digest
from hiring_radar.match import Job, Match
from hiring_radar.sheet import rows, sync


def _match(key: str = "lever:acme:1") -> Match:
    job = Job(posting_key=key, company="Acme", title="Backend Engineer", url="https://x/1",
              location="Bengaluru, India | Bangalore")
    return Match(job=job, score=62, segments=["india"], reasons=["role: backend", "skills: python"], pay="₹20L",
                 skills=["python", "kafka"])


def test_rows_are_flat_and_list_every_location() -> None:
    (r,) = rows([_match()])
    assert r == {"key": "lever:acme:1", "segment": "india", "score": 62, "title": "Backend Engineer",
                 "company": "Acme", "location": "Bengaluru, India | Bangalore", "pay": "₹20L",
                 "why": "role: backend; skills: python", "url": "https://x/1", "skills": "python, kafka"}


def test_sync_follows_apps_script_redirect_and_returns_suppressed() -> None:
    sent = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "script.google.com":
            sent.update(json.loads(request.content))
            return httpx.Response(302, headers={"Location": "https://script.googleusercontent.com/echo"})
        return httpx.Response(200, json={"ok": True, "added": 1, "updated": 0, "closed": 0,
                                         "suppress": ["lever:acme:9"]})

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    reply = sync("https://script.google.com/macros/s/X/exec", "s3", "2026-11-28", [_match()], client)
    assert reply["suppress"] == ["lever:acme:9"]
    assert sent["secret"] == "s3" and sent["run_date"] == "2026-11-28" and len(sent["rows"]) == 1


def test_sync_raises_when_refused() -> None:
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"ok": False, "error": "unauthorized"})))
    with pytest.raises(RuntimeError, match="unauthorized"):
        sync("https://script.google.com/x", "wrong", "2026-11-28", [], client)


def test_digest_links_the_sheet() -> None:
    url = "https://docs.google.com/spreadsheets/d/abc"
    assert url in digest([], date(2026, 11, 28), sheet_url=url)[0]
    assert digest([_match()], date(2026, 11, 28), sheet_url=url)[-1].endswith(url)
    assert "All matches" not in digest([_match()], date(2026, 11, 28))[0]
