"""Phase 5 acceptance gate: release (KICKOFF Phase 5; SPEC §8.4-8.5, §12, §13, §14).

Usage:
    make gate-5                           # full gate: clean clone, `make all`, gates 1-4, tag
    make gate-5 GATE_ARGS=--no-clone      # skip the clean-clone checks (5.09-5.11); never PASS
    make gate-5 GATE_ARGS=--offline       # skip the origin tag check (5.14); never PASS

Prints one PASS/FAIL/SKIP line per check and a final "GATE 5: PASS" or "GATE 5: FAIL".
Exits 0 only on PASS (no FAIL and no SKIP). The clean-clone checks need network (`make data`),
node and pnpm, and Playwright's Chromium (see gate 4); they take several minutes.

Contracts fixed by this gate
----------------------------
Error gallery (SPEC §8.5), written by `make eval`:
  reports/error_gallery.csv  columns season, round, circuit_key, event_name,
      remaining_time_medae_s (M1, cutoff 0.5), cause (one of CAUSES), evidence (non-empty,
      facts from the lake that justify the cause, e.g. "red flag laps 22-25").
  It lists the 6 dry races (2024-2026) with the largest M1 remaining-time error at 50%,
  worst first, exactly the top 6 of reports/lap_forecast_by_race.csv. At most 2 of them may
  have cause "unexplained". reports/error_gallery.md lists the same races with their causes.
  The site's track-record page shows them (checked in the clean clone's static export).
README.md: the sections "Architecture" (a fenced block or mermaid diagram that names
  ingest, models, strategy, forecast and the site), "Limitations", "Attribution" (names
  TracingInsights, FastF1 and the Apache-2.0 and MIT licences) and "Disclaimer" (the sentence
  "Unofficial. Not affiliated with Formula 1, the FIA or any team."); it must also say how to
  run `make all`. Every number outside code spans, links, section references, dates, years and
  integers <= 10 must appear in a committed CSV/JSON/MD under reports/, scores/, site-data/ or
  forecasts/ (matching rounds to the written precision; a percentage may match its fraction).
docs/model_card.md: headings for Data, Rules, Splits, Metrics, Calibration, Limitations,
  Attribution, Disclaimer (any heading level, case-insensitive) and the same number rule.
Reproducibility (SPEC §12): in a fresh `git clone` of HEAD (the working tree must be clean),
  `make all` exits 0 and afterwards every file under reports/, site-data/ and tests/golden/
  is byte-identical to the committed one, with no extra or missing files. `make all` runs
  data, test, lint, eval and site (export site-data, then build web/).
Gates 1-4 pass in that clone (gate 3 with --offline).
Legal (SPEC §14): LICENSE is MIT; no tracked images/, radio/, joblib/ folders or *_tel.json;
  no betting language (bet, betting, wager, odds, gambling) in README, docs/ or web/ sources.
Release: tag v1.0.0 exists locally and on origin, and its commit is an ancestor of origin/main.

The gate is owned by the project owner. Do not edit it to make a check pass (CLAUDE.md #7).
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())
DISCLAIMER = "Unofficial. Not affiliated with Formula 1, the FIA or any team."
CAUSES = ("rain", "red flag", "damage", "unusual strategy", "energy deployment", "traffic",
          "safety car", "unexplained")
GALLERY_N = 6
MAX_UNEXPLAINED = 2
EVAL_SEASONS = (2024, 2025, 2026)
TAG = "v1.0.0"
TRACE_DIRS = ("reports", "scores", "site-data", "forecasts")
REPRO_DIRS = ("reports", "site-data", "tests/golden")
CARD_HEADINGS = ("data", "rules", "splits", "metrics", "calibration", "limitations",
                 "attribution", "disclaimer")
README_HEADINGS = ("architecture", "limitations", "attribution", "disclaimer")
BETTING = re.compile(r"\b(bet|bets|betting|wager|wagers|wagering|odds|gambl\w*)\b", re.I)
SKIP_DIRS = {"node_modules", ".next", ".turbo", ".vercel", "coverage", "out", ".git", ".venv",
             "playwright-report", "test-results", "__pycache__"}


class CheckFailed(Exception):
    pass


class CheckSkipped(Exception):
    pass


@dataclass
class Result:
    cid: str
    title: str
    status: str
    detail: str = ""


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise CheckFailed(msg)


def run(cmd: list[str], timeout_s: int = 600, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout_s, check=False)


def tail(text: str, n: int = 6) -> str:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    return " | ".join(lines[-n:])


_cache: dict[str, Any] = {}
NO_CLONE = False
OFFLINE = False


def pd() -> Any:
    if "pd" not in _cache:
        import importlib
        _cache["pd"] = importlib.import_module("pandas")
    return _cache["pd"]


def walk(base: Path) -> list[Path]:
    out = []
    if base.exists():
        for p in base.rglob("*"):
            if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(base).parts):
                out.append(p)
    return sorted(out)


# ------------------------------------------------------------------ number tracing


NUM = re.compile(r"(?<![\w.§#/\-])-?\d[\d,]*(?:\.\d+)?%?(?![\w])")


def source_values() -> Any:
    if "values" not in _cache:
        vals: list[float] = []
        for d in TRACE_DIRS:
            for p in walk(ROOT / d):
                if p.suffix.lower() in {".csv", ".json", ".md"}:
                    for m in re.finditer(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", p.read_text(errors="ignore")):
                        vals.append(float(m.group(0)))
        _cache["values"] = np.asarray(vals, dtype=float)
    return _cache["values"]


def prose(text: str) -> str:
    """Markdown with code, links, dates and section references removed."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"~~~.*?~~~", " ", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", " ", text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"§\s*\d+(?:\.\d+)*(?:\s*#\d+)?", " ", text)
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", text)
    text = re.sub(r"\bv\d+\.\d+(?:\.\d+)?\b", " ", text)
    text = re.sub(r"^\s*\d+\.\s", " ", text, flags=re.M)
    text = re.sub(r"\b(?:M|P|R|A)\d+\w*\b", " ", text)  # model ids, percentiles, rounds
    return text


