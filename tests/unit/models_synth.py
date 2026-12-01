"""Synthetic lake for model tests: small, seeded and generated from known parameters."""

from __future__ import annotations

import numpy as np
import pandas as pd

from undercut.types import Lake, RaceKey

TRUE = {
    "delta_MEDIUM": 0.3,
    "delta_HARD": 0.6,
    "beta_SOFT": 0.06,
    "beta_MEDIUM": 0.045,
    "beta_HARD": 0.035,
    "phi": -0.055,
    "gamma": 0.02,
}
DRIVERS = [("AAA", "T1"), ("BBB", "T1"), ("CCC", "T2"), ("DDD", "T2"), ("EEE", "T3"), ("FFF", "T3")]
TOTAL_LAPS = 50
CIRCUITS = {1: 10, 2: 11, 3: 12, 4: 10}


def _race_laps(key: RaceKey, rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for i, (drv, team) in enumerate(DRIVERS):
        base = 90.0 + 0.4 * i
        pit_lap = int(rng.integers(15, 35))
        plan = [("SOFT", 1, pit_lap), ("HARD" if i % 2 else "MEDIUM", pit_lap + 1, TOTAL_LAPS)]
        for stint, (comp, start, end) in enumerate(plan, start=1):
            for lap in range(start, end + 1):
                age = lap - start + (1 if stint == 1 else 0)
                temp = 30.0 + 5.0 * np.sin(lap / 15.0)
                mean = base + TRUE["phi"] * lap + TRUE["gamma"] * (temp - 30.0)
                mean += {"SOFT": 0.0, "MEDIUM": TRUE["delta_MEDIUM"], "HARD": TRUE["delta_HARD"]}[
                    comp
                ]
                mean += TRUE["beta_" + comp] * age
                rows.append(
                    {
                        "season": key.season,
                        "round": key.round,
                        "circuit_key": key.circuit_key,
                        "session_type": "Race",
                        "driver": drv,
                        "team": team,
                        "lap": lap,
                        "lap_time_s": float(mean + rng.normal(0.0, 0.3)),
                        "compound": comp,
                        "tyre_age": age,
                        "track_temp_c": float(temp),
                        "gap_ahead_s": 5.0,
                        "pit_in": lap == pit_lap,
                        "pit_out": lap == pit_lap + 1,
                        "track_status_codes": "1",
                        "prev_track_status_codes": "1",
                        "is_clean": lap not in (1, pit_lap, pit_lap + 1),
                    }
                )
    return pd.DataFrame(rows)


def make_lake(seed: int = 1, extra_rounds: int = 0) -> tuple[Lake, list[RaceKey]]:
    rng = np.random.default_rng(seed)
    keys = [RaceKey(2024, r, CIRCUITS[r]) for r in (1, 2, 3, 4)]
    keys += [RaceKey(2025, r, CIRCUITS[(r % 4) + 1]) for r in range(1, 3 + extra_rounds)]
    laps = pd.concat([_race_laps(k, rng) for k in keys], ignore_index=True)
    sessions = pd.DataFrame(
        {
            "season": [k.season for k in keys],
            "round": [k.round for k in keys],
            "circuit_key": [k.circuit_key for k in keys],
            "session_type": "Race",
            "total_laps": TOTAL_LAPS,
            "start_utc": [pd.Timestamp(f"{k.season}-{k.round + 2:02d}-01", tz="UTC") for k in keys],
            "is_wet": False,
        }
    )
    neut = pd.DataFrame(
        [
            {
                "season": k.season,
                "round": k.round,
                "circuit_key": k.circuit_key,
                "session_type": "Race",
                "type": t,
                "start_lap": s,
                "end_lap": s + d - 1,
                "source": "x",
            }
            for j, k in enumerate(keys)
            for t, s, d in (("SC", 5 + 3 * j, 4), ("VSC", 30 - j, 2))
        ]
    )
    pits = []
    for k in keys:
        for under, med in (("GREEN", 22.0), ("SC", 80.0), ("VSC", 50.0)):
            for n in range(6):
                pits.append(
                    {
                        "season": k.season,
                        "round": k.round,
                        "circuit_key": k.circuit_key,
                        "session_type": "Race",
                        "driver": f"D{n}",
                        "lap": 10 + n,
                        "loss_s": med + float(rng.normal(0, 1.0)),
                        "under": under,
                    }
                )
    circuits = pd.DataFrame(
        [
            {
                "season": s,
                "circuit_key": c,
                "circuit_name": f"C{c}",
                "pit_loss_ref_green": 21.0,
                "pit_loss_ref_sc": 13.0,
                "pit_loss_ref_vsc": 15.0,
                "street_circuit": c == 12,
            }
            for s in (2024, 2025)
            for c in sorted(set(CIRCUITS.values()))
        ]
    )
    lake: Lake = {
        "sessions": sessions,
        "laps": laps,
        "neutralizations": neut,
        "pit_stops": pd.DataFrame(pits),
        "circuits": circuits,
        "stints": pd.DataFrame(),
    }
    return lake, keys
