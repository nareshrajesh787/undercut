"""Phase 2 acceptance gate: models, strategy and evaluation (KICKOFF Phase 2; SPEC §6-§8).

Usage:
    make gate-2                      # full gate, runs `make eval`
    make gate-2 GATE_ARGS=--no-eval  # reuse existing reports/; can never print PASS

Prints one PASS/FAIL/SKIP line per check and a final "GATE 2: PASS" or "GATE 2: FAIL".
Exits 0 only on PASS. Python<->TS parity (SPEC §7.4 #7) is Phase 4 and not checked here.

Interfaces come from `src/undercut/types.py` (DP semantics, evaluation contract). Entry
points this gate calls:
  * `undercut.strategy.dp.solve(DPProblem) -> DPSolution`
  * `undercut.strategy.sim.simulate(DPProblem, DPSolution, n_scenarios, seed) -> SimResult`
  * `undercut.eval.backtest.forecast_race(lake, RaceKey, cutoff, model) -> DataFrame`

Files `make eval` must write (fixed by this gate):
  reports/lap_forecast_by_race.csv  season, round, circuit_key, cutoff, model, n_laps,
      lap_rmse_s, remaining_time_medae_s, crps_s, covered_50, covered_80, coverage_80_raw
      (one row per dry 2024-2026 race x cutoff in CUTOFFS x model in M0, M0b, M1;
      covered_* are counts of target laps inside the final 50%/80% intervals, empty for M0)
  reports/hazard_2026.csv  season, round, circuit_key, type (SC|VSC), model (M3|constant),
      n_laps, log_loss, brier   (one row per 2026 race x type x model)
  reports/era_shift.csv  setting (a|b|c), cutoff, lap_rmse_s, remaining_time_medae_s, n_races
  reports/summary.md, reports/era_shift.md, reports/era_shift.png

Aggregation choices (owner-reviewed): "beats" and the error targets use the median over
races of the per-race metric; "beats" compares lap_rmse_s; coverage is pooled over all
M1 target laps; hazard log-loss is pooled (n-weighted) over SC and VSC.

The gate is owned by the project owner. Do not edit it to make a check pass (CLAUDE.md #7).
"""

from __future__ import annotations

import argparse
import importlib
import itertools
import math
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
LAKE = ROOT / "data" / "lake"
EVAL_SEASONS = (2024, 2025, 2026)
CUTOFFS = (0.25, 0.5, 0.75)
LAP_MODELS = ("M0", "M0b", "M1")
LAP_CSV_COLUMNS = (
    "season", "round", "circuit_key", "cutoff", "model", "n_laps", "lap_rmse_s",
    "remaining_time_medae_s", "crps_s", "covered_50", "covered_80", "coverage_80_raw",
)
HAZARD_CSV_COLUMNS = ("season", "round", "circuit_key", "type", "model", "n_laps", "log_loss", "brier")
ERA_CSV_COLUMNS = ("setting", "cutoff", "lap_rmse_s", "remaining_time_medae_s", "n_races")
# SPEC §8.3
REMAINING_TARGET_S = 10.0
COVERAGE_BAND = (0.75, 0.85)
FEASIBILITY_M0_50 = {"lap_rmse_s": 1.58, "remaining_time_medae_s": 29.6}
FEASIBILITY_TOL = 0.05
# SPEC §7.1 / §7.4
DP_BUDGET_S = 0.050
SIM_SCENARIOS = 10_000
SIM_TOL_S = 0.5
EPS = 1e-6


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


def run(cmd: list[str], timeout_s: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout_s, check=False)


def tail(text: str, n: int = 8) -> str:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    return " | ".join(lines[-n:])


_cache: dict[str, Any] = {}


def pd() -> Any:
    if "pd" not in _cache:
        try:
            _cache["pd"] = importlib.import_module("pandas")
        except ImportError as e:
            raise CheckFailed(f"cannot import pandas: {e}") from e
    return _cache["pd"]


def mod(name: str) -> Any:
    try:
        return importlib.import_module(name)
    except Exception as e:  # noqa: BLE001
        raise CheckFailed(f"cannot import {name}: {type(e).__name__}: {e}") from e


def lake() -> dict[str, Any]:
    if "lake" not in _cache:
        tables = {}
        for name in ("sessions", "laps", "stints", "neutralizations", "pit_stops", "circuits"):
            path = LAKE / f"{name}.parquet"
            require(path.exists(), f"missing {path.relative_to(ROOT)}; run `make data`")
            tables[name] = pd().read_parquet(path)
        _cache["lake"] = tables
    return _cache["lake"]


