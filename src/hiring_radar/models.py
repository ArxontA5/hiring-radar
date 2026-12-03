import hashlib
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Platform = Literal["greenhouse", "lever", "ashby", "workday", "oracle", "eightfold", "successfactors", "himalayas", "jobicy", "remoteok", "remotive"]


class Board(BaseModel):
    """One public ATS job board belonging to a company."""

    company: str
    company_slug: str
    platform: Platform
    token: str
    tags: list[str] = Field(default_factory=list)
    discovered_via: str = "manual"  # provenance: manual | probe-YYYY-MM-DD | job-board-aggregator@<sha>

    @property
    def board_id(self) -> str:
        return f"{self.platform}:{self.token}"


class Posting(BaseModel):
    """Canonical, platform-independent job posting as observed in one run."""

    company_slug: str
    platform: Platform
    board_token: str
    native_id: str
    title: str
    url: str
    location_raw: str = ""
    locations_all: list[str] = Field(default_factory=list)
    department: str = ""
    team: str = ""
    employment_type: str = ""
    workplace_type: str = ""
    is_remote: bool | None = None
    platform_published_at: datetime | None = None
    description_text: str = ""
    comp_min: float | None = None
    comp_max: float | None = None
    comp_currency: str = ""
    comp_interval: str = ""
    source: str = "live"  # provenance: live | backfill:<dataset>
    company_name: str = ""  # as published by the source (Greenhouse, remote job boards); stored since 2026-11-28

    @property
    def posting_key(self) -> str:
        return f"{self.platform}:{self.board_token}:{self.native_id}"

    @property
    def description_hash(self) -> str:
        """Content address for the description; stored once in the descriptions table."""
        if not self.description_text:
            return ""
        return hashlib.sha1(self.description_text.encode("utf-8")).hexdigest()
