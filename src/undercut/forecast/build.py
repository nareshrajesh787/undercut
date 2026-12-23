"""Pre-registered forecast for one race (SPEC §9.2).

Everything here is computed from data available before the race starts: earlier races
(priors, hazards, pit loss, neutralization slowdowns, stop-count history) and the practice
and qualifying sessions of the same weekend. The race's own laps are never read
(CLAUDE.md #2); `scripts/gates/phase3.py` check 3.04 proves it by deleting them.

Assumptions (see docs/decisions.md): lap time on compound c at tyre age a on lap t is
``level + delta_c + beta_c * a + cliff + phi * (t - (N + 1) / 2)``, where ``level`` is the
median clean race lap at this circuit in earlier races, ``delta``, ``beta`` and ``phi`` are
M1 posterior draws (priors from earlier races, updated with this weekend's practice laps),
and every car shares that level (the DP's optimal plan does not depend on a constant
per-driver offset, which only shifts the expected time).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from undercut.eval.metrics import tuples_of
from undercut.models.core import IDX
from undercut.models.priors import build_priors
from undercut.models.registry import get_hazard_model, get_lap_model, get_pit_loss_model
from undercut.strategy.dp import solve
from undercut.types import (
    DRY_COMPOUNDS,
    DPProblem,
    DPSolution,
    FloatArray,
    HazardSpec,
    Lake,
    RaceKey,
    TrackState,
)

SCHEMA_VERSION = 1
MODEL_VERSIONS = {"M1": "1", "M2": "1", "M3": "1", "dp": "1"}
N_DRAWS = 48
STOP_PRIOR_STRENGTH = 10.0
Z80 = 1.2815515655446004
DEFAULT_SLOWDOWN_S = {TrackState.SC: 35.0, TrackState.VSC: 14.0}
HISTORY_SEASONS = (2022, 2025)
SLOWDOWN_RACES = 40
LONG_RUN_LAPS = 6
TRIM_MADS = 3.0


def default_seed() -> int:
    return int(os.environ.get("UNDERCUT_SEED", "2026"))


# ------------------------------------------------------------------------------ helpers


def race_row(lake: Lake, season: int, rnd: int) -> pd.Series:
    s = lake["sessions"]
    r = s[(s["season"] == season) & (s["round"] == rnd) & (s["session_type"] == "Race")]
    if len(r) != 1:
        raise ValueError(f"no Race session for season {season} round {rnd}")
    return r.iloc[0]


def race_key(row: pd.Series) -> RaceKey:
    return RaceKey(int(row["season"]), int(row["round"]), int(row["circuit_key"]))


def earlier_race_sessions(lake: Lake, key: RaceKey, *, dry_only: bool) -> pd.DataFrame:
    s = lake["sessions"]
    s = s[s["session_type"] == "Race"]
    before = (s["season"] < key.season) | ((s["season"] == key.season) & (s["round"] < key.round))
    out = s[before]
    if dry_only:
        out = out[~out["is_wet"].astype(bool)]
    return out.sort_values(["season", "round"])


def git_sha(repo: Path) -> str:
    for name in ("UNDERCUT_CODE_SHA", "GITHUB_SHA"):
        v = os.environ.get(name, "")
        if len(v) == 40:
            return v
    out = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=False
    )
    sha = out.stdout.strip()
    if out.returncode != 0 or len(sha) != 40:
        raise RuntimeError("cannot determine the code git SHA (set UNDERCUT_CODE_SHA)")
    return sha


def data_release_id(lake_dir: Path) -> str:
    """Release tag of the lake, else a short hash of the pinned source SHAs."""
    tag = os.environ.get("UNDERCUT_DATA_RELEASE", "")
    if tag:
        return tag
    build = lake_dir / "_build.json"
    if build.is_file():
        shas = json.loads(build.read_text()).get("source_shas", {})
        digest = hashlib.sha256(json.dumps(shas, sort_keys=True).encode()).hexdigest()[:12]
        return f"lake-{digest}"
    return "lake-unversioned"


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.UTC).replace(microsecond=0)


def start_utc(row: pd.Series) -> dt.datetime:
    start: dt.datetime = pd.Timestamp(row["start_utc"]).to_pydatetime()
    return start.astimezone(dt.UTC)


def clean_json(x: Any) -> Any:
    """Make a structure JSON-safe: NaN and inf become None, numpy scalars become Python."""
    if isinstance(x, Mapping):
        return {str(k): clean_json(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean_json(v) for v in x]
    if isinstance(x, (np.floating, float)):
        f = float(x)
        return f if np.isfinite(f) else None
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def dump_json(obj: Mapping[str, Any]) -> str:
    return json.dumps(clean_json(obj), indent=2, sort_keys=True, allow_nan=False) + "\n"


# ------------------------------------------------------------------- stop-count history


def stop_category(n_stops: int) -> str:
    return "p1" if n_stops <= 1 else "p2" if n_stops == 2 else "p3plus"


def classified_drivers(race_laps: pd.DataFrame, total_laps: int) -> list[str]:
    last = race_laps.sort_values("lap").groupby("driver").tail(1)
    return [str(d) for d in last.loc[last["lap"] >= 0.9 * total_laps, "driver"]]


def stop_frequencies(lake: Lake, before_utc: pd.Timestamp) -> dict[str, float]:
    """Category frequencies over classified drivers of dry 2022-2025 races that started before."""
    s = lake["sessions"]
    hist = s[
        (s["session_type"] == "Race")
        & ~s["is_wet"].astype(bool)
        & s["season"].between(*HISTORY_SEASONS)
        & (s["start_utc"] < before_utc)
    ]
    laps, stops = lake["laps"], lake["pit_stops"]
    counts = {"p1": 0, "p2": 0, "p3plus": 0}
    for h in tuples_of(hist):
        lm = (laps["season"] == h.season) & (laps["round"] == h.round)
        rl = laps[lm & (laps["session_type"] == "Race")]
        sm = (stops["season"] == h.season) & (stops["round"] == h.round)
        n = stops[sm & (stops["session_type"] == "Race")].groupby("driver").size()
        for d in classified_drivers(rl, int(h.total_laps)):
            counts[stop_category(int(n.get(d, 0)))] += 1
    total = sum(counts.values())
    if total == 0:
        return {"p1": 1 / 3, "p2": 1 / 3, "p3plus": 1 / 3}
    return {k: v / total for k, v in counts.items()}


# --------------------------------------------------------------------- lap-time inputs


def race_level_s(lake: Lake, key: RaceKey) -> float:
    """Median clean race lap at this circuit in the latest earlier race that has clean laps."""
    prior = earlier_race_sessions(lake, key, dry_only=True)
    laps = lake["laps"]
    for circuit_only in (True, False):
        cand = prior[prior["circuit_key"] == key.circuit_key] if circuit_only else prior.tail(5)
        for r in cand.iloc[::-1].itertuples():
            m = (laps["season"] == r.season) & (laps["round"] == r.round)
            x = laps[m & (laps["session_type"] == "Race") & laps["is_clean"].astype(bool)]
            if len(x):
                return float(x["lap_time_s"].median())
    raise ValueError("no earlier clean race laps to set the lap-time level")


def neutralization_slowdowns(lake: Lake, key: RaceKey) -> dict[TrackState, float]:
    """Median extra seconds of a neutralized lap over the race's green median, earlier races."""
    prior = earlier_race_sessions(lake, key, dry_only=True).tail(SLOWDOWN_RACES)
    laps, neut = lake["laps"], lake["neutralizations"]
    extra: dict[str, list[float]] = {"SC": [], "VSC": []}
    for r in prior.itertuples():
        rl = laps[
            (laps["season"] == r.season)
            & (laps["round"] == r.round)
            & (laps["session_type"] == "Race")
        ]
        green = rl.loc[rl["is_clean"].astype(bool), "lap_time_s"].median()
        if not np.isfinite(green):
            continue
        nn = neut[
            (neut["season"] == r.season)
            & (neut["round"] == r.round)
            & (neut["session_type"] == "Race")
        ]
        for n in nn.itertuples():
            if n.type not in extra:
                continue
            inside = rl[
                (rl["lap"] > n.start_lap)
                & (rl["lap"] <= n.end_lap)
                & ~rl["pit_in"].astype(bool)
                & ~rl["pit_out"].astype(bool)
                & rl["lap_time_s"].notna()
            ]
            extra[str(n.type)].extend((inside["lap_time_s"] - green).tolist())
    out: dict[TrackState, float] = {}
    for state, name in ((TrackState.SC, "SC"), (TrackState.VSC, "VSC")):
        v = np.asarray(extra[name], dtype=float)
        out[state] = float(np.median(v)) if len(v) >= 10 else DEFAULT_SLOWDOWN_S[state]
        out[state] = max(out[state], 0.0)
    return out