def csv(name: str, columns: tuple[str, ...]) -> Any:
    key = f"csv:{name}"
    if key not in _cache:
        path = REPORTS / name
        require(path.is_file(), f"reports/{name} missing")
        df = pd().read_csv(path)
        missing = [c for c in columns if c not in df.columns]
        require(not missing, f"reports/{name} lacks columns {missing}")
        _cache[key] = df
    return _cache[key]


def eval_races() -> Any:
    s = lake()["sessions"]
    races = s[(s["session_type"] == "Race") & (~s["is_wet"]) & (s["season"].isin(EVAL_SEASONS))]
    return races[["season", "round", "circuit_key", "total_laps"]].reset_index(drop=True)


def race_laps(season: int, rnd: int) -> Any:
    laps = lake()["laps"]
    return laps[(laps["season"] == season) & (laps["round"] == rnd) & (laps["session_type"] == "Race")]


# ------------------------------------------------------------------ interfaces and tests


def c_types() -> str:
    t = mod("undercut.types")
    names = (
        "RaceKey", "Priors", "HazardSpec", "DPProblem", "DPSolution", "SimResult", "Stop",
        "TrackState", "cutoff_lap", "training_laps", "FORECAST_COLUMNS", "CUTOFFS", "STAY",
    )
    missing = [n for n in names if not hasattr(t, n)]
    require(not missing, f"undercut.types lacks {missing}")
    require(tuple(t.CUTOFFS) == CUTOFFS, f"types.CUTOFFS is {t.CUTOFFS}")
    return f"{len(names)} names"


def c_make(target: str, timeout_s: int = 3600) -> Callable[[], str]:
    def check() -> str:
        proc = run(["make", target], timeout_s)
        require(proc.returncode == 0, f"exit {proc.returncode}: {tail(proc.stdout + proc.stderr)}")
        return "exit 0"

    return check


def junit(expr: str) -> list[tuple[str, str, str]]:
    """Run pytest -k expr; return (file, name, outcome) per test case."""
    key = f"junit:{expr}"
    if key in _cache:
        return _cache[key]
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "r.xml"
        run(["uv", "run", "pytest", "-q", "-p", "no:cacheprovider", "-k", expr, f"--junitxml={xml}"], 3600)
        require(xml.exists(), f"pytest -k '{expr}' produced no report")
        cases = []
        for tc in ET.parse(xml).getroot().iter("testcase"):
            outcome = "passed"
            for child in tc:
                if child.tag in ("failure", "error"):
                    outcome = "failed"
                elif child.tag == "skipped":
                    outcome = "skipped"
            cases.append((tc.get("file") or tc.get("classname", ""), tc.get("name", ""), outcome))
    _cache[key] = cases
    return cases


def c_spec74_tests() -> str:
    cases = junit("spec74")
    failed = [n for _, n, o in cases if o == "failed"]
    require(not failed, f"failing: {failed[:5]}")
    problems = []
    for n in (1, 2, 3, 4, 5, 6, 8):
        passing = [c for c in cases if c[1].startswith(f"test_spec74_{n}_") and c[2] == "passed"]
        if not passing:
            problems.append(f"#{n}: no passing test_spec74_{n}_*")
    prop_files = [p for p in (ROOT / "tests").rglob("test_*.py") if "test_spec74_8_" in p.read_text()]
    if not any("hypothesis" in p.read_text() for p in prop_files):
        problems.append("#8: spec74_8 tests do not use hypothesis")
    require(not problems, "; ".join(problems))
    return f"{sum(o == 'passed' for *_, o in cases)} passing, covering §7.4 #1-6 and #8"


def c_leakage_tests() -> str:
    cases = junit("leakage")
    failed = [n for _, n, o in cases if o == "failed"]
    require(not failed, f"failing: {failed[:5]}")
    passing = [n for _, n, o in cases if o == "passed" and "leakage" in n]
    require(len(passing) >= 3, f"need >= 3 passing test_*leakage* tests, found {len(passing)}")
    return f"{len(passing)} passing"


# ------------------------------------------------------------------ reports and §8.3


def c_reports_exist(started_at: float, no_eval: bool) -> Callable[[], str]:
    def check() -> str:
        names = (
            "lap_forecast_by_race.csv", "hazard_2026.csv", "era_shift.csv",
            "summary.md", "era_shift.md", "era_shift.png",
        )
        missing = [n for n in names if not (REPORTS / n).is_file()]
        require(not missing, f"missing reports/: {missing}")
        if not no_eval:
            stale = [n for n in names if (REPORTS / n).stat().st_mtime < started_at]
            require(not stale, f"not regenerated by this `make eval`: {stale}")
        return "written by make eval" if not no_eval else "present (freshness not checked)"

    return check


