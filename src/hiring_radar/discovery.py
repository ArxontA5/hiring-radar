"""Discover India-hiring job boards from open community board lists (design §4.1).

State lives on the data branch (`<state>/discovery/checked.csv`): one row per board ever checked,
which doubles as the cursor. Each run checks a bounded number of not-yet-checked (or due-for-recheck)
boards per platform, politely, then optionally appends accepted boards to `companies.yaml` so the
workflow can open a review PR. Nothing reaches the collector without a human merging that PR.
"""

import csv
import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from .companies import load_boards, slugify
from .fetchers import FETCHERS, BoardNotFound
from .geo import is_bangalore, is_india, location_text
from .http import redact, request_with_retry
from .models import Board

UPSTREAM_REPO = "Riley-Dorrington/job-board-aggregator"
UPSTREAM_LISTS = {
    "greenhouse": "data/greenhouse_companies.json",
    "lever": "data/lever_companies.json",
    "ashby": "data/ashby_companies.json",
}
MIN_INDIA_POSTINGS = 3
# How long a verdict stands before the board is checked again.
RECHECK_AFTER = {
    "no_india": timedelta(days=90),  # companies open India offices
    "empty": timedelta(days=30),
    "not_found": timedelta(days=180),
    "error": timedelta(days=7),
}
CHECKED_FIELDS = [
    "platform", "token", "status", "company_guess", "india_postings", "bangalore_postings",
    "total_postings", "checked_at", "discovered_via", "error",
]
DISCOVERED_MARKER = "# --- Discovered: pending review (open board lists) ---"


@dataclass
class CheckResult:
    platform: str
    token: str
    status: str  # accepted | no_india | empty | not_found | error
    company_guess: str = ""
    india_postings: int = 0
    bangalore_postings: int = 0
    total_postings: int = 0
    checked_at: str = ""
    discovered_via: str = ""
    error: str = ""


@dataclass
class Upstream:
    sha: str
    boards: dict[str, list[str]] = field(default_factory=dict)

    @property
    def tag(self) -> str:
        return f"job-board-aggregator@{self.sha[:12]}"


# ---------------------------------------------------------------- upstream lists

def fetch_upstream(client: httpx.Client) -> Upstream:
    """Pin the upstream commit, then read every board list at exactly that commit."""
    headers = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    sha = request_with_retry(
        client, "GET", f"https://api.github.com/repos/{UPSTREAM_REPO}/commits/main", headers=headers
    ).json()["sha"]
    boards: dict[str, list[str]] = {}
    for platform, path in UPSTREAM_LISTS.items():
        data = request_with_retry(
            client, "GET", f"https://raw.githubusercontent.com/{UPSTREAM_REPO}/{sha}/{path}"
        ).json()
        boards[platform] = parse_board_list(data)
    return Upstream(sha=sha, boards=boards)


def parse_board_list(data) -> list[str]:
    if not isinstance(data, list):
        raise ValueError(f"expected a JSON list of board tokens, got {type(data).__name__}")
    return sorted({str(t).strip() for t in data if isinstance(t, str) and t.strip()})


# ---------------------------------------------------------------- state

def load_checked(path: Path) -> dict[tuple[str, str], dict]:
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as f:
        return {(r["platform"], r["token"].lower()): r for r in csv.DictReader(f)}