def traced(token: str) -> bool:
    values = source_values()
    pct = token.endswith("%")
    s = token.rstrip("%").replace(",", "")
    x = float(s)
    decimals = len(s.split(".")[1]) if "." in s else 0
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    for c, t in ((x, tol), (x / 100, tol / 100)) if pct else ((x, tol),):
        if np.any(np.abs(values - c) <= t):
            return True
    return False


def untraced_numbers(path: Path) -> tuple[int, list[str]]:
    n, missing = 0, []
    for m in NUM.finditer(prose(path.read_text(errors="ignore")).replace(DISCLAIMER, " ")):
        tok = m.group(0)
        core = tok.rstrip("%").replace(",", "")
        if "." not in core and not tok.endswith("%"):
            iv = int(core)
            if abs(iv) <= 10 or 1990 <= iv <= 2100:
                continue
        n += 1
        if not traced(tok):
            missing.append(tok)
    return n, missing


def headings(path: Path) -> list[str]:
    return [m.group(1).strip().lower() for m in re.finditer(r"^#{1,6}\s+(.+?)\s*$", path.read_text(), re.M)]


# ------------------------------------------------------------------ gallery


def c_gallery_csv() -> str:
    path = ROOT / "reports" / "error_gallery.csv"
    require(path.is_file(), "reports/error_gallery.csv missing (make eval must write it)")
    g = pd().read_csv(path)
    need = ["season", "round", "circuit_key", "event_name", "remaining_time_medae_s", "cause", "evidence"]
    require(all(c in g.columns for c in need), f"error_gallery.csv needs columns {need}")
    require(len(g) == GALLERY_N, f"error_gallery.csv has {len(g)} rows, need exactly {GALLERY_N}")
    lap = pd().read_csv(ROOT / "reports" / "lap_forecast_by_race.csv")
    m1 = lap[(lap["model"] == "M1") & np.isclose(lap["cutoff"], 0.5) & lap["season"].isin(EVAL_SEASONS)
             & lap["remaining_time_medae_s"].notna()]
    top = m1.sort_values("remaining_time_medae_s", ascending=False).head(GALLERY_N)
    want = [(int(r.season), int(r.round)) for r in top.itertuples()]
    have = [(int(r.season), int(r.round)) for r in g.itertuples()]
    require(have == want, f"gallery races {have} are not the {GALLERY_N} worst M1 races at 50% {want}")
    for r in g.itertuples():
        ref = float(top[(top["season"] == r.season) & (top["round"] == r.round)]["remaining_time_medae_s"].iloc[0])
        require(abs(float(r.remaining_time_medae_s) - ref) <= 1e-6, f"{r.season}-{r.round}: error differs from lap_forecast_by_race.csv")
    require(set(g["cause"]) <= set(CAUSES), f"causes outside {CAUSES}: {sorted(set(g['cause']) - set(CAUSES))}")
    require(int((g["cause"] == "unexplained").sum()) <= MAX_UNEXPLAINED, f"more than {MAX_UNEXPLAINED} unexplained races")
    require(all(isinstance(e, str) and len(e.strip()) >= 10 for e in g["evidence"]), "every race needs evidence text")
    require(g["event_name"].map(lambda s: isinstance(s, str) and len(s) > 2).all(), "every race needs an event_name")
    causes = ", ".join(f"{r.season}-{r.round} {r.cause}" for r in g.itertuples())
    return causes


