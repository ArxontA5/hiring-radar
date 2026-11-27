import html
import re
from datetime import datetime, timezone
from typing import Any, Callable

import httpx

from ..http import request_with_retry
from ..models import Board, Posting

# 404 is a real answer (board gone/renamed), not a transient failure: don't retry it.
FETCH_RETRY_STATUS = frozenset({429, 500, 502, 503, 504})


class BoardNotFound(Exception):
    """The ATS returned 404 for this board token."""


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t\r\f\v]+")
_NL_RE = re.compile(r"\n{3,}")


def html_to_text(raw: str) -> str:
    """Cheap HTML -> text (Greenhouse ships HTML-escaped HTML). Good enough for skill matching."""
    if not raw:
        return ""
    text = html.unescape(html.unescape(raw))
    text = re.sub(r"(?i)<\s*(br|/p|/li|/h\d|/div)\s*/?>", "\n", text)
    text = _TAG_RE.sub(" ", text)
    text = _WS_RE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return _NL_RE.sub("\n\n", text).strip()


def parse_iso(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_epoch_ms(value: Any) -> datetime | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
    return None


def get_json(client: httpx.Client, url: str) -> Any:
    try:
        resp = request_with_retry(client, "GET", url, max_attempts=3, retry_status=FETCH_RETRY_STATUS)
    except httpx.HTTPStatusError as exc:
        if exc.response is not None and exc.response.status_code == 404:
            raise BoardNotFound(url) from exc
        raise
    return resp.json()


FetchFn = Callable[[httpx.Client, Board], list[Posting]]