def weekend_laps(lake: Lake, key: RaceKey, prefix: str) -> pd.DataFrame:
    laps = lake["laps"]
    m = (
        (laps["season"] == key.season)
        & (laps["round"] == key.round)
        & laps["session_type"].astype(str).str.startswith(prefix)
    )
    return laps.loc[m]


def start_compounds(lake: Lake, key: RaceKey) -> dict[str, str]:
    """Each qualifying driver's starting tyre: the compound of their fastest qualifying lap."""
    q = weekend_laps(lake, key, "Qualifying")
    q = q[q["compound"].isin(DRY_COMPOUNDS) & q["lap_time_s"].notna()]
    best = q.sort_values("lap_time_s").groupby("driver").head(1)
    return {str(d): str(c) for d, c in zip(best["driver"], best["compound"], strict=True)}


def long_run_laps(practice: pd.DataFrame) -> pd.DataFrame:
    """Practice long runs (SPEC §9.1): clean laps in runs of at least ``LONG_RUN_LAPS``
    consecutive laps on one stint, with laps slower than the run's median by more than
    ``TRIM_MADS`` robust sds trimmed."""
    x = practice[practice["is_clean"].astype(bool)].sort_values(["session_type", "driver", "lap"])
    if x.empty:
        return x.copy()
    gap = x.groupby(["session_type", "driver", "stint"])["lap"].diff().fillna(1) != 1
    run_id = gap.cumsum()
    keys = ["session_type", "driver", "stint"]
    x = x.assign(run=run_id.to_numpy())
    size = x.groupby([*keys, "run"])["lap"].transform("size")
    x = x[size >= LONG_RUN_LAPS]
    grp = x.groupby([*keys, "run"])["lap_time_s"]
    med = grp.transform("median")
    mad = (x["lap_time_s"] - med).abs().groupby([x[k] for k in [*keys, "run"]]).transform("median")
    keep = (x["lap_time_s"] - med) <= TRIM_MADS * 1.4826 * mad.clip(lower=0.2)
    return x[keep].drop(columns="run").copy()


