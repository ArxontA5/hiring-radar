"""Per-platform ATS fetchers. Each exposes `fetch(client, board) -> list[Posting]`."""

from . import ashby, greenhouse, lever
from .base import BoardNotFound, FetchFn

FETCHERS: dict[str, FetchFn] = {
    "greenhouse": greenhouse.fetch,
    "lever": lever.fetch,
    "ashby": ashby.fetch,
}

__all__ = ["FETCHERS", "BoardNotFound"]