def c_lap_csv_coverage() -> str:
    df = csv("lap_forecast_by_race.csv", LAP_CSV_COLUMNS)
    have = set(zip(df["season"], df["round"], df["cutoff"].round(4), df["model"], strict=True))
    want = {
        (int(r.season), int(r.round), c, m)
        for r in eval_races().itertuples()
        for c in CUTOFFS
        for m in LAP_MODELS
    }
    missing = sorted(want - have)
    require(not missing, f"{len(missing)} race x cutoff x model rows missing, e.g. {missing[:3]}")
    require(not df.duplicated(["season", "round", "cutoff", "model"]).any(), "duplicate rows")
    m = df[df["model"].isin(["M0b", "M1"])]
    require(m[["covered_50", "covered_80"]].notna().all().all(), "M0b/M1 rows need covered_50/80")
    require((m["covered_80"] <= m["n_laps"]).all() and (m["covered_50"] <= m["covered_80"]).all(),
            "covered counts inconsistent with n_laps")
    return f"{len(eval_races())} dry races x {len(CUTOFFS)} cutoffs x {len(LAP_MODELS)} models"


def m0_reference(season: int, rnd: int, total_laps: int, cutoff: float) -> tuple[int, float, float]:
    """Independent M0 (driver's mean clean lap up to the cutoff) per the types.py contract."""
    t = mod("undercut.types")
    laps = race_laps(season, rnd)
    last = t.cutoff_lap(total_laps, cutoff)
    train = t.training_laps(laps, last)
    fit = train[train["is_clean"]].groupby("driver")["lap_time_s"].mean()
    target = laps[(laps["lap"] > last) & laps["is_clean"] & laps["driver"].isin(fit.index)]
    pred = target["driver"].astype(object).map(fit.to_dict()).astype(float)
    err = (pred - target["lap_time_s"]).to_numpy(dtype=float)
    if len(err) == 0:
        return 0, math.nan, math.nan
    rmse = float(np.sqrt(np.mean(err**2)))
    per_driver = (
        target.assign(err=pred - target["lap_time_s"]).groupby("driver")["err"].sum().abs()
    )
    return len(err), rmse, float(per_driver.median())


def m0_table() -> Any:
    if "m0" not in _cache:
        rows = []
        for r in eval_races().itertuples():
            for c in CUTOFFS:
                n, rmse, medae = m0_reference(int(r.season), int(r.round), int(r.total_laps), c)
                rows.append({"season": int(r.season), "round": int(r.round), "cutoff": c,
                             "n": n, "rmse": rmse, "medae": medae})
        _cache["m0"] = pd().DataFrame(rows)
    return _cache["m0"]


def c_m0_matches_reference() -> str:
    df = csv("lap_forecast_by_race.csv", LAP_CSV_COLUMNS)
    m0 = df[df["model"] == "M0"].assign(cutoff=lambda d: d["cutoff"].round(4))
    merged = m0_table().merge(m0, on=["season", "round", "cutoff"], how="left")
    bad = merged[
        (merged["n"] != merged["n_laps"])
        | ~np.isclose(merged["rmse"], merged["lap_rmse_s"], atol=EPS, equal_nan=True)
        | ~np.isclose(merged["medae"], merged["remaining_time_medae_s"], atol=EPS, equal_nan=True)
    ]
    require(bad.empty, f"{len(bad)} M0 rows differ from the gate's reference, e.g. "
            f"{bad[['season', 'round', 'cutoff', 'n', 'n_laps', 'rmse', 'lap_rmse_s']].head(3).to_dict('records')}")
    return f"{len(merged)} M0 rows match (pins targets, cutoff_lap and metric definitions)"


def model_median(model: str, cutoff: float, metric: str) -> float:
    df = csv("lap_forecast_by_race.csv", LAP_CSV_COLUMNS)
    sel = df[(df["model"] == model) & (df["cutoff"].round(4) == cutoff)]
    return float(sel[metric].median())


def c_m1_beats_m0b() -> str:
    out, bad = [], []
    for c in (0.5, 0.75):
        m1, m0b = model_median("M1", c, "lap_rmse_s"), model_median("M0b", c, "lap_rmse_s")
        out.append(f"{int(c * 100)}%: M1 {m1:.3f} vs M0b {m0b:.3f}")
        if not m1 < m0b:
            bad.append(c)
    require(not bad, "M1 does not beat M0b at " + ", ".join(map(str, bad)) + " — " + "; ".join(out))
    return "; ".join(out) + " s (median lap RMSE, 2024-2026)"


