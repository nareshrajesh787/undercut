"""Leakage guards for the backtest (CLAUDE.md #2; SPEC §8.1; types.py evaluation contract)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from undercut.eval.backtest import forecast_race
from undercut.eval.metrics import conformal_scale
from undercut.ingest.clean import apply_cleaning
from undercut.types import FORECAST_COLUMNS, RaceKey, cutoff_lap, training_laps

N_LAPS = 40
DRIVERS = ("AAA", "BBB", "CCC", "DDD")
RACE = RaceKey(2025, 3, 7)


def _race_laps(
    season: int = 2025, rnd: int = 3, circuit_key: int = 7, seed: int = 0
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for i, d in enumerate(DRIVERS):
        for lap in range(1, N_LAPS + 1):
            rows.append(
                {
                    "season": season,
                    "round": rnd,
                    "circuit_key": circuit_key,
                    "session_type": "Race",
                    "driver": d,
                    "team": f"T{i // 2}",
                    "lap": lap,
                    "lap_time_s": 90.0 + 0.3 * i + 0.05 * lap + rng.normal(0, 0.2),
                    "compound": "MEDIUM",
                    "tyre_age": lap,
                    "pit_in": False,
                    "pit_out": False,
                    "track_status_codes": "1",
                    "prev_track_status_codes": "1",
                    "gap_ahead_s": 2.0,
                    "track_temp_c": 30.0,
                }
            )
    return apply_cleaning(pd.DataFrame(rows))


def _lake(laps: pd.DataFrame) -> dict[str, pd.DataFrame]:
    sessions = pd.DataFrame(
        [
            {
                "season": 2025,
                "round": 3,
                "circuit_key": 7,
                "session_type": "Race",
                "total_laps": N_LAPS,
                "is_wet": False,
            }
        ]
    )
    return {"sessions": sessions, "laps": laps}


def _perturb_future(laps: pd.DataFrame, last: int) -> pd.DataFrame:
    out = laps.copy()
    mask = out["lap"] > last
    out.loc[mask, "lap_time_s"] = out.loc[mask, "lap_time_s"] + 25.0
    out.loc[mask & (out["driver"] == "AAA"), "lap_time_s"] += 400.0  # shifts the race median
    recleaned = apply_cleaning(out)
    out["is_clean"] = recleaned["is_clean"].to_numpy()
    out["exclude_reason"] = recleaned["exclude_reason"].to_numpy()
    return out


@pytest.mark.parametrize("cutoff", [0.25, 0.5, 0.75])
def test_training_laps_leakage_only_laps_up_to_cutoff(cutoff: float) -> None:
    laps = _race_laps()
    last = cutoff_lap(N_LAPS, cutoff)
    train = training_laps(laps, last)
    assert train["lap"].max() <= last
    assert len(train) == len(DRIVERS) * last


def test_training_laps_leakage_cleaning_ignores_future_lap_times() -> None:
    laps = _race_laps()
    last = cutoff_lap(N_LAPS, 0.5)
    base = training_laps(laps, last)
    pert = training_laps(_perturb_future(laps, last), last)
    pd.testing.assert_frame_equal(base.reset_index(drop=True), pert.reset_index(drop=True))


def test_m0_forecast_leakage_future_laps_do_not_move_forecast() -> None:
    laps = _race_laps()
    last = cutoff_lap(N_LAPS, 0.5)
    base = forecast_race(_lake(laps), RACE, 0.5, "M0")
    out = forecast_race(_lake(_perturb_future(laps, last)), RACE, 0.5, "M0")
    assert list(base.columns) == list(FORECAST_COLUMNS)
    joined = base.merge(out, on=["driver", "lap"], suffixes=("", "_p"))
    assert len(joined) > 0
    for c in FORECAST_COLUMNS[2:]:
        assert np.allclose(joined[c], joined[c + "_p"], atol=1e-12)


def test_m0_forecast_leakage_targets_are_after_cutoff() -> None:
    laps = _race_laps()
    last = cutoff_lap(N_LAPS, 0.25)
    fc = forecast_race(_lake(laps), RACE, 0.25, "M0")
    assert fc["lap"].min() > last


def test_conformal_leakage_scale_uses_only_given_pool() -> None:
    pool = np.linspace(0.0, 3.0, 301)
    base = conformal_scale(pool, 0.8)
    assert base is not None
    # Appending scores from the race being scored would change the scale: the runner must not.
    assert conformal_scale(np.append(pool, 50.0), 0.8) != base
    assert conformal_scale(np.empty(0), 0.8) is None
