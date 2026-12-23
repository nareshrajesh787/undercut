"""Scoring of a pre-registered forecast against the realized race (SPEC §9.4)."""

from __future__ import annotations

import datetime as dt
import hashlib
import math
from typing import Any

import numpy as np
import pandas as pd

from undercut.eval.backtest import forecast_race, race_laps, target_laps
from undercut.eval.metrics import join_targets, round_metric, score_laps
from undercut.forecast.build import (
    classified_drivers,
    race_key,
    race_row,
    stop_category,
    stop_frequencies,
    utc_now,
)
from undercut.types import CUTOFFS, DRY_COMPOUNDS, Lake, cutoff_lap

SCHEMA_VERSION = 1
MIN_SLOPE_LAPS = 40
MIN_AGE_SPREAD = 6.0
TOP_N = 10
EPS = 1e-12


def realized_wear_slopes(laps: pd.DataFrame) -> dict[str, float | None]:
    """Per-compound tyre-age slope (s/lap) of the race's clean laps.

    Least squares with a fixed effect per driver and compound, a common lap-number term
    (fuel burn) and one age slope per compound. ``None`` when a compound has too few laps
    or too little age spread to identify a slope.
    """
    x = laps[laps["is_clean"].astype(bool) & laps["compound"].isin(DRY_COMPOUNDS)]
    x = x[x["tyre_age"].notna() & x["lap_time_s"].notna()]
    usable = [
        c
        for c in DRY_COMPOUNDS
        if (x["compound"] == c).sum() >= MIN_SLOPE_LAPS
        and float(x.loc[x["compound"] == c, "tyre_age"].astype(float).std()) >= MIN_AGE_SPREAD / 3
        and float(np.ptp(x.loc[x["compound"] == c, "tyre_age"].astype(float))) >= MIN_AGE_SPREAD
    ]
    out: dict[str, float | None] = dict.fromkeys(DRY_COMPOUNDS)
    if not usable:
        return out
    x = x[x["compound"].isin(usable)]
    drivers = sorted(x["driver"].astype(str).unique())
    cols = [(x["driver"].astype(str) == d).to_numpy(dtype=float) for d in drivers]
    cols += [(x["compound"] == c).to_numpy(dtype=float) for c in usable]
    cols.append(x["lap"].to_numpy(dtype=float))
    for c in usable:
        cols.append(x["tyre_age"].astype(float).to_numpy() * (x["compound"] == c).to_numpy())
    design = np.column_stack(cols)
    beta, *_ = np.linalg.lstsq(design, x["lap_time_s"].to_numpy(dtype=float), rcond=None)
    for i, c in enumerate(usable):
        out[c] = float(beta[len(drivers) + len(usable) + 1 + i])
    return out


def score_wear(forecast: dict[str, Any], slopes: dict[str, float | None]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for c, q in forecast["wear_slope_s_per_lap"].items():
        r = slopes.get(c)
        if r is None:
            out[c] = {"realized_s_per_lap": None, "hit": None, "abs_error_s_per_lap": None}
        else:
            out[c] = {
                "realized_s_per_lap": r,
                "hit": bool(q["p10"] <= r <= q["p90"]),
                "abs_error_s_per_lap": abs(r - q["p50"]),
            }
    return out


def score_stop_counts(
    forecast: dict[str, Any], categories: list[str], baseline: dict[str, float]
) -> dict[str, Any]:
    realized = {k: categories.count(k) for k in ("p1", "p2", "p3plus")}
    log_score = float(np.mean([math.log(max(forecast["stop_count"][c], EPS)) for c in categories]))
    base = float(np.mean([math.log(max(baseline[c], EPS)) for c in categories]))
    return {"realized": realized, "log_score": log_score, "baseline_log_score": base}


def pit_window_share(
    forecast: dict[str, Any], laps: pd.DataFrame, stops: pd.DataFrame, total_laps: int
) -> dict[str, Any]:
    last = laps.sort_values("lap").groupby("driver").tail(1)
    done = last[last["lap"] >= 0.9 * total_laps]
    top = done[done["position"].notna() & (done["position"] <= TOP_N)]
    blocks = {d["driver"]: d for d in forecast["drivers"]}
    inside = 0
    for d in top["driver"]:
        windows = (blocks.get(str(d)) or forecast["reference_car"])["pit_windows"]
        stop_laps = sorted(int(v) for v in stops.loc[stops["driver"] == d, "lap"])
        if len(stop_laps) == len(windows) and all(
            w["p10"] <= lap <= w["p90"] for w, lap in zip(windows, stop_laps, strict=True)
        ):
            inside += 1
    n = len(top)
    return {"n_drivers": n, "share_inside": inside / n if n else None}


def remaining_time_errors(lake: Lake, season: int, rnd: int) -> dict[str, float | None]:
    """Median-over-drivers remaining-time error of M1 at each cutoff (SPEC §8, same as reports/)."""
    row = race_row(lake, season, rnd)
    key = race_key(row)
    laps = race_laps(lake, key)
    out: dict[str, float | None] = {}
    for c in CUTOFFS:
        fc = forecast_race(lake, key, c, "M1")
        sc = score_laps(join_targets(fc, target_laps(laps, cutoff_lap(int(row["total_laps"]), c))))
        v = sc.remaining_time_medae_s
        out[f"{c:g}"] = round_metric(v) if np.isfinite(v) else None
    return out


def build_score(
    lake: Lake,
    forecast: dict[str, Any],
    forecast_bytes: bytes,
    *,
    code_sha: str,
    generated_utc: dt.datetime | None = None,
) -> dict[str, Any]:
    season, rnd = int(forecast["season"]), int(forecast["round"])
    row = race_row(lake, season, rnd)
    key = race_key(row)
    total = int(row["total_laps"])
    laps = race_laps(lake, key)
    stops_all = lake["pit_stops"]
    stops = stops_all[
        (stops_all["season"] == season)
        & (stops_all["round"] == rnd)
        & (stops_all["session_type"] == "Race")
    ]
    neut = lake["neutralizations"]
    neut = neut[
        (neut["season"] == season) & (neut["round"] == rnd) & (neut["session_type"] == "Race")
    ]
    n_stops = stops.groupby("driver").size()
    cats = [stop_category(int(n_stops.get(d, 0))) for d in classified_drivers(laps, total)]
    baseline = stop_frequencies(lake, pd.Timestamp(row["start_utc"]))

    def sc_block(kind: str, p: float) -> dict[str, Any]:
        occurred = bool((neut["type"] == kind).any())
        return {"occurred": occurred, "p": p, "brier": (p - float(occurred)) ** 2}

    return {
        "schema_version": SCHEMA_VERSION,
        "season": season,
        "round": rnd,
        "circuit_key": key.circuit_key,
        "dry_run": bool(forecast["dry_run"]),
        "generated_utc": (generated_utc or utc_now()).isoformat(),
        "code_sha": code_sha,
        "forecast_sha256": hashlib.sha256(forecast_bytes).hexdigest(),
        "in_scope": not bool(row["is_wet"]),
        "wear_slope": score_wear(forecast, realized_wear_slopes(laps)),
        "stop_count": score_stop_counts(forecast, cats, baseline),
        "sc": sc_block("SC", float(forecast["p_sc"])),
        "vsc": sc_block("VSC", float(forecast["p_vsc"])),
        "pit_windows": pit_window_share(forecast, laps, stops, total),
        "remaining_time_error_s": remaining_time_errors(lake, season, rnd),
    }
