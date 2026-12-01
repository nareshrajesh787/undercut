"""Metric and hazard-event definitions (SPEC §8.2; types.py evaluation contract)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from undercut.eval.hazard import entry_outcomes
from undercut.eval.metrics import gaussian_crps, hazard_scores, score_laps


def test_score_laps_rmse_and_remaining_time_medae() -> None:
    joined = pd.DataFrame(
        {
            "driver": ["A", "A", "B", "B"],
            "lap": [1, 2, 1, 2],
            "mean_s": [90.0, 90.0, 91.0, 91.0],
            "sd_s": [0.5] * 4,
            "lap_time_s": [91.0, 89.0, 91.0, 93.0],
        }
    )
    sc = score_laps(joined)
    assert sc.n_laps == 4
    assert math.isclose(sc.lap_rmse_s, math.sqrt((1 + 1 + 0 + 4) / 4))
    # driver A sums to 0, driver B to -2: median of |0|, |2| is 1
    assert math.isclose(sc.remaining_time_medae_s, 1.0)


def test_gaussian_crps_matches_known_value_at_mean() -> None:
    crps = gaussian_crps(np.array([0.0]), np.array([0.0]), np.array([1.0]))
    assert math.isclose(float(crps[0]), 2 / math.sqrt(2 * math.pi) - 1 / math.sqrt(math.pi))


def test_entry_outcomes_skip_laps_after_neutralization() -> None:
    neut = pd.DataFrame({"type": ["SC", "VSC"], "start_lap": [5, 12], "end_lap": [7, 13]})
    laps, y = entry_outcomes(neut, 20, "SC")
    # laps 6-8 follow a neutralized lap (5-7): not eligible; lap 9 is
    assert all(t not in laps for t in (6, 7, 8))
    assert 9 in laps
    assert y[list(laps).index(5)] == 1.0
    assert y.sum() == 1.0
    laps_v, y_v = entry_outcomes(neut, 20, "VSC")
    assert y_v[list(laps_v).index(12)] == 1.0


def test_hazard_scores_perfect_and_constant() -> None:
    y = np.array([0.0, 1.0, 0.0, 0.0])
    ll, brier = hazard_scores(np.array([0.25] * 4), y)
    assert math.isclose(brier, (3 * 0.0625 + 0.5625) / 4)
    assert ll > 0