def fit_weekend(lake: Lake, key: RaceKey) -> Any:
    """M1 fitted on this weekend's practice laps (lap index zeroed: fuel differs from the race)."""
    prior_laps = long_run_laps(weekend_laps(lake, key, "Practice"))
    prior_laps["lap"] = 0
    priors = build_priors(lake, key)
    return get_lap_model("M1", conformal=False).fit(prior_laps, priors), priors


@dataclass(frozen=True)
class Posterior:
    mean: FloatArray
    cov: FloatArray
    driver_offset_s: dict[str, float]
    kappa_s: Mapping[str, float]
    knee_laps: Mapping[str, float]


def posterior(lake: Lake, key: RaceKey) -> Posterior:
    fitted, priors = fit_weekend(lake, key)
    state = fitted.state
    names = ("delta_MEDIUM", "delta_HARD", "beta_SOFT", "beta_MEDIUM", "beta_HARD", "phi", "gamma")
    sh_mean = np.asarray(state.shared_mean, dtype=float)
    sh_cov = np.asarray(state.shared_cov(), dtype=float)
    assert len(names) == len(sh_mean)
    mu = {
        n.split("|", 1)[1]: float(m)
        for n, m in zip(state.rest_names, state.mean[len(sh_mean) :], strict=False)
        if n.startswith("mu|")
    }
    med = float(np.median(list(mu.values()))) if mu else 0.0
    offsets = {d: v - med for d, v in mu.items()}
    return Posterior(sh_mean, sh_cov, offsets, priors.kappa_s, priors.knee_laps)


def lap_time_tensor(
    shared: FloatArray, level: float, n_laps: int, a_max: int, post: Posterior
) -> FloatArray:
    """``(3, a_max, N)`` green-flag lap times for one parameter vector."""
    age = np.arange(a_max, dtype=float)[None, :, None]
    lap = np.arange(1, n_laps + 1, dtype=float)[None, None, :] - (n_laps + 1) / 2.0
    delta = np.array([0.0, shared[IDX["delta_MEDIUM"]], shared[IDX["delta_HARD"]]])
    beta = np.array([max(shared[IDX[f"beta_{c}"]], 0.0) for c in DRY_COMPOUNDS])
    cliff = np.zeros((3, a_max, 1))
    for i, c in enumerate(DRY_COMPOUNDS):
        k = float(post.kappa_s.get(c, 0.0))
        if k:
            knee = float(post.knee_laps.get(c, 0.0))
            cliff[i, :, 0] = k * np.maximum(0.0, np.arange(a_max) - knee) ** 2
    out = (
        level + delta[:, None, None] + beta[:, None, None] * age + cliff + shared[IDX["phi"]] * lap
    )
    return np.asarray(out, dtype=np.float64)