def save_checked(path: Path, rows: dict[tuple[str, str], dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CHECKED_FIELDS)
        writer.writeheader()
        for key in sorted(rows):
            writer.writerow({k: rows[key].get(k, "") for k in CHECKED_FIELDS})


def load_blocklist(path: Path) -> set[tuple[str, str]]:
    """`platform:token` per line; reviewers add boards they rejected in a discovery PR."""
    if not path.exists():
        return set()
    out = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" in line:
            platform, token = line.split(":", 1)
            out.add((platform.strip(), token.strip().lower()))
    return out


def is_due(row: dict | None, now: datetime) -> bool:
    """Never checked, or the previous verdict has expired. Accepted boards are never re-queued."""
    if row is None:
        return True
    window = RECHECK_AFTER.get(row.get("status", ""))
    if window is None:
        return False
    try:
        checked = datetime.fromisoformat(row["checked_at"])
    except (KeyError, ValueError):
        return True
    return now - checked >= window


def plan_checks(
    upstream: Upstream,
    known: set[tuple[str, str]],
    blocked: set[tuple[str, str]],
    checked: dict[tuple[str, str], dict],
    budget_per_platform: int,
    now: datetime,
) -> dict[str, list[str]]:
    plan: dict[str, list[str]] = {}
    for platform, tokens in upstream.boards.items():
        queue = [
            t for t in tokens
            if (platform, t.lower()) not in known
            and (platform, t.lower()) not in blocked
            and is_due(checked.get((platform, t.lower())), now)
        ]
        plan[platform] = queue[:budget_per_platform]
    return plan


# ---------------------------------------------------------------- checking

def guess_company(platform: str, token: str, names: list[str]) -> str:
    for name in names:
        if name and name.strip():
            return name.strip()
    return token.replace("-", " ").replace("_", " ").strip().title()


def check_board(client: httpx.Client, platform: str, token: str, discovered_via: str) -> CheckResult:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    board = Board(company=token, company_slug=token, platform=platform, token=token)
    base = dict(platform=platform, token=token, checked_at=now, discovered_via=discovered_via)
    try:
        postings = FETCHERS[platform](client, board)
    except BoardNotFound:
        return CheckResult(status="not_found", **base)
    except Exception as exc:
        return CheckResult(status="error", error=redact(f"{type(exc).__name__}: {exc}")[:200], **base)
    texts = [location_text(p) for p in postings]
    india = sum(1 for t in texts if is_india(t))
    blr = sum(1 for t in texts if is_bangalore(t))
    if not postings:
        status = "empty"
    elif india >= MIN_INDIA_POSTINGS:
        status = "accepted"
    else:
        status = "no_india"
    return CheckResult(
        status=status,
        company_guess=guess_company(platform, token, [p.company_name for p in postings[:5]]),
        india_postings=india,
        bangalore_postings=blr,
        total_postings=len(postings),
        **base,
    )


def run_checks(
    plan: dict[str, list[str]],
    discovered_via: str,
    delay_s: float,
    client_factory,
    on_result,
) -> None:
    """One sequential, rate-limited queue per platform host; platforms run in parallel."""

    def worker(platform: str, tokens: list[str]) -> None:
        with client_factory() as client:
            for i, token in enumerate(tokens):
                if i:
                    time.sleep(delay_s)
                on_result(check_board(client, platform, token, discovered_via))

    threads = [threading.Thread(target=worker, args=(p, ts)) for p, ts in plan.items() if ts]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


# ---------------------------------------------------------------- proposing

def propose_entries(
    companies_path: Path,
    checked: dict[tuple[str, str], dict],
    blocked: set[tuple[str, str]],
) -> list[dict]:
    """Append accepted, not-yet-listed boards to companies.yaml under the discovered marker."""
    existing = load_boards(companies_path)
    known = {(b.platform, b.token.lower()) for b in existing}
    used_slugs = {b.company_slug for b in existing}
    new_rows = [
        r for key, r in sorted(checked.items())
        if r["status"] == "accepted" and key not in known and key not in blocked
    ]
    if not new_rows:
        return []
    lines = []
    for r in new_rows:
        slug = slugify(r["company_guess"]) or slugify(r["token"])
        if slug in used_slugs:
            slug = slugify(f"{r['company_guess']}-{r['platform']}-{r['token']}")
        used_slugs.add(slug)
        lines.append(
            "- { company: %s, slug: %s, discovered_via: %s, boards: [{ platform: %s, token: %s }], "
            "tags: [discovered] }  # india=%s blr=%s total=%s"
            % (
                json.dumps(r["company_guess"]), json.dumps(slug), json.dumps(r["discovered_via"]),
                r["platform"], json.dumps(r["token"]), r["india_postings"], r["bangalore_postings"],
                r["total_postings"],
            )
        )
    text = companies_path.read_text(encoding="utf-8").rstrip("\n") + "\n"
    if DISCOVERED_MARKER not in text:
        text += f"\n{DISCOVERED_MARKER}\n"
    companies_path.write_text(text + "\n".join(lines) + "\n", encoding="utf-8")
    load_boards(companies_path)  # fail loudly if what we wrote doesn't parse
    return new_rows


def pr_body(new_rows: list[dict], upstream_tag: str, stats: dict) -> str:
    rows = sorted(new_rows, key=lambda r: -int(r["india_postings"]))
    table = "\n".join(
        f"| {r['company_guess']} | `{r['platform']}:{r['token']}` | {r['india_postings']} | "
        f"{r['bangalore_postings']} | {r['total_postings']} |"
        for r in rows
    )
    return (
        f"Automated discovery from [{UPSTREAM_REPO}](https://github.com/{UPSTREAM_REPO}) (`{upstream_tag}`).\n\n"
        f"Proposes **{len(rows)}** boards with at least {MIN_INDIA_POSTINGS} India postings. Review before merging:\n"
        "- fix company names guessed from board tokens\n"
        "- merge duplicates (one company, several boards) into a single entry\n"
        "- to reject a board, delete its line here **and** add `platform:token` to "
        "`data/discovery_blocklist.txt` so it isn't proposed again\n\n"
        "| company (guess) | board | India | Bengaluru | total |\n|---|---|---|---|---|\n"
        f"{table}\n\n"
        f"Run stats: `{json.dumps(stats)}`\n"
    )


def discover(
    companies_path: Path,
    state_dir: Path,
    blocklist_path: Path,
    budget_per_platform: int,
    write_companies: bool,
    delay_s: float = 1.0,
    client_factory=None,
    upstream: Upstream | None = None,
    now: datetime | None = None,
) -> dict:
    from .run import USER_AGENT  # avoid import cycle at module load

    now = now or datetime.now(timezone.utc)
    client_factory = client_factory or (
        lambda: httpx.Client(timeout=30.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    )
    if upstream is None:
        with client_factory() as client:
            upstream = fetch_upstream(client)

    checked_path = state_dir / "discovery" / "checked.csv"
    checked = load_checked(checked_path)
    blocked = load_blocklist(blocklist_path)
    known = {(b.platform, b.token.lower()) for b in load_boards(companies_path)}
    plan = plan_checks(upstream, known, blocked, checked, budget_per_platform, now)

    lock = threading.Lock()
    counts: dict[str, int] = {}
    last_save = [time.monotonic()]

    def on_result(res: CheckResult) -> None:
        with lock:
            checked[(res.platform, res.token.lower())] = asdict(res)
            counts[res.status] = counts.get(res.status, 0) + 1
            if time.monotonic() - last_save[0] > 60:  # checkpoint: a killed run keeps its progress
                save_checked(checked_path, checked)
                last_save[0] = time.monotonic()

    run_checks(plan, upstream.tag, delay_s, client_factory, on_result)
    save_checked(checked_path, checked)

    remaining = {
        p: sum(
            1 for t in toks
            if (p, t.lower()) not in known and (p, t.lower()) not in blocked
            and is_due(checked.get((p, t.lower())), now)
        )
        for p, toks in upstream.boards.items()
    }
    stats = {
        "upstream": upstream.tag,
        "checked_this_run": sum(len(v) for v in plan.values()),
        "by_status": counts,
        "accepted_total": sum(1 for r in checked.values() if r["status"] == "accepted"),
        "remaining_unchecked": remaining,
    }
    if write_companies:
        new_rows = propose_entries(companies_path, checked, blocked)
        stats["proposed"] = len(new_rows)
        body_path = state_dir / "discovery" / "pr_body.md"
        if new_rows:
            body_path.write_text(pr_body(new_rows, upstream.tag, stats), encoding="utf-8")
        elif body_path.exists():
            body_path.unlink()
    return stats