def c_m1_remaining() -> str:
    v = model_median("M1", 0.5, "remaining_time_medae_s")
    require(v <= REMAINING_TARGET_S, f"M1 remaining-time median error at 50% is {v:.2f} s > 10 s")
    return f"{v:.2f} s <= 10 s"


def c_coverage() -> str:
    df = csv("lap_forecast_by_race.csv", LAP_CSV_COLUMNS)
    m1 = df[df["model"] == "M1"]
    cov = float(m1["covered_80"].sum() / m1["n_laps"].sum())
    raw = float((m1["coverage_80_raw"] * m1["n_laps"]).sum() / m1["n_laps"].sum())
    lo, hi = COVERAGE_BAND
    require(lo <= cov <= hi, f"M1 80% coverage {cov:.3f} outside [{lo}, {hi}] (raw {raw:.3f})")
    return f"{cov:.3f} (raw {raw:.3f})"


def c_hazard() -> str:
    df = csv("hazard_2026.csv", HAZARD_CSV_COLUMNS)
    s = lake()["sessions"]
    races26 = s[(s["session_type"] == "Race") & (s["season"] == 2026)]
    want = {(int(r), t, m) for r in races26["round"] for t in ("SC", "VSC") for m in ("M3", "constant")}
    have = set(zip(df["round"].astype(int), df["type"], df["model"], strict=True))
    missing = sorted(want - have)
    require(not missing, f"{len(missing)} 2026 race x type x model rows missing, e.g. {missing[:3]}")
    d26 = df[df["season"] == 2026]

    def pooled(model: str) -> float:
        x = d26[d26["model"] == model]
        return float((x["log_loss"] * x["n_laps"]).sum() / x["n_laps"].sum())

    m3, const = pooled("M3"), pooled("constant")
    require(m3 < const, f"M3 log-loss {m3:.4f} does not beat constant {const:.4f}")
    return f"M3 {m3:.4f} < constant {const:.4f} (2026, pooled SC+VSC)"


def c_feasibility() -> str:
    out, bad = [], []
    for metric, ref in FEASIBILITY_M0_50.items():
        v = model_median("M0", 0.5, metric)
        rel = abs(v - ref) / ref
        out.append(f"{metric} {v:.3f} vs {ref} ({rel:.1%})")
        if rel > FEASIBILITY_TOL:
            bad.append(metric)
    require(not bad, "M0 at 50% outside 5% of feasibility: " + "; ".join(out))
    return "; ".join(out)


def c_era_shift() -> str:
    df = csv("era_shift.csv", ERA_CSV_COLUMNS)
    have = set(zip(df["setting"].astype(str), df["cutoff"].round(4), strict=True))
    want = {(s, c) for s in ("a", "b", "c") for c in CUTOFFS}
    require(want <= have, f"era_shift.csv missing {sorted(want - have)}")
    require((df["n_races"] > 0).all(), "era_shift.csv has rows with n_races == 0")
    text = (REPORTS / "era_shift.md").read_text()
    require("era_shift.csv" in text and "era_shift.png" in text, "era_shift.md must cite era_shift.csv and era_shift.png")
    return "settings a/b/c x 3 cutoffs"


NUMBER_RE = re.compile(r"(?<![\w.§/-])(\d+(?:\.\d+)?)(%?)(?![\w])")


def summary_numbers(text: str) -> list[tuple[str, float, int, bool]]:
    text = re.sub(r"`[^`]*`", " ", text)  # code spans
    text = re.sub(r"\]\([^)]*\)", "]", text)  # link targets
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"§\s*\d+(?:\.\d+)*", " ", text)  # SPEC section refs
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", text)  # dates
    text = re.sub(r"^\s*\d+\.\s", " ", text, flags=re.M)  # numbered-list markers
    out = []
    for m in NUMBER_RE.finditer(text):
        token, pct = m.group(1), m.group(2) == "%"
        value = float(token)
        decimals = len(token.split(".")[1]) if "." in token else 0
        if decimals == 0 and not pct and (value <= 10 or 2020 <= value <= 2030):
            continue  # small counts in prose and years
        out.append((token + m.group(2), value, decimals, pct))
    return out


def csv_values() -> np.ndarray:
    vals: list[float] = []
    for path in sorted(REPORTS.glob("*.csv")):
        df = pd().read_csv(path)
        for col in df.columns:
            num = pd().to_numeric(df[col], errors="coerce").dropna()
            vals.extend(num.astype(float).tolist())
    return np.array(vals, dtype=float)


