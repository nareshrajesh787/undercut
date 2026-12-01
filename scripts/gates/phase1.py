"""Phase 1 acceptance gate: foundation and data (KICKOFF Phase 1; SPEC §5, §11, §12).

Usage:
    make gate-1                       # full gate, runs `make data`
    make gate-1 GATE_ARGS=--no-build  # reuse the existing lake; can never print PASS

Prints one PASS/FAIL/SKIP line per check and a final "GATE 1: PASS" or
"GATE 1: FAIL". Exits 0 only on PASS.

Contracts this gate fixes (where the SPEC leaves a name open):
  * Lake tables live at data/lake/<table>.parquet (file or partitioned directory).
  * `make data` writes data/lake/_build.json with {"source_shas": {"<season>": "<sha>"}}
    which must equal the SHAs pinned in data/manifest.json.
  * data/manifest.json: {"seasons": {"<season>": {"repo": "<url>", "sha": "<40 hex>"}}}.
  * Pandera schemas are exposed as `undercut.ingest.contracts.SCHEMAS`, a dict from the
    six table names to objects with a `.validate(df, lazy=True)` method.
  * Race sessions have session_type == "Race".
  * rules/<season>.yaml: top-level `rules:` list; every rule is a mapping with `id` and
    an http(s) `source_url`. Each season has a rule with `min_dry_compounds: 2`; 2025
    has a rule with `min_stops: 2` (Monaco); 2026 has no `min_stops` rule (SPEC §5.5).

The gate is owned by the project owner. Do not edit it to make a check pass (CLAUDE.md).
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
LAKE = ROOT / "data" / "lake"
SEASONS = (2022, 2023, 2024, 2025, 2026)
SHA_RE = re.compile(r"^[0-9a-f]{40}$")

# SPEC §5.3 minimum columns per table.
TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "sessions": (
        "season", "round", "event_name", "circuit_key", "circuit_name", "session_type",
        "total_laps", "start_utc", "is_sprint_weekend", "is_wet",
    ),
    "laps": (
        "season", "round", "circuit_key", "session_type", "driver", "team", "lap",
        "lap_time_s", "compound", "tyre_age", "fresh", "stint", "pit_in", "pit_out",
        "position", "track_status_codes", "prev_track_status_codes", "lap_start_s",
        "gap_ahead_s", "track_temp_c", "air_temp_c", "rain", "deleted", "is_clean",
        "exclude_reason",
    ),
    "stints": ("compound", "start_lap", "end_lap", "start_age", "fresh", "n_clean_laps"),
    "neutralizations": ("season", "round", "type", "start_lap", "end_lap", "source"),
    "pit_stops": ("driver", "lap", "loss_s", "under"),
    "circuits": ("pit_loss_ref_green", "pit_loss_ref_sc", "pit_loss_ref_vsc", "street_circuit"),
}

# SPEC §5.4.
EXCLUDE_REASONS = frozenset(
    {"not_green", "restart", "lap1", "pit", "wet_compound", "wet_race", "slow_outlier", "missing_age"}
)
REFERENCE_CUTOFF_UTC = "2026-11-12"  # reference counts are "as of 2026-11-11"
REFERENCE_COUNTS = {"races": 112, "race_laps": 124_920, "dry_races": 98, "clean_laps": 87_656}
TOLERANCE = 0.01

REQUIRED_FILES = (
    "README.md", "LICENSE", "pyproject.toml", "uv.lock", "Makefile", "data/manifest.json",
    ".pre-commit-config.yaml", ".github/workflows/ci.yml", ".github/dependabot.yml",
    "docs/data_card.md", "docs/worklog.md", "docs/decisions.md", ".claude/settings.json",
    "src/undercut/__init__.py", "src/undercut/cli.py",
)
REQUIRED_DIRS = (
    "src/undercut/ingest", "src/undercut/models", "src/undercut/strategy", "src/undercut/eval",
    "src/undercut/forecast", "src/undercut/export", "tests/unit", "tests/data", "tests/golden",
    "tests/property", "rules", ".claude/agents",
)


class CheckFailed(Exception):
    pass


class CheckSkipped(Exception):
    pass


@dataclass
class Result:
    cid: str
    title: str
    status: str  # PASS | FAIL | SKIP
    detail: str = ""


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise CheckFailed(msg)


def run(cmd: list[str], timeout_s: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout_s, check=False)


def tail(text: str, n: int = 8) -> str:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    return " | ".join(lines[-n:])


# ---------------------------------------------------------------- lake helpers

_cache: dict[str, Any] = {}


def pd() -> Any:
    if "pd" not in _cache:
        try:
            _cache["pd"] = importlib.import_module("pandas")
            importlib.import_module("pyarrow")
        except ImportError as e:
            raise CheckFailed(f"cannot import pandas/pyarrow: {e}") from e
    return _cache["pd"]


def table(name: str) -> Any:
    key = f"t:{name}"
    if key not in _cache:
        path = LAKE / f"{name}.parquet"
        require(path.exists(), f"missing {path.relative_to(ROOT)}")
        _cache[key] = pd().read_parquet(path)
    return _cache[key]


# ---------------------------------------------------------------- checks: scaffold (§11–12)


def c_layout() -> str:
    missing = [p for p in REQUIRED_FILES if not (ROOT / p).is_file()]
    missing += [p + "/" for p in REQUIRED_DIRS if not (ROOT / p).is_dir()]
    require(not missing, "missing: " + ", ".join(missing))
    return f"{len(REQUIRED_FILES)} files, {len(REQUIRED_DIRS)} dirs"


def c_pyproject() -> str:
    path = ROOT / "pyproject.toml"
    require(path.is_file(), "pyproject.toml missing")
    data = tomllib.loads(path.read_text())
    proj = data.get("project", {})
    require(">=3.12" in str(proj.get("requires-python", "")).replace(" ", ""), "requires-python must be >=3.12")
    deps_text = json.dumps(proj.get("dependencies", [])) + json.dumps(data.get("dependency-groups", {}))
    deps_text += json.dumps(proj.get("optional-dependencies", {}))
    missing = [d for d in ("pandera", "pytest", "hypothesis", "ruff", "mypy") if d not in deps_text]
    require(not missing, "dependencies missing: " + ", ".join(missing))
    overrides = data.get("tool", {}).get("mypy", {}).get("overrides", [])
    strict_mods: set[str] = set()
    for o in overrides:
        if o.get("strict") is True:
            mods = o.get("module", [])
            strict_mods.update([mods] if isinstance(mods, str) else mods)
    globally_strict = data.get("tool", {}).get("mypy", {}).get("strict") is True
    for pkg in ("models", "strategy"):
        ok = globally_strict or any(m.startswith(f"undercut.{pkg}") for m in strict_mods)
        require(ok, f"mypy strict not enabled for undercut.{pkg}")
    return "python>=3.12, tooling deps, mypy strict for models/strategy"


def c_precommit() -> str:
    path = ROOT / ".pre-commit-config.yaml"
    require(path.is_file(), ".pre-commit-config.yaml missing")
    text = path.read_text()
    require("ruff" in text and "ruff-format" in text, "pre-commit must run ruff lint and ruff-format")
    require("check-added-large-files" in text and "1024" in text, "pre-commit must block files > 1 MB (maxkb=1024)")
    return "ruff, ruff-format, 1 MB limit"


def c_ci_workflow() -> str:
    path = ROOT / ".github/workflows/ci.yml"
    require(path.is_file(), "ci.yml missing")
    text = path.read_text()
    for target in ("make lint", "make test", "make gate-1"):
        require(target in text, f"ci.yml does not run `{target}`")
    require(re.search(r"^permissions:", text, re.M) is not None, "ci.yml needs top-level `permissions:`")
    require("contents: write" not in text, "ci.yml must not request contents: write")
    unpinned = [
        u for u in re.findall(r"uses:\s*([^\s#]+)", text)
        if not u.startswith("./") and not SHA_RE.match(u.rsplit("@", 1)[-1])
    ]
    require(not unpinned, "actions not pinned by SHA: " + ", ".join(unpinned))
    dep = ROOT / ".github/dependabot.yml"
    require(dep.is_file(), "dependabot.yml missing")
    dtext = dep.read_text()
    require("github-actions" in dtext, "dependabot must cover github-actions")
    require(re.search(r"package-ecosystem:\s*[\"']?(pip|uv)", dtext) is not None, "dependabot must cover Python deps")
    return "lint+test+gate-1, SHA-pinned, least privilege, dependabot"


def c_make(target: str, timeout_s: int = 1800) -> Callable[[], str]:
    def check() -> str:
        proc = run(["make", target], timeout_s)
        require(proc.returncode == 0, f"exit {proc.returncode}: {tail(proc.stdout + proc.stderr)}")
        return "exit 0"

    return check


def c_tests_exist() -> str:
    tests = [p for p in (ROOT / "tests").rglob("test_*.py")] if (ROOT / "tests").is_dir() else []
    require(len(tests) > 0, "no tests/**/test_*.py files")
    data_tests = [p for p in tests if "data" in p.relative_to(ROOT / "tests").parts[:1]]
    require(len(data_tests) > 0, "no tests under tests/data/ (pandera contracts)")
    return f"{len(tests)} test files"


def c_ci_green() -> str:
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise CheckSkipped("running inside CI; lint/test results above are the CI result")
    dirty = run(["git", "status", "--porcelain", "--untracked-files=no"], 30).stdout.strip()
    require(not dirty, "uncommitted changes; commit and push so CI runs on this exact tree")
    sha = run(["git", "rev-parse", "HEAD"], 30).stdout.strip()
    proc = run(
        ["gh", "run", "list", "--workflow", "ci.yml", "--commit", sha, "--json", "status,conclusion", "--limit", "5"],
        60,
    )
    require(proc.returncode == 0, f"gh run list failed: {tail(proc.stderr, 2)}")
    runs = json.loads(proc.stdout or "[]")
    require(len(runs) > 0, f"no ci.yml run for HEAD {sha[:8]}; push the branch")
    ok = any(r.get("status") == "completed" and r.get("conclusion") == "success" for r in runs)
    require(ok, f"ci.yml for {sha[:8]} not green: {runs}")
    return f"ci.yml green for {sha[:8]}"


# ---------------------------------------------------------------- checks: rules (§5.5)


def c_rules() -> str:
    try:
        yaml = importlib.import_module("yaml")
    except ImportError as e:
        raise CheckFailed(f"cannot import yaml: {e}") from e
    problems: list[str] = []
    for season in SEASONS:
        path = ROOT / "rules" / f"{season}.yaml"
        if not path.is_file():
            problems.append(f"{season}: file missing")
            continue
        doc = yaml.safe_load(path.read_text()) or {}
        rules = doc.get("rules") if isinstance(doc, dict) else None
        if not isinstance(rules, list) or not rules:
            problems.append(f"{season}: no `rules:` list")
            continue
        for i, r in enumerate(rules):
            if not isinstance(r, dict) or not r.get("id"):
                problems.append(f"{season}: rule {i} has no id")
            elif not re.match(r"^https?://\S+$", str(r.get("source_url", ""))):
                problems.append(f"{season}: rule {r['id']} has no http(s) source_url")
        text = json.dumps(rules)
        if not re.search(r'"min_dry_compounds": 2\b', text):
            problems.append(f"{season}: no min_dry_compounds: 2 rule")
        has_min_stops = re.search(r'"min_stops": 2\b', text) is not None
        if season == 2025 and not has_min_stops:
            problems.append("2025: no min_stops: 2 rule (Monaco)")
        if season == 2026 and '"min_stops"' in text:
            problems.append("2026: min_stops rule present but removed in 2026 regs")
    require(not problems, "; ".join(problems))
    return "5 seasons, every rule sourced"


# ---------------------------------------------------------------- checks: data (§5.1–5.4)


def manifest_shas() -> dict[str, str]:
    path = ROOT / "data" / "manifest.json"
    require(path.is_file(), "data/manifest.json missing")
    seasons = json.loads(path.read_text()).get("seasons", {})
    shas: dict[str, str] = {}
    for season in SEASONS:
        entry = seasons.get(str(season))
        require(isinstance(entry, dict), f"manifest has no season {season}")
        require(f"TracingInsights/{season}" in str(entry.get("repo", "")), f"{season}: repo must be TracingInsights/{season}")
        sha = str(entry.get("sha", ""))
        require(SHA_RE.match(sha) is not None, f"{season}: sha is not a 40-hex commit")
        shas[str(season)] = sha
    return shas


def c_manifest() -> str:
    manifest_shas()
    return "5 seasons pinned to commit SHAs"


def c_make_data_factory(no_build: bool) -> Callable[[], str]:
    def check() -> str:
        if no_build:
            raise CheckSkipped("--no-build: lake not rebuilt, gate cannot PASS")
        proc = run(["make", "data"], 3 * 3600)
        require(proc.returncode == 0, f"exit {proc.returncode}: {tail(proc.stdout + proc.stderr)}")
        return "exit 0"

    return check


def c_provenance() -> str:
    path = LAKE / "_build.json"
    require(path.is_file(), "data/lake/_build.json missing")
    built = json.loads(path.read_text()).get("source_shas", {})
    pinned = manifest_shas()
    diff = {s: (built.get(s), sha) for s, sha in pinned.items() if built.get(s) != sha}
    require(not diff, f"lake built from SHAs that differ from manifest: {diff}")
    return "lake SHAs == manifest SHAs"


def c_tables() -> str:
    problems: list[str] = []
    for name, cols in TABLE_COLUMNS.items():
        try:
            df = table(name)
        except CheckFailed as e:
            problems.append(str(e))
            continue
        if len(df) == 0:
            problems.append(f"{name}: empty")
        missing = [c for c in cols if c not in df.columns]
        if missing:
            problems.append(f"{name}: missing columns {missing}")
    require(not problems, "; ".join(problems))
    return ", ".join(f"{n}={len(table(n)):,}" for n in TABLE_COLUMNS)


def c_pandera() -> str:
    try:
        mod = importlib.import_module("undercut.ingest.contracts")
    except ImportError as e:
        raise CheckFailed(f"cannot import undercut.ingest.contracts: {e}") from e
    schemas = getattr(mod, "SCHEMAS", None)
    require(isinstance(schemas, dict), "undercut.ingest.contracts.SCHEMAS is not a dict")
    missing = [n for n in TABLE_COLUMNS if n not in schemas]
    require(not missing, f"no schema for {missing}")
    failures: list[str] = []
    for name in TABLE_COLUMNS:
        try:
            schemas[name].validate(table(name), lazy=True)
        except Exception as e:  # noqa: BLE001 - any schema error is a gate failure
            failures.append(f"{name}: {str(e).splitlines()[0][:200]}")
    require(not failures, "; ".join(failures))
    # The laps contract must have teeth: a bad compound and a duplicate key must be rejected.
    laps = table("laps")
    bad = laps.head(50).copy()
    bad.loc[bad.index[0], "compound"] = "BANANA"
    dup = pd().concat([laps.head(5), laps.head(1)], ignore_index=True)
    for label, frame in (("compound=BANANA", bad), ("duplicate lap key", dup)):
        try:
            schemas["laps"].validate(frame, lazy=True)
        except Exception:  # noqa: BLE001
            continue
        raise CheckFailed(f"laps schema accepted a corrupted frame ({label})")
    return "6 schemas pass; laps schema rejects bad compound and duplicate key"


def race_sessions_before_cutoff() -> Any:
    s = table("sessions")
    p = pd()
    start = p.to_datetime(s["start_utc"], utc=True)
    return s[(s["session_type"] == "Race") & (start < p.Timestamp(REFERENCE_CUTOFF_UTC, tz="UTC"))]


def c_reference_counts() -> str:
    races = race_sessions_before_cutoff()
    keys = races[["season", "round"]].drop_duplicates()
    laps = table("laps")
    race_laps = laps[laps["session_type"] == "Race"].merge(keys, on=["season", "round"])
    observed = {
        "races": len(keys),
        "race_laps": len(race_laps),
        "dry_races": int((~races.drop_duplicates(["season", "round"])["is_wet"].astype(bool)).sum()),
        "clean_laps": int(race_laps["is_clean"].astype(bool).sum()),
    }
    card_path = ROOT / "docs" / "data_card.md"
    card = card_path.read_text() if card_path.is_file() else ""
    out: list[str] = []
    unexplained: list[str] = []
    for metric, ref in REFERENCE_COUNTS.items():
        obs = observed[metric]
        rel = abs(obs - ref) / ref
        out.append(f"{metric} {obs:,}/{ref:,}")
        if rel <= TOLERANCE:
            continue
        explained = metric in card and (f"{obs:,}" in card or str(obs) in card)
        if not explained:
            unexplained.append(f"{metric}: {obs:,} vs {ref:,} ({rel:.1%}) not explained in docs/data_card.md")
    require(not unexplained, "; ".join(unexplained))
    return ", ".join(out) + f" (races starting before {REFERENCE_CUTOFF_UTC})"


def c_bahrain_sepang() -> str:
    s = table("sessions")
    bahrain = s[s["event_name"].astype(str).str.contains("Bahrain", case=False)]
    b26 = bahrain[bahrain["season"] == 2026]
    require(len(b26) > 0, "no 2026 session with 'Bahrain' in event_name")
    names = set(b26["circuit_name"].astype(str))
    require(
        all(re.search(r"sepang|kuala lumpur", n, re.I) for n in names),
        f"2026 Bahrain circuit_name is {sorted(names)}, expected Sepang",
    )
    sakhir_keys = set(bahrain[bahrain["season"] < 2026]["circuit_key"])
    keys26 = set(b26["circuit_key"])
    require(len(keys26) == 1, f"2026 Bahrain has several circuit_keys: {keys26}")
    require(not (keys26 & sakhir_keys), f"2026 Bahrain circuit_key {keys26} equals Sakhir's {sakhir_keys}")
    return f"circuit_key {next(iter(keys26))} ({sorted(names)[0]}), not Sakhir {sorted(sakhir_keys)}"


def c_exclude_reason() -> str:
    laps = table("laps")
    require(laps["is_clean"].notna().all(), "is_clean has nulls")
    clean = laps["is_clean"].astype(bool)
    reason = laps["exclude_reason"]
    excluded_missing = int((~clean & reason.isna()).sum())
    require(excluded_missing == 0, f"{excluded_missing:,} excluded laps have no exclude_reason")
    clean_with_reason = int((clean & reason.notna()).sum())
    require(clean_with_reason == 0, f"{clean_with_reason:,} clean laps carry an exclude_reason")
    unknown = sorted(set(reason.dropna().unique()) - EXCLUDE_REASONS)
    require(not unknown, f"exclude_reason values outside SPEC §5.4: {unknown}")
    return f"{int((~clean).sum()):,} excluded laps, all with a SPEC §5.4 reason"


# ---------------------------------------------------------------- runner


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-build", action="store_true", help="skip `make data` (gate cannot PASS)")
    args = ap.parse_args()

    checks: list[tuple[str, str, Callable[[], str]]] = [
        ("1.01", "repo layout per SPEC §11", c_layout),
        ("1.02", "pyproject: py3.12, tooling, mypy strict (SPEC §12)", c_pyproject),
        ("1.03", "pre-commit: ruff + 1 MB file limit (SPEC §12)", c_precommit),
        ("1.04", "ci.yml + dependabot per SPEC §12", c_ci_workflow),
        ("1.05", "`make lint` passes", c_make("lint")),
        ("1.06", "tests exist incl. tests/data", c_tests_exist),
        ("1.07", "`make test` passes", c_make("test")),
        ("1.08", "CI green on HEAD", c_ci_green),
        ("1.09", "rules/2022–2026.yaml, every rule has source_url (SPEC §5.5)", c_rules),
        ("1.10", "data/manifest.json pins 5 seasons to SHAs (SPEC §5.1)", c_manifest),
        ("1.11", "`make data` succeeds", c_make_data_factory(args.no_build)),
        ("1.12", "lake built from pinned SHAs", c_provenance),
        ("1.13", "six lake tables with SPEC §5.3 columns", c_tables),
        ("1.14", "pandera contracts pass and have teeth (SPEC §5.3)", c_pandera),
        ("1.15", "reference counts within 1% or explained (SPEC §5.4)", c_reference_counts),
        ("1.16", "2026 'Bahrain GP' has Sepang circuit_key (SPEC §5.2)", c_bahrain_sepang),
        ("1.17", "every excluded lap has an exclude_reason (SPEC §5.4)", c_exclude_reason),
    ]

    results: list[Result] = []
    for cid, title, fn in checks:
        try:
            results.append(Result(cid, title, "PASS", fn()))
        except CheckSkipped as e:
            results.append(Result(cid, title, "SKIP", str(e)))
        except CheckFailed as e:
            results.append(Result(cid, title, "FAIL", str(e)))
        except Exception as e:  # noqa: BLE001 - a crashing check is a failing check
            results.append(Result(cid, title, "FAIL", f"{type(e).__name__}: {e}"))
        r = results[-1]
        print(f"{r.status:<4} {r.cid} {r.title}" + (f" — {r.detail}" if r.detail else ""), flush=True)

    n_fail = sum(r.status == "FAIL" for r in results)
    in_ci = os.environ.get("GITHUB_ACTIONS") == "true"
    skips_ok = all(r.cid == "1.08" and in_ci for r in results if r.status == "SKIP")
    passed = n_fail == 0 and skips_ok
    n_pass = sum(r.status == "PASS" for r in results)
    print(f"GATE 1: {'PASS' if passed else 'FAIL'} ({n_pass}/{len(results)} checks passed)")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