# ---------------------------------------------------------------------------- hazards


def p_at_least_one(hazard: HazardSpec, kind: str) -> float:
    """P(at least one neutralization of ``kind``) in the DP's track-state chain."""
    n = len(hazard.sc_entry)
    entry = hazard.sc_entry if kind == "SC" else hazard.vsc_entry
    other = hazard.vsc_entry if kind == "SC" else hazard.sc_entry
    exit_other = hazard.vsc_exit if kind == "SC" else hazard.sc_exit
    # states: GREEN, OTHER (the other type active), HIT (absorbing)
    p = np.array([max(0.0, 1.0 - entry[0] - other[0]), other[0], entry[0]])
    for j in range(1, n):
        g, o, h = p
        p = np.array(
            [
                g * max(0.0, 1.0 - entry[j] - other[j]) + o * exit_other,
                g * other[j] + o * (1.0 - exit_other),
                h + g * entry[j],
            ]
        )
    return float(min(max(p[2], 0.0), 1.0))


def street_circuit(lake: Lake, key: RaceKey) -> bool:
    c = lake["circuits"]
    row = c[(c["season"] == key.season) & (c["circuit_key"] == key.circuit_key)]
    return bool(row["street_circuit"].iloc[0]) if len(row) else False


# ---------------------------------------------------------------------------- strategy


def make_problem(
    shared: FloatArray,
    *,
    level: float,
    n_laps: int,
    start: int,
    hazard: HazardSpec,
    slowdown: FloatArray,
    pit_loss: FloatArray,
    post: Posterior,
) -> DPProblem:
    a_max = n_laps
    return DPProblem(
        total_laps=n_laps,
        compounds=DRY_COMPOUNDS,
        a_max=a_max,
        lap_time_s=lap_time_tensor(shared, level, n_laps, a_max, post),
        slowdown_s=slowdown,
        pit_loss_s=pit_loss,
        hazard=hazard,
        start_compound=start,
        start_age=0,
    )


def tyre_ages(plan: tuple[Any, ...], n_laps: int) -> list[int]:
    """Tyre age at the start of each lap along a plan."""
    stops = {s.lap for s in plan}
    ages, age = [], 0
    for t in range(1, n_laps + 1):
        if t in stops:
            age = 0
        ages.append(age)
        age += 1
    return ages


def reaction_laps(sol: DPSolution, n_laps: int) -> tuple[list[int], list[int]]:
    ages = tyre_ages(sol.green_plan, n_laps)
    sc = [t for t in range(2, n_laps + 1) if bool(sol.sc_reaction[t - 1, ages[t - 1]])]
    vsc = [t for t in range(2, n_laps + 1) if bool(sol.vsc_reaction[t - 1, ages[t - 1]])]
    return sc, vsc


def quantile_int(values: list[int], q: float) -> int:
    return int(np.percentile(np.asarray(values), q, method="nearest"))


@dataclass(frozen=True)
class StartGroup:
    base: DPSolution
    plans: list[tuple[Any, ...]]


def solve_group(
    draws: FloatArray,
    mean_shared: FloatArray,
    *,
    start: int,
    level: float,
    n_laps: int,
    hazard: HazardSpec,
    slowdown: FloatArray,
    pit_loss: FloatArray,
    post: Posterior,
) -> StartGroup:
    base = solve(
        make_problem(
            mean_shared,
            level=level,
            n_laps=n_laps,
            start=start,
            hazard=hazard,
            slowdown=slowdown,
            pit_loss=pit_loss,
            post=post,
        )
    )
    plans = [
        solve(
            make_problem(
                d,
                level=level,
                n_laps=n_laps,
                start=start,
                hazard=hazard,
                slowdown=slowdown,
                pit_loss=pit_loss,
                post=post,
            )
        ).green_plan
        for d in draws
    ]
    return StartGroup(base, plans)