def c_summary_traceable() -> str:
    path = REPORTS / "summary.md"
    require(path.is_file(), "reports/summary.md missing")
    nums = summary_numbers(path.read_text())
    require(len(nums) >= 5, f"summary.md has only {len(nums)} checkable numbers")
    vals = csv_values()
    untraced = []
    for token, v, d, pct in nums:
        half = 0.5 * 10.0 ** (-d) + 1e-9
        ok = bool(np.any(np.abs(vals - v) <= half))
        if pct:
            ok = ok or bool(np.any(np.abs(vals * 100.0 - v) <= half))
        if not ok:
            untraced.append(token)
    require(not untraced, f"{len(untraced)} numbers not found in any reports/*.csv: {untraced[:8]}")
    return f"{len(nums)} numbers, all traceable to reports/*.csv"


# ------------------------------------------------------------------ leakage (own check)


def c_leakage_perturbation() -> str:
    t = mod("undercut.types")
    forecast = getattr(mod("undercut.eval.backtest"), "forecast_race", None)
    require(callable(forecast), "undercut.eval.backtest.forecast_race missing")
    clean = mod("undercut.ingest.clean")
    base_lake = lake()
    s = base_lake["sessions"]
    dry25 = s[(s["session_type"] == "Race") & (s["season"] == 2025) & (~s["is_wet"])].sort_values("round")
    require(len(dry25) >= 16, "need >= 16 dry 2025 races")
    picks = dry25.iloc[[5, 10, 15]]
    cols = list(t.FORECAST_COLUMNS)
    notes = []
    for r in picks.itertuples():
        key = t.RaceKey(int(r.season), int(r.round), int(r.circuit_key))
        last = t.cutoff_lap(int(r.total_laps), 0.5)
        base = forecast(base_lake, key, 0.5, "M1")
        require(list(base.columns[: len(cols)]) == cols, f"forecast columns {list(base.columns)} != {cols}")
        require(len(base) > 0, f"{key}: empty forecast")
        laps = base_lake["laps"]
        in_race = (laps["season"] == key.season) & (laps["round"] == key.round) & (laps["session_type"] == "Race")
        order = laps["season"] * 100 + laps["round"]
        here = key.season * 100 + key.round

        # (1) the target race's own future laps, re-cleaned as if the future had been different
        fut = laps.copy()
        mask = in_race & (fut["lap"] > last)
        fut.loc[mask, "lap_time_s"] = fut.loc[mask, "lap_time_s"] + 30.0
        recleaned = clean.apply_cleaning(fut.loc[in_race])
        fut.loc[in_race, "is_clean"] = recleaned["is_clean"].to_numpy()
        fut.loc[in_race, "exclude_reason"] = recleaned["exclude_reason"].to_numpy()
        # (2) every later event
        later = order > here
        fut.loc[later, "lap_time_s"] = fut.loc[later, "lap_time_s"] + 5.0
        out = forecast({**base_lake, "laps": fut}, key, 0.5, "M1")
        joined = base[cols].merge(out[cols], on=["driver", "lap"], suffixes=("", "_p"))
        require(len(joined) > 0, f"{key}: no common forecast rows after perturbation")
        for c in cols[2:]:
            diff = float(np.nanmax(np.abs(joined[c] - joined[c + "_p"])))
            require(diff <= 1e-9, f"{key}: {c} changed by {diff:.3g} s when only post-cutoff or later laps changed")

        # (3) earlier events must matter (priors are actually used)
        past = laps.copy()
        earlier = order < here
        past.loc[earlier, "lap_time_s"] = past.loc[earlier, "lap_time_s"] + 0.2 * past.loc[earlier, "tyre_age"].astype(float)
        changed = forecast({**base_lake, "laps": past}, key, 0.5, "M1")
        j2 = base[cols].merge(changed[cols], on=["driver", "lap"], suffixes=("", "_p"))
        moved = float(np.nanmax(np.abs(j2["mean_s"] - j2["mean_s_p"])))
        require(moved > 1e-6, f"{key}: M1 ignores earlier races (a 0.2 s/lap wear change moved nothing)")
        notes.append(f"{key.season}-{key.round}")
    return f"M1 at 50%: future/later laps change nothing, earlier races do ({', '.join(notes)})"


# ------------------------------------------------------------------ DP reference (own)


