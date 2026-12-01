"""CI rejects any change to an existing forecast file (SPEC §9.3, CLAUDE.md #4)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parents[2] / "scripts" / "ci" / "forecast_append_only.py"


def git(repo: Path, *args: str) -> str:
    cmd = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
    out = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, check=True)
    return out.stdout.strip()


def commit(repo: Path, msg: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", msg)
    return git(repo, "rev-parse", "HEAD")


def guard(repo: Path, base: str, head: str) -> int:
    cmd = [sys.executable, str(GUARD), "--base", base, "--head", head]
    return subprocess.run(cmd, cwd=repo, capture_output=True, check=False).returncode


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    (tmp_path / "forecasts" / "2099").mkdir(parents=True)
    (tmp_path / "forecasts" / "2099" / "1-1.json").write_text('{"a": 1}\n')
    commit(tmp_path, "base")
    return tmp_path


def test_append_only_allows_new_forecast_and_other_files(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    (repo / "forecasts" / "2099" / "2-2.json").write_text("{}\n")
    (repo / "README.md").write_text("x\n")
    assert guard(repo, base, commit(repo, "add")) == 0


def test_append_only_rejects_edit(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    (repo / "forecasts" / "2099" / "1-1.json").write_text('{"a": 2}\n')
    assert guard(repo, base, commit(repo, "edit")) == 1


def test_append_only_rejects_delete(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    (repo / "forecasts" / "2099" / "1-1.json").unlink()
    assert guard(repo, base, commit(repo, "delete")) == 1


def test_append_only_rejects_rename(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "mv", "forecasts/2099/1-1.json", "forecasts/2099/9-9.json")
    assert guard(repo, base, commit(repo, "rename")) == 1
