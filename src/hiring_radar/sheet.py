"""Sync personal matches to a private Google Sheet via its Apps Script web app (design §17).

The sheet is the user's tracker: every open match is a row they can mark applied / not interested.
Each run sends all open matches; the script appends new ones, refreshes the rest, dates the ones that
disappeared, and answers with the keys the user marked, which the Telegram digest then skips.
The script lives in `scripts/sheet_sync.gs`.
"""

import httpx

from .http import request_with_retry
from .match import Match


def rows(matches: list[Match]) -> list[dict]:
    return [
        {
            "key": m.job.posting_key,
            "segment": "gig" if "gig" in m.segments else m.segments[0],
            "score": m.score,
            "title": m.job.title,
            "company": m.job.company,
            # all locations: the one that qualified a job is often not the first
            # (Meridial: "United States of America | Worldwide - Remote")
            "location": " | ".join(dict.fromkeys(x for x in m.job.location.split(" | ") if x))[:120],
            "pay": m.pay,
            "why": "; ".join(m.reasons),
            "url": m.job.url,
            "skills": ", ".join(m.skills),  # full list, for the dashboard's skills-in-demand panel
        }
        for m in matches
    ]


def sync(url: str, secret: str, run_date: str, matches: list[Match], client: httpx.Client | None = None) -> dict:
    """POST the open matches; returns the script's reply ({ok, added, updated, closed, archived, suppress})."""
    own = client is None
    # Apps Script answers a POST with a 302 to the result; follow it.
    client = client or httpx.Client(timeout=120.0, follow_redirects=True)
    try:
        resp = request_with_retry(client, "POST", url, json={"secret": secret, "run_date": run_date,
                                                             "rows": rows(matches)})
        reply = resp.json()
    finally:
        if own:
            client.close()
    if not isinstance(reply, dict) or not reply.get("ok"):
        raise RuntimeError(f"sheet sync refused: {reply.get('error') if isinstance(reply, dict) else reply!r}")
    return reply