def c_gallery_md() -> str:
    md = ROOT / "reports" / "error_gallery.md"
    require(md.is_file(), "reports/error_gallery.md missing")
    text = md.read_text()
    g = pd().read_csv(ROOT / "reports" / "error_gallery.csv")
    missing = [str(r.event_name) for r in g.itertuples() if str(r.event_name) not in text or str(r.cause) not in text]
    require(not missing, f"error_gallery.md lacks the race or cause for: {missing}")
    return f"{len(g)} races with causes"


# ------------------------------------------------------------------ docs


def c_readme() -> str:
    p = ROOT / "README.md"
    require(p.is_file(), "README.md missing")
    text = p.read_text()
    hs = headings(p)
    missing = [h for h in README_HEADINGS if not any(h in x for x in hs)]
    require(not missing, f"README lacks sections: {missing}")
    arch = re.search(r"#{1,6}\s+Architecture.*?(?=^#{1,6}\s|\Z)", text, re.S | re.M | re.I)
    require(arch is not None, "README Architecture section not found")
    block = arch.group(0)  # type: ignore[union-attr]
    has_diagram = re.search(r"```(?:mermaid)?\n.*?```", block, re.S) is not None
    low = block.lower()
    require(has_diagram, "README Architecture needs a fenced diagram")
    for word in ("ingest", "model", "strateg", "forecast", "site"):
        require(word in low, f"README architecture diagram does not mention {word!r}")
    for word in ("tracinginsights", "fastf1", "apache-2.0", "mit"):
        require(word in text.lower(), f"README attribution lacks {word}")
    require(DISCLAIMER in text, f"README lacks the sentence: {DISCLAIMER}")
    require("make all" in text, "README must say how to run `make all`")
    return f"sections {', '.join(README_HEADINGS)}; diagram and disclaimer present"


def c_readme_numbers() -> str:
    n, missing = untraced_numbers(ROOT / "README.md")
    require(not missing, f"{len(missing)} README numbers not in reports/, scores/, site-data/ or forecasts/: {missing[:8]}")
    return f"{n} numbers traced"