def make_problem(n: int, a_max: int, hazard_scale: float, seed: int, start: int = 0,
                 start_age: int = 2, flat: bool = False) -> Any:
    t = mod("undercut.types")
    rng = np.random.default_rng(seed)
    delta = np.array([0.0, 0.4, 0.8]) + rng.normal(0, 0.05, 3)
    beta = np.zeros(3) if flat else np.array([0.09, 0.06, 0.04]) + rng.normal(0, 0.003, 3)
    knee = np.array([18.0, 28.0, 40.0])
    a = np.arange(a_max, dtype=float)[None, :, None]
    lap = np.arange(n, dtype=float)[None, None, :]
    cliff = 0.0 if flat else 0.02
    lap_time = (90.0 + delta[:, None, None] + beta[:, None, None] * a
                + cliff * np.maximum(0.0, a - knee[:, None, None]) ** 2 - 0.055 * lap)
    sc = np.full(n, 0.012 * hazard_scale)
    vsc = np.full(n, 0.010 * hazard_scale)
    sc[0] = 0.08 * hazard_scale
    hazard = t.HazardSpec(sc, vsc, 0.25, 0.5)
    return t.DPProblem(
        total_laps=n, compounds=("SOFT", "MEDIUM", "HARD"), a_max=a_max,
        lap_time_s=lap_time.astype(np.float64), slowdown_s=np.array([0.0, 30.0, 15.0]),
        pit_loss_s=np.array([22.0, 12.0, 15.0]), hazard=hazard,
        start_compound=start, start_age=start_age,
    )


def transition(p: Any, j: int) -> np.ndarray:
    """P from lap j to lap j+1 (1-indexed j), using entry probabilities at index j."""
    h = p.hazard
    return np.array([
        [1 - h.sc_entry[j] - h.vsc_entry[j], h.sc_entry[j], h.vsc_entry[j]],
        [h.sc_exit, 1 - h.sc_exit, 0.0],
        [h.vsc_exit, 0.0, 1 - h.vsc_exit],
    ])


def marginals(p: Any) -> np.ndarray:
    h = p.hazard
    pi = np.zeros((p.total_laps, 3))
    pi[0] = [1 - h.sc_entry[0] - h.vsc_entry[0], h.sc_entry[0], h.vsc_entry[0]]
    for j in range(1, p.total_laps):
        pi[j] = pi[j - 1] @ transition(p, j)
    return pi


def plan_time(p: Any, plan: tuple[Any, ...], pi: np.ndarray) -> float:
    stops = {s.lap: s.compound for s in plan}
    if len(stops) != len(plan) or any(lap < 2 or lap > p.total_laps for lap in stops):
        return math.inf
    c, a, mask, total = p.start_compound, p.start_age, 1 << p.start_compound, 0.0
    for lap in range(1, p.total_laps + 1):
        if lap in stops:
            c, a = stops[lap], 0
            mask |= 1 << c
            total += float(pi[lap - 1] @ p.pit_loss_s)
        if a >= p.a_max:
            return math.inf
        total += float(p.lap_time_s[c, a, lap - 1] + pi[lap - 1] @ p.slowdown_s)
        a += 1
    return total if bin(mask).count("1") >= p.min_dry_compounds else math.inf


def brute_force(p: Any, max_stops: int = 2) -> float:
    t = mod("undercut.types")
    pi = marginals(p)
    best = math.inf
    C = len(p.compounds)
    for k in range(max_stops + 1):
        for laps in itertools.combinations(range(2, p.total_laps + 1), k):
            for comps in itertools.product(range(C), repeat=k):
                plan = tuple(t.Stop(lap, c) for lap, c in zip(laps, comps, strict=True))
                best = min(best, plan_time(p, plan, pi))
    return best


def bellman_residual(p: Any, sol: Any, n_samples: int, seed: int) -> float:
    """Max |V - min over actions of Q| over sampled states, per the types.py semantics."""
    rng = np.random.default_rng(seed)
    C, N, A = len(p.compounds), p.total_laps, p.a_max
    V = sol.value_s
    worst = 0.0
    for _ in range(n_samples):
        i = int(rng.integers(0, N))
        c = int(rng.integers(0, C))
        a = int(rng.integers(0, A + 1))
        m = int(rng.integers(1, 1 << C)) | (1 << c)
        s = int(rng.integers(0, 3))
        P = transition(p, i + 1)[s] if i + 1 < N else None

        def future(c2: int, a2: int, m2: int) -> float:
            if i + 1 == N:
                return float(V[N, c2, a2, m2, 0])
            return float(P @ V[i + 1, c2, a2, m2, :])

        qs = []
        if a < A:
            qs.append(p.lap_time_s[c, a, i] + p.slowdown_s[s] + future(c, a + 1, m))
        if i >= 1:
            for k in range(C):
                qs.append(p.pit_loss_s[s] + p.lap_time_s[k, 0, i] + p.slowdown_s[s] + future(k, 1, m | (1 << k)))
        q = min(qs) if qs else math.inf
        v = float(V[i, c, a, m, s])
        if math.isinf(q) and math.isinf(v):
            continue
        worst = max(worst, abs(v - q))
    return worst


