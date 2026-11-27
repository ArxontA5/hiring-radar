"""Shared HTTP helpers: retry with backoff, Retry-After support, and secret redaction."""

import re
import time
from typing import Any

import httpx

RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}

_SECRET_PATTERNS = [
    re.compile(r"(token=)[^&\s'\"]+", re.IGNORECASE),
    re.compile(r"(api_key=)[^&\s'\"]+", re.IGNORECASE),
    re.compile(r"(/bot)\d+:[\w-]+"),
    re.compile(r"(Bearer\s+)[\w.-]+", re.IGNORECASE),
]


def redact(text: str) -> str:
    """Strip API tokens / bot tokens from strings before they are logged or sent to Telegram."""
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(r"\1***", text)
    return text


def _retry_delay(resp: httpx.Response | None, attempt: int, base: float) -> float:
    if resp is not None:
        header = resp.headers.get("Retry-After")
        if header and header.isdigit():
            return float(header)
        if resp.status_code == 429 and "json" in resp.headers.get("content-type", ""):
            try:
                retry_after = resp.json().get("parameters", {}).get("retry_after")
                if isinstance(retry_after, (int, float)):
                    return float(retry_after)
            except ValueError:
                pass
    return base * (2**attempt)


def request_with_retry(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    max_attempts: int = 3,
    backoff_base: float = 2.0,
    retry_status: set[int] | frozenset[int] = frozenset(RETRYABLE_STATUS),
    sleep=time.sleep,
    **kwargs: Any,
) -> httpx.Response:
    """Send a request, retrying transient network errors and 408/429/5xx with exponential backoff."""
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        resp: httpx.Response | None = None
        try:
            resp = client.request(method, url, **kwargs)
            if resp.status_code not in retry_status:
                resp.raise_for_status()
                return resp
            last_exc = httpx.HTTPStatusError(
                f"HTTP {resp.status_code} from {resp.request.url.host}", request=resp.request, response=resp
            )
        except httpx.TransportError as exc:
            last_exc = exc
        if attempt < max_attempts - 1:
            sleep(_retry_delay(resp, attempt, backoff_base))
    assert last_exc is not None
    raise last_exc