def c_model_card() -> str:
    p = ROOT / "docs" / "model_card.md"
    require(p.is_file(), "docs/model_card.md missing")
    hs = headings(p)
    missing = [h for h in CARD_HEADINGS if not any(h in x for x in hs)]
    require(not missing, f"model card lacks headings: {missing}")
    require(DISCLAIMER in p.read_text(), f"model card lacks the sentence: {DISCLAIMER}")
    n, bad = untraced_numbers(p)
    require(not bad, f"{len(bad)} model-card numbers not in committed outputs: {bad[:8]}")
    return f"{len(CARD_HEADINGS)} headings; {n} numbers traced"


def c_legal() -> str:
    lic = ROOT / "LICENSE"
    require(lic.is_file() and "MIT License" in lic.read_text()[:200], "LICENSE must be the MIT license")
    tracked = run(["git", "ls-files"]).stdout.splitlines()
    bad = [f for f in tracked if re.search(r"(^|/)(images|radio|joblib)/", f) or f.endswith("_tel.json")]
    require(not bad, f"tracked files from forbidden data folders: {bad[:3]}")
    hits = []
    for f in tracked:
        if f == "README.md" or f.startswith("docs/") or (f.startswith("web/") and Path(f).suffix in {".ts", ".tsx", ".css", ".md", ".mdx"}):
            if f in {"docs/decisions.md", "docs/worklog.md"}:
                continue
            p = ROOT / f
            if p.is_file() and BETTING.search(p.read_text(errors="ignore")):
                hits.append(f)
    require(not hits, f"betting language in: {hits[:5]}")
    return "MIT license; no forbidden folders; no betting framing"


# ------------------------------------------------------------------ clean clone


def tree_clean() -> None:
    st = run(["git", "status", "--porcelain"]).stdout.strip()
    require(not st, "the working tree has uncommitted changes; commit them so the clean clone matches")


def c_clean_tree() -> str:
    if NO_CLONE:
        raise CheckSkipped("--no-clone")
    tree_clean()
    return "clean"


def clone() -> Path:
    if "clone" in _cache:
        return _cache["clone"]
    if NO_CLONE:
        raise CheckSkipped("--no-clone")
    tree_clean()
    tmp = Path(tempfile.mkdtemp(prefix="gate5-"))
    _cache["tmp"] = tmp
    dest = tmp / "undercut"
    p = run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(dest)], 600)
    require(p.returncode == 0, f"git clone: {tail(p.stderr)}")
    head = run(["git", "rev-parse", "HEAD"]).stdout.strip()
    got = run(["git", "rev-parse", "HEAD"], cwd=dest).stdout.strip()
    require(head == got, "clone is not at HEAD")
    _cache["clone"] = dest
    return dest


def c_make_all() -> str:
    dest = clone()
    p = run(["make", "install"], 1800, dest)
    require(p.returncode == 0, f"make install in the clone: {tail(p.stderr or p.stdout)}")
    p = run(["make", "all"], 7200, dest)
    require(p.returncode == 0, f"`make all` in a clean clone exit {p.returncode}: {tail(p.stdout + p.stderr, 10)}")
    return "exit 0"


def c_reproducible() -> str:
    dest = clone()
    require((dest / "reports" / "summary.md").is_file(), "`make all` did not run (5.09 failed)")
    diffs, n = [], 0
    for d in REPRO_DIRS:
        a = {p.relative_to(ROOT): p for p in walk(ROOT / d)}
        b = {p.relative_to(dest): p for p in walk(dest / d)}
        for rel in sorted(set(a) | set(b)):
            n += 1
            if rel not in a or rel not in b:
                diffs.append(f"{rel} ({'missing in clone' if rel not in b else 'new in clone'})")
            elif a[rel].read_bytes() != b[rel].read_bytes():
                diffs.append(str(rel))
    require(not diffs, f"{len(diffs)} files differ from the committed ones after `make all`: {diffs[:6]}")
    return f"{n} files under {', '.join(REPRO_DIRS)} byte-identical"