def dp_api() -> Any:
    solve = getattr(mod("undercut.strategy.dp"), "solve", None)
    require(callable(solve), "undercut.strategy.dp.solve missing")
    return solve


def check_solution_shape(p: Any, sol: Any) -> None:
    C, N, A = len(p.compounds), p.total_laps, p.a_max
    require(sol.value_s.shape == (N + 1, C, A + 1, 1 << C, 3), f"value_s shape {sol.value_s.shape}")
    require(sol.policy.shape == (N, C, A + 1, 1 << C, 3), f"policy shape {sol.policy.shape}")
    pi0 = marginals(p)[0]
    v0 = float(pi0 @ sol.value_s[0, p.start_compound, p.start_age, 1 << p.start_compound, :])
    require(abs(v0 - sol.expected_time_s) <= EPS, f"expected_time_s {sol.expected_time_s} != pi_1 . V[0] {v0}")


def c_dp_speed() -> str:
    solve = dp_api()
    p = make_problem(78, 78, 1.0, seed=7)
    solve(p)  # warm-up
    times = []
    for _ in range(9):
        t0 = time.perf_counter()
        solve(p)
        times.append(time.perf_counter() - t0)
    med = float(np.median(times))
    require(med <= DP_BUDGET_S, f"median full solve {med * 1000:.1f} ms > 50 ms (N=78, A_max=78)")
    return f"median {med * 1000:.1f} ms (N=78, A_max=78, 3 compounds, SC+VSC)"


def c_dp_brute_force() -> str:
    solve = dp_api()
    for seed in (1, 2, 3, 4, 5):
        p = make_problem(40, 40, 0.0, seed=seed, start=seed % 3)
        sol = solve(p)
        check_solution_shape(p, sol)
        bf = brute_force(p)
        require(abs(sol.expected_time_s - bf) <= EPS,
                f"seed {seed}: DP {sol.expected_time_s:.6f} != brute force (<=2 stops) {bf:.6f}")
        res = bellman_residual(p, sol, 300, seed)
        require(res <= EPS, f"seed {seed}: Bellman residual {res:.3g} s")
    return "5 no-SC problems: DP == brute force within 1e-6 s; Bellman residual <= 1e-6 s"


def c_dp_hazard_zero() -> str:
    solve = dp_api()
    for seed in (11, 12, 13):
        p = make_problem(50, 50, 0.0, seed=seed)
        sol = solve(p)
        require(abs(sol.open_loop_time_s - sol.expected_time_s) <= EPS,
                f"seed {seed}: hazard 0 but open {sol.open_loop_time_s} != closed {sol.expected_time_s}")
        require(abs(sol.sc_option_value_s) <= EPS, f"seed {seed}: option value {sol.sc_option_value_s} != 0")
    return "open == closed and SC option value == 0 (3 problems)"


def c_dp_option_value() -> str:
    solve = dp_api()
    vals = []
    for seed in range(21, 26):
        p = make_problem(40, 40, 1.0 + (seed - 21) * 0.5, seed=seed, start=seed % 3)
        sol = solve(p)
        check_solution_shape(p, sol)
        pi = marginals(p)
        ov = sol.sc_option_value_s
        require(ov >= -1e-9, f"seed {seed}: SC option value {ov} < 0")
        require(abs(ov - (sol.open_loop_time_s - sol.expected_time_s)) <= EPS,
                f"seed {seed}: option value != open - closed")
        green = plan_time(p, sol.green_plan, pi)
        require(sol.open_loop_time_s <= green + EPS,
                f"seed {seed}: open-loop {sol.open_loop_time_s} worse than its own green plan {green}")
        bf = brute_force(p)
        require(sol.open_loop_time_s <= bf + EPS,
                f"seed {seed}: open-loop {sol.open_loop_time_s} worse than best <=2-stop plan {bf}")
        res = bellman_residual(p, sol, 300, seed)
        require(res <= EPS, f"seed {seed}: Bellman residual {res:.3g} s with hazards")
        vals.append(ov)
    return (f"5 problems with SC/VSC hazard: option value >= 0, = open - closed, "
            f"Bellman exact (values {min(vals):.2f}-{max(vals):.2f} s)")


def c_sim_consistency() -> str:
    solve = dp_api()
    simulate = getattr(mod("undercut.strategy.sim"), "simulate", None)
    require(callable(simulate), "undercut.strategy.sim.simulate missing")
    p = make_problem(50, 50, 2.0, seed=31)
    sol = solve(p)
    res = simulate(p, sol, SIM_SCENARIOS, 2026)
    require(len(res.times_s) == SIM_SCENARIOS, f"simulate returned {len(res.times_s)} scenarios")
    diff = abs(float(np.mean(res.times_s)) - sol.expected_time_s)
    require(diff <= SIM_TOL_S, f"simulator mean differs from DP by {diff:.3f} s > 0.5 s")
    again = simulate(p, sol, SIM_SCENARIOS, 2026)
    require(np.array_equal(res.times_s, again.times_s), "simulate is not deterministic for a fixed seed")
    return f"|sim mean - DP| = {diff:.3f} s over 10,000 scenarios; seeded"


