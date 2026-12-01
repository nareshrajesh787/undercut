"""Fetch session-level JSON from the pinned TracingInsights season repos (SPEC §5.1).

Only the sparse-checkout patterns from SPEC §5.1 are materialised. Telemetry
(`*_tel.json`), `images/`, `radio/` and `joblib/` are never checked out (CLAUDE.md #5).
I/O lives here, not in the parsers.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

LOG = logging.getLogger(__name__)

SPARSE_PATTERNS: tuple[str, ...] = (
    "/*/Race/session_laptimes.json",
    "/*/Race/rcm.json",
    "/*/Race/weather.json",
    "/*/Race/corners.json",
    "/*/Race/session_info.json",
    "/*/Race/drivers.json",
    "/*/Practice 1/session_laptimes.json",
    "/*/Practice 2/session_laptimes.json",
    "/*/Practice 3/session_laptimes.json",
    "/*/Qualifying/session_laptimes.json",
    "/*/Sprint/session_laptimes.json",
)

FORBIDDEN_MARKERS: tuple[str, ...] = ("_tel.json", "/images/", "/radio/", "/joblib/")


def _git(args: list[str], cwd: Path) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=False, timeout=1800
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {cwd}: {proc.stderr.strip()[-400:]}")
    return proc.stdout.strip()


def load_manifest(path: Path) -> dict[str, dict[str, str]]:
    seasons: dict[str, dict[str, str]] = json.loads(path.read_text())["seasons"]
    return seasons


def fetch_season(season: str, repo: str, sha: str, dest: Path) -> Path:
    """Materialise `repo` at exactly `sha` into `dest` using the SPEC §5.1 sparse patterns."""
    dest.mkdir(parents=True, exist_ok=True)
    if not (dest / ".git").exists():
        _git(["init", "-q"], dest)
        _git(["remote", "add", "origin", repo + ".git"], dest)
    _git(["sparse-checkout", "init", "--no-cone"], dest)
    (dest / ".git" / "info" / "sparse-checkout").write_text("\n".join(SPARSE_PATTERNS) + "\n")
    try:
        head = _git(["rev-parse", "HEAD"], dest)
    except RuntimeError:
        head = ""
    if head != sha:
        LOG.info("fetching %s at %s", season, sha[:8])
        _git(["fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", sha], dest)
        _git(["checkout", "-q", "--force", sha], dest)
    return dest


def fetch_all(manifest_path: Path, raw_dir: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for season, entry in load_manifest(manifest_path).items():
        out[season] = fetch_season(season, entry["repo"], entry["sha"], raw_dir / season)
    return out
