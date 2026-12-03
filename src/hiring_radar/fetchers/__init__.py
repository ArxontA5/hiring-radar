"""Per-platform fetchers. Each exposes `fetch(client, board) -> list[Posting]`."""

from . import ashby, eightfold, greenhouse, lever, oracle, remote_boards, successfactors, workday
from .base import BoardNotFound, FetchFn

FETCHERS: dict[str, FetchFn] = {
    "greenhouse": greenhouse.fetch,
    "lever": lever.fetch,
    "ashby": ashby.fetch,
    "workday": workday.fetch,  # large employers' India offices (GCCs)
    "oracle": oracle.fetch,  # Oracle Recruiting Cloud: banks (Goldman Sachs, JPMorgan...)
    "eightfold": eightfold.fetch,  # Eightfold PCSX search (Morgan Stanley)
    "successfactors": successfactors.fetch,  # SAP SuccessFactors career sites, via sitemap (HSBC)
    # remote job boards: one board per feed, many companies (company_name set per posting)
    "himalayas": remote_boards.himalayas,
    "jobicy": remote_boards.jobicy,
    "remoteok": remote_boards.remoteok,
    "remotive": remote_boards.remotive,
}

__all__ = ["FETCHERS", "BoardNotFound"]