def c_dp_rules() -> str:
    solve = dp_api()
    problems = [make_problem(50, 50, 1.0, seed=s, start=s % 3) for s in (41, 42, 43)]
    # no wear: staying out on one compound would be fastest if the rules allowed it
    problems.append(make_problem(50, 60, 0.0, seed=44, start=2, start_age=0, flat=True))
    problems.append(make_problem(60, 30, 1.0, seed=45, start=0))  # A_max forces stops
    for p in problems:
        sol = solve(p)
        used = {p.start_compound} | {s.compound for s in sol.green_plan}
        require(len(used) >= 2, f"green plan {sol.green_plan} uses a single dry compound")
        edges = [1] + [s.lap for s in sol.green_plan] + [p.total_laps + 1]
        ages = [p.start_age] + [0] * len(sol.green_plan)
        for (lo, hi), a0 in zip(itertools.pairwise(edges), ages, strict=True):
            require(a0 + (hi - lo) <= p.a_max, f"stint laps {lo}-{hi - 1} exceeds A_max {p.a_max}")
        require(math.isfinite(sol.expected_time_s), "expected time not finite")
    return "green plans use >= 2 dry compounds and respect A_max (5 problems)"


# ------------------------------------------------------------------ runner


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-eval", action="store_true", help="skip `make eval` (gate cannot PASS)")
    args = ap.parse_args()
    started_at = time.time() - 1.0

    def eval_step() -> str:
        if args.no_eval:
            raise CheckSkipped("--no-eval: reports not regenerated, gate cannot PASS")
        return c_make("eval", 3 * 3600)()

    checks: list[tuple[str, str, Callable[[], str]]] = [
        ("2.01", "undercut.types exposes the shared interfaces", c_types),
        ("2.02", "`make lint` passes", c_make("lint")),
        ("2.03", "`make test` passes", c_make("test")),
        ("2.04", "§7.4 tests #1-6 and #8 present and passing", c_spec74_tests),
        ("2.05", "leakage-guard tests present and passing", c_leakage_tests),
        ("2.06", "own leakage check: perturb future/later/earlier laps", c_leakage_perturbation),
        ("2.07", "DP full solve <= 50 ms (§7.1)", c_dp_speed),
        ("2.08", "DP == brute force on <=2-stop plans, no SC (§7.4 #1)", c_dp_brute_force),
        ("2.09", "hazard 0: open == closed, option value 0 (§7.4 #2)", c_dp_hazard_zero),
        ("2.10", "SC option value >= 0 and consistent (§7.4 #3)", c_dp_option_value),
        ("2.11", "simulator mean == DP within 0.5 s (§7.4 #5)", c_sim_consistency),
        ("2.12", "rules: >= 2 dry compounds, no stint > A_max (§7.4 #6)", c_dp_rules),
        ("2.13", "`make eval` succeeds", eval_step),
        ("2.14", "reports written by make eval", c_reports_exist(started_at, args.no_eval)),
        ("2.15", "lap_forecast_by_race.csv covers every dry 2024-2026 race", c_lap_csv_coverage),
        ("2.16", "M0 rows match the gate's independent M0", c_m0_matches_reference),
        ("2.17", "§8.3: M1 beats M0b at 50% and 75% (2024-2026)", c_m1_beats_m0b),
        ("2.18", "§8.3: M1 remaining-time median error at 50% <= 10 s", c_m1_remaining),
        ("2.19", "§8.3: M1 80% coverage in 75-85%", c_coverage),
        ("2.20", "§8.3: M3 log-loss beats constant rate on 2026", c_hazard),
        ("2.21", "§8.3: M0 at 50% within 5% of feasibility baselines", c_feasibility),
        ("2.22", "era_shift.md + csv + png (§8.4)", c_era_shift),
        ("2.23", "every number in summary.md traceable to reports/*.csv", c_summary_traceable),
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
    n_skip = sum(r.status == "SKIP" for r in results)
    n_pass = sum(r.status == "PASS" for r in results)
    passed = n_fail == 0 and n_skip == 0
    print(f"GATE 2: {'PASS' if passed else 'FAIL'} ({n_pass}/{len(results)} checks passed)")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
