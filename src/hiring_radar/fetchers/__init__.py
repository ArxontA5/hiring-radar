"""Per-platform fetchers. Each exposes `fetch(client, board) -> list[Posting]`."""

from . import ashby, greenhouse, lever, oracle, remote_boards, workday
from .base import BoardNotFound, FetchFn

FETCHERS: dict[str, FetchFn] = {
    "greenhouse": greenhouse.fetch,
    "lever": lever.fetch,
    "ashby": ashby.fetch,
    "workday": workday.fetch,  # large employers' India offices (GCCs)
    "oracle": oracle.fetch,  # Oracle Recruiting Cloud: banks (Goldman Sachs, JPMorgan...)
    # remote job boards: one board per feed, many companies (company_name set per posting)
    "himalayas": remote_boards.himalayas,
    "jobicy": remote_boards.jobicy,
    "remoteok": remote_boards.remoteok,
    "remotive": remote_boards.remotive,
}

__all__ = ["FETCHERS", "BoardNotFound"]
