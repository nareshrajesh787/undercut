"""Static data for the web app (SPEC §10.4): ``uv run undercut export site``.

Writes ``site-data/``:
* ``summary.json``: headline numbers copied from reports/ and the track record from
  forecasts/ and scores/ (dry runs are listed separately and never counted, SPEC §9.1).
* ``deg.json``: realized per-race wear slopes by compound and circuit, and their spread
  for 2022-2025 against 2026.
* ``races/<season>-<round>.json``: replay data. For every driver and lap k: the M1 wear
  posterior after the clean laps up to k (earlier races as priors, SPEC §6.1), the
  advisor's action at the start of lap k + 1 under green and under SC, and the actual stints.
* ``params/<season>-<round>.json``: the sandbox problem (lap-time parameters, slowdowns,
  pit losses, hazards), built only from data before the race, as in the forecast.
Every number the site shows comes from these files or from reports/ (CLAUDE.md #1).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from undercut.eval.backtest import race_laps
from undercut.eval.metrics import tuples_of
from undercut.forecast import build as fb
from undercut.forecast.score import realized_wear_slopes
from undercut.models.core import IDX
from undercut.models.priors import build_priors
from undercut.models.registry import get_hazard_model, get_lap_model, get_pit_loss_model
from undercut.strategy.dp import solve
from undercut.types import DRY_COMPOUNDS, Lake, RaceKey, TrackState, training_laps

N_REPLAY_2026 = 2
REPLAY_FIXED = ((2025, 24),)  # 2025 Abu Dhabi, the Phase 3 replay race
ROUND_DP = 4


def r(x: float | None, nd: int = 4) -> float | None:
    if x is None or not np.isfinite(x):
        return None
    return round(float(x), nd)


def replay_races(lake: Lake) -> list[RaceKey]:
    s = lake["sessions"]
    races = s[(s["session_type"] == "Race") & ~s["is_wet"].astype(bool)].sort_values(
        ["season", "round"]
    )
    keys = [fb.race_key(row) for _, row in races.iterrows()]
    fixed = [k for k in keys if (k.season, k.round) in REPLAY_FIXED]
    latest = [k for k in keys if k.season == 2026][-N_REPLAY_2026:]
    return fixed + latest


# ---------------------------------------------------------------------------- summary


def read_json_dir(base: Path) -> list[dict[str, Any]]:
    if not base.is_dir():
        return []
    return [json.loads(p.read_text()) for p in sorted(base.rglob("*.json"))]


def summary(root: Path) -> dict[str, Any]:
    lap = pd.read_csv(root / "reports" / "summary_lap.csv")
    haz = pd.read_csv(root / "reports" / "summary_hazard.csv")
    m1 = lap[lap["model"] == "M1"].sort_values("cutoff")
    forecasts = read_json_dir(root / "forecasts")
    scores = {(s["season"], s["round"]): s for s in read_json_dir(root / "scores")}
    record = []
    for f in sorted(forecasts, key=lambda f: (f["season"], f["round"])):
        s = scores.get((f["season"], f["round"]))
        record.append(
            {
                "season": f["season"],
                "round": f["round"],
                "circuit_key": f["circuit_key"],
                "dry_run": f["dry_run"],
                "generated_utc": f["generated_utc"],
                "p_sc": r(f["p_sc"]),
                "stop_count": {k: r(v) for k, v in f["stop_count"].items()},
                "score": None
                if s is None
                else {
                    "in_scope": s["in_scope"],
                    "stop_log_score": r(s["stop_count"]["log_score"]),
                    "stop_baseline_log_score": r(s["stop_count"]["baseline_log_score"]),
                    "sc_brier": r(s["sc"]["brier"]),
                    "vsc_brier": r(s["vsc"]["brier"]),
                    "pit_window_share": r(s["pit_windows"]["share_inside"]),
                },
            }
        )
    return {
        "headline": {
            "m1_remaining_time_error_50_s": r(
                float(m1.loc[m1["cutoff"] == 0.5, "median_remaining_time_medae_s"].iloc[0]), 2
            ),
            "n_eval_races": int(m1.loc[m1["cutoff"] == 0.5, "n_races"].iloc[0]),
            "n_forecasts_counted": sum(1 for x in record if not x["dry_run"]),
        },
        "lap_models": [
            {
                "model": row.model,
                "cutoff": float(row.cutoff),
                "median_lap_rmse_s": r(row.median_lap_rmse_s, 3),
                "median_remaining_time_medae_s": r(row.median_remaining_time_medae_s, 2),
                "pooled_coverage_80": r(row.pooled_coverage_80, 3),
            }
            for row in tuples_of(lap)
        ],
        "hazard": [
            {"model": row.model, "pooled_log_loss": r(row.pooled_log_loss, 5)}
            for row in tuples_of(haz)
        ],
        "track_record": [x for x in record if not x["dry_run"]],
        "dry_runs": [x for x in record if x["dry_run"]],
    }


def gallery(root: Path) -> dict[str, Any]:
    """The error gallery (SPEC §8.5) as written by `make eval`."""
    g = pd.read_csv(root / "reports" / "error_gallery.csv")
    return {
        "races": [
            {
                "season": int(x.season),
                "round": int(x.round),
                "event_name": str(x.event_name),
                "remaining_time_medae_s": r(float(x.remaining_time_medae_s), 1),
                "cause": str(x.cause),
                "evidence": str(x.evidence),
            }
            for x in tuples_of(g)
        ]
    }


# -------------------------------------------------------------------------------- deg


def degradation(lake: Lake) -> dict[str, Any]:
    s = lake["sessions"]
    races = s[(s["session_type"] == "Race") & ~s["is_wet"].astype(bool)].sort_values(
        ["season", "round"]
    )
    rows = []
    for _, row in races.iterrows():
        key = fb.race_key(row)
        slopes = realized_wear_slopes(race_laps(lake, key))
        for c, v in slopes.items():
            if v is not None:
                rows.append(
                    {
                        "season": key.season,
                        "round": key.round,
                        "circuit_key": key.circuit_key,
                        "circuit_name": str(row["circuit_name"]),
                        "compound": c,
                        "slope_s_per_lap": r(v),
                    }
                )
    df = pd.DataFrame(rows)
    spread = []
    for era, sel in (("2022-2025", df["season"] <= 2025), ("2026", df["season"] == 2026)):
        for c in DRY_COMPOUNDS:
            vals = df.loc[sel & (df["compound"] == c), "slope_s_per_lap"].to_numpy(dtype=float)
            if len(vals):
                spread.append(
                    {
                        "era": era,
                        "compound": c,
                        "n_races": len(vals),
                        "p10": r(float(np.percentile(vals, 10))),
                        "p50": r(float(np.percentile(vals, 50))),
                        "p90": r(float(np.percentile(vals, 90))),
                    }
                )
    return {"by_race": rows, "by_era": spread}


# ----------------------------------------------------------------------------- params


def sandbox_params(lake: Lake, key: RaceKey) -> dict[str, Any]:
    row = fb.race_row(lake, key.season, key.round)
    n = int(row["total_laps"])
    post = fb.posterior(lake, key)
    slow = fb.neutralization_slowdowns(lake, key)
    pit = get_pit_loss_model(lake, key)
    med = {st: pit.predict(key.circuit_key, st).median_s for st in TrackState}
    hazard = get_hazard_model("M3", lake, key).hazard(key, n, fb.street_circuit(lake, key))
    shared = post.mean[: len(IDX)]
    return {
        "season": key.season,
        "round": key.round,
        "circuit_key": key.circuit_key,
        "circuit_name": str(row["circuit_name"]),
        "total_laps": n,
        "compounds": list(DRY_COMPOUNDS),
        "level_s": r(fb.race_level_s(lake, key), 3),
        "delta_s": [0.0, r(shared[IDX["delta_MEDIUM"]]), r(shared[IDX["delta_HARD"]])],
        "beta_s_per_lap": [r(max(shared[IDX[f"beta_{c}"]], 0.0)) for c in DRY_COMPOUNDS],
        "phi_s_per_lap": r(shared[IDX["phi"]], 5),
        "slowdown_s": [0.0, r(slow[TrackState.SC], 3), r(slow[TrackState.VSC], 3)],
        "pit_loss_s": [
            r(med[TrackState.GREEN], 3),
            r(max(med[TrackState.SC] - slow[TrackState.SC], 0.0), 3),
            r(max(med[TrackState.VSC] - slow[TrackState.VSC], 0.0), 3),
        ],
        "hazard": {
            "sc_entry": [r(v, 6) for v in hazard.sc_entry],
            "vsc_entry": [r(v, 6) for v in hazard.vsc_entry],
            "sc_exit": r(hazard.sc_exit, 6),
            "vsc_exit": r(hazard.vsc_exit, 6),
        },
    }


# ----------------------------------------------------------------------------- replay


def replay(lake: Lake, key: RaceKey, params: dict[str, Any]) -> dict[str, Any]:
    row = fb.race_row(lake, key.season, key.round)
    n = int(row["total_laps"])
    laps = race_laps(lake, key)
    priors = build_priors(lake, key)
    model = get_lap_model("M1", conformal=False)
    post = fb.posterior(lake, key)
    hazard = get_hazard_model("M3", lake, key).hazard(key, n, fb.street_circuit(lake, key))
    slowdown = np.array(params["slowdown_s"], dtype=float)
    pit_loss = np.array(params["pit_loss_s"], dtype=float)

    wear: list[dict[str, Any]] = []
    policies: dict[int, Any] = {}
    for k in range(1, n):
        train = training_laps(laps, k)
        fitted = model.fit(train[train["is_clean"].astype(bool)], priors)
        st = fitted.state  # type: ignore[attr-defined]
        m = np.asarray(st.shared_mean, dtype=float)
        sd = np.sqrt(np.diag(st.shared_cov()))
        wear.append(
            {
                "lap": k,
                "beta": {
                    c: [r(m[IDX[f"beta_{c}"]]), r(sd[IDX[f"beta_{c}"]])] for c in DRY_COMPOUNDS
                },
            }
        )
        if k % ROUND_DP == 0 or k == 1:
            prob = fb.make_problem(
                m,
                level=float(params["level_s"]),
                n_laps=n,
                start=0,
                hazard=hazard,
                slowdown=slowdown,
                pit_loss=pit_loss,
                post=post,
            )
            policies[k] = solve(prob).policy
    drivers = []
    stints = lake["stints"]
    stints = stints[
        (stints["season"] == key.season)
        & (stints["round"] == key.round)
        & (stints["session_type"] == "Race")
    ]
    for d, grp in laps.groupby("driver"):
        g = grp.sort_values("lap")
        advice = []
        used = 0
        by_lap = {int(x.lap): x for x in tuples_of(g)}
        for k in range(1, n):
            x = by_lap.get(k)
            nxt = by_lap.get(k + 1)
            if x is None or nxt is None or x.compound not in DRY_COMPOUNDS:
                continue
            c = DRY_COMPOUNDS.index(str(x.compound))
            used |= 1 << c
            pol = policies[max(j for j in policies if j <= k)]
            age = (
                int(min(max(float(x.tyre_age), 0.0), pol.shape[2] - 1))
                if pd.notna(x.tyre_age)
                else 0
            )
            green = int(pol[k, c, age, used, TrackState.GREEN])
            sc = int(pol[k, c, age, used, TrackState.SC])
            advice.append(
                {
                    "lap": k,
                    "green": "stay" if green < 0 else DRY_COMPOUNDS[green],
                    "sc": "stay" if sc < 0 else DRY_COMPOUNDS[sc],
                }
            )
        ds = stints[stints["driver"] == d].sort_values("stint")
        drivers.append(
            {
                "driver": str(d),
                "stints": [
                    {
                        "compound": str(s.compound),
                        "start_lap": int(s.start_lap),
                        "end_lap": int(s.end_lap),
                    }
                    for s in tuples_of(ds)
                ],
                "advice": advice,
            }
        )
    neut = lake["neutralizations"]
    neut = neut[
        (neut["season"] == key.season)
        & (neut["round"] == key.round)
        & (neut["session_type"] == "Race")
    ]
    return {
        "season": key.season,
        "round": key.round,
        "circuit_key": key.circuit_key,
        "circuit_name": str(row["circuit_name"]),
        "event_name": str(row["event_name"]),
        "total_laps": n,
        "neutralizations": [
            {"type": str(x.type), "start_lap": int(x.start_lap), "end_lap": int(x.end_lap)}
            for x in tuples_of(neut)
        ],
        "wear": wear,
        "drivers": drivers,
    }


def write(lake: Lake, root: Path, out_root: Path) -> list[Path]:
    out = out_root / "site-data"
    (out / "races").mkdir(parents=True, exist_ok=True)
    (out / "params").mkdir(parents=True, exist_ok=True)
    paths = []
    p = out / "summary.json"
    p.write_text(fb.dump_json(summary(root)))
    paths.append(p)
    p = out / "deg.json"
    p.write_text(fb.dump_json(degradation(lake)))
    paths.append(p)
    p = out / "gallery.json"
    p.write_text(fb.dump_json(gallery(root)))
    paths.append(p)
    index = []
    for key in replay_races(lake):
        params = sandbox_params(lake, key)
        stem = f"{key.season}-{key.round}"
        p = out / "params" / f"{stem}.json"
        p.write_text(fb.dump_json(params))
        paths.append(p)
        rp = replay(lake, key, params)
        p = out / "races" / f"{stem}.json"
        p.write_text(fb.dump_json(rp))
        paths.append(p)
        index.append(
            {
                "id": stem,
                "event_name": rp["event_name"],
                "season": key.season,
                "round": key.round,
                "total_laps": rp["total_laps"],
            }
        )
    p = out / "races" / "index.json"
    p.write_text(fb.dump_json({"races": index}))
    paths.append(p)
    return paths