def strategy_block(
    group: StartGroup, n_laps: int, offset_s: float, start_compound: str
) -> dict[str, Any]:
    sol = group.base
    shift = offset_s * n_laps
    plan = sol.green_plan
    windows = []
    for k in range(1, len(plan) + 1):
        laps = [p[k - 1].lap for p in group.plans if len(p) >= k]
        if len(laps) < 3:
            laps = [plan[k - 1].lap] * 3
        p10, p50, p90 = (quantile_int(laps, q) for q in (10, 50, 90))
        windows.append({"stop": k, "p10": p10, "p50": p50, "p90": p90})
    sc, vsc = reaction_laps(sol, n_laps)
    return {
        "start_compound": start_compound,
        "expected_time_s": sol.expected_time_s + shift,
        "stop_family_s": {
            str(k): (float(v) + shift if np.isfinite(v) else None)
            for k, v in sorted(sol.stop_family_s.items())
        },
        "green_plan": [{"lap": s.lap, "compound": DRY_COMPOUNDS[s.compound]} for s in plan],
        "pit_windows": windows,
        "sc_reaction": {"pit_under_sc_laps": sc, "pit_under_vsc_laps": vsc},
        "sc_option_value_s": max(sol.sc_option_value_s, 0.0),
    }


# ---------------------------------------------------------------------------- forecast


def build_forecast(
    lake: Lake,
    season: int,
    rnd: int,
    *,
    dry_run: bool,
    code_sha: str,
    data_release: str,
    generated_utc: dt.datetime | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    row = race_row(lake, season, rnd)
    key = race_key(row)
    n_laps = int(row["total_laps"])
    started = start_utc(row)
    generated = generated_utc or utc_now()
    rng = np.random.default_rng((default_seed() if seed is None else seed) + 1000 * key.round)

    post = posterior(lake, key)
    level = race_level_s(lake, key)
    slow = neutralization_slowdowns(lake, key)
    slowdown = np.array([0.0, slow[TrackState.SC], slow[TrackState.VSC]])
    pit_model = get_pit_loss_model(lake, key)
    pit_med = {s: pit_model.predict(key.circuit_key, s).median_s for s in TrackState}
    pit_loss = np.array(
        [
            pit_med[TrackState.GREEN],
            max(pit_med[TrackState.SC] - slowdown[1], 0.0),
            max(pit_med[TrackState.VSC] - slowdown[2], 0.0),
        ]
    )
    hazard = get_hazard_model("M3", lake, key).hazard(key, n_laps, street_circuit(lake, key))

    shared_mean = post.mean[: len(IDX)]
    shared_cov = post.cov[: len(IDX), : len(IDX)]
    draws = rng.multivariate_normal(shared_mean, shared_cov, size=N_DRAWS)

    sd = np.sqrt(np.diag(shared_cov))
    wear = {}
    for c in DRY_COMPOUNDS:
        i = IDX[f"beta_{c}"]
        m, s = float(shared_mean[i]), float(sd[i])
        wear[c] = {"p10": m - Z80 * s, "p50": m, "p90": m + Z80 * s}

    starts = start_compounds(lake, key)
    modal = pd.Series(list(starts.values())).mode()
    ref_start = str(modal.iloc[0]) if len(modal) else "MEDIUM"
    needed = sorted({ref_start, *starts.values()}, key=DRY_COMPOUNDS.index)
    groups = {
        c: solve_group(
            draws,
            shared_mean,
            start=DRY_COMPOUNDS.index(c),
            level=level,
            n_laps=n_laps,
            hazard=hazard,
            slowdown=slowdown,
            pit_loss=pit_loss,
            post=post,
        )
        for c in needed
    }

    ref_group = groups[ref_start]
    counts = {"p1": 0.0, "p2": 0.0, "p3plus": 0.0}
    for plan in ref_group.plans:
        counts[stop_category(len(plan))] += 1.0
    hist = stop_frequencies(lake, pd.Timestamp(row["start_utc"]))
    denom = len(ref_group.plans) + STOP_PRIOR_STRENGTH
    stop_count = {k: (counts[k] + STOP_PRIOR_STRENGTH * hist[k]) / denom for k in counts}

    drivers = [
        {
            "driver": d,
            **strategy_block(groups[c], n_laps, post.driver_offset_s.get(d, 0.0), c),
        }
        for d, c in sorted(starts.items())
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "season": key.season,
        "round": key.round,
        "circuit_key": key.circuit_key,
        "dry_run": dry_run,
        "generated_utc": generated.isoformat(),
        "code_sha": code_sha,
        "data_release": data_release,
        "model_versions": dict(MODEL_VERSIONS),
        "valid_for": "dry",
        "data_cutoff_utc": (started if dry_run else min(started, generated)).isoformat(),
        "wear_slope_s_per_lap": wear,
        "stop_count": stop_count,
        "p_sc": p_at_least_one(hazard, "SC"),
        "p_vsc": p_at_least_one(hazard, "VSC"),
        "reference_car": strategy_block(ref_group, n_laps, 0.0, ref_start),
        "drivers": drivers,
    }