def c_gates_in_clone() -> str:
    dest = clone()
    out = []
    for target, args in (("gate-1", ""), ("gate-2", ""), ("gate-3", "--offline"), ("gate-4", "")):
        cmd = ["make", target] + ([f"GATE_ARGS={args}"] if args else [])
        p = run(cmd, 3600, dest)
        last = [ln for ln in p.stdout.splitlines() if ln.startswith("GATE ")]
        require(p.returncode == 0 and bool(last), f"{target} in the clean clone: {last[-1] if last else tail(p.stdout + p.stderr)}")
        out.append(last[-1].split("(")[0].strip())
    return "; ".join(out)


def c_gallery_on_site() -> str:
    dest = clone()
    g = pd().read_csv(ROOT / "reports" / "error_gallery.csv")
    page = None
    for cand in (dest / "web" / "out" / "track-record" / "index.html", dest / "web" / "out" / "track-record.html"):
        if cand.is_file():
            page = cand
    require(page is not None, "clone has no web/out/track-record page (make site did not build)")
    html = page.read_text(errors="ignore")  # type: ignore[union-attr]
    missing = [str(r.event_name) for r in g.itertuples() if str(r.event_name) not in html]
    require(not missing, f"track-record page lacks gallery races: {missing}")
    return f"all {len(g)} gallery races on the track-record page"


# ------------------------------------------------------------------ tag


def c_tag() -> str:
    if OFFLINE:
        raise CheckSkipped("--offline")
    local = run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{TAG}^{{commit}}"])
    require(local.returncode == 0, f"tag {TAG} does not exist locally")
    remote = run(["git", "ls-remote", "--tags", "origin", f"refs/tags/{TAG}*"])
    require(remote.returncode == 0 and TAG in remote.stdout, f"tag {TAG} is not on origin")
    run(["git", "fetch", "-q", "origin", "main"])
    anc = run(["git", "merge-base", "--is-ancestor", local.stdout.strip(), "origin/main"])
    require(anc.returncode == 0, f"{TAG} is not an ancestor of origin/main")
    return f"{TAG} at {local.stdout.strip()[:7]}, on origin, on main"


# ------------------------------------------------------------------ main


def main() -> int:
    global NO_CLONE, OFFLINE
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-clone", action="store_true")
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    NO_CLONE, OFFLINE = a.no_clone, a.offline

    checks: list[tuple[str, str, Callable[[], str]]] = [
        ("5.01", "error gallery: the 6 worst races with causes (§8.5)", c_gallery_csv),
        ("5.02", "reports/error_gallery.md lists them", c_gallery_md),
        ("5.03", "README: architecture, limitations, attribution, disclaimer", c_readme),
        ("5.04", "every README number is in a committed output", c_readme_numbers),
        ("5.05", "docs/model_card.md: headings and traceable numbers", c_model_card),
        ("5.06", "legal: MIT, no forbidden folders, no betting framing (§14)", c_legal),
        ("5.07", "working tree clean", c_clean_tree),
        ("5.08", "fresh clone of HEAD", lambda: f"cloned to {clone().name}"),
        ("5.09", "`make all` succeeds in the clean clone", c_make_all),
        ("5.10", "reports/, site-data/ and golden cases reproduce byte for byte", c_reproducible),
        ("5.11", "gates 1-4 pass in the clone", c_gates_in_clone),
        ("5.12", "the gallery races appear on the built track-record page", c_gallery_on_site),
        ("5.13", "tag v1.0.0 is on origin and on main", c_tag),
    ]
    results: list[Result] = []
    try:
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
    finally:
        if "tmp" in _cache:
            shutil.rmtree(_cache["tmp"], ignore_errors=True)
    n_fail = sum(r.status == "FAIL" for r in results)
    n_skip = sum(r.status == "SKIP" for r in results)
    n_pass = sum(r.status == "PASS" for r in results)
    passed = n_fail == 0 and n_skip == 0
    print(f"GATE 5: {'PASS' if passed else 'FAIL'} ({n_pass}/{len(results)} checks passed" + (f", {n_skip} skipped)" if n_skip else ")"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
