"""Metric definitions for lap forecasts and hazards (SPEC §8.2, types.py evaluation contract).

Pure functions: no I/O.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from undercut.types import FloatArray

_SQRT_PI = math.sqrt(math.pi)
_erf = np.frompyfunc(math.erf, 1, 1)

# Last digits of solves and matrix products change with the BLAS (on macOS, with the OS), by up
# to 8e-8 s on M1 remaining time, so 6 decimals was not byte-stable. Not fewer than 5: gate 2
# compares M0 with rtol 1e-5. The first pass makes exact ties round the same way every time.
SNAP_DECIMALS = 9
ROUND_DECIMALS = 5


def round_metric[Rounded: (float, pd.DataFrame)](x: Rounded) -> Rounded:
    """Precision of every metric written to reports/, and of scores compared with them."""
    if isinstance(x, pd.DataFrame):
        return x.round(SNAP_DECIMALS).round(ROUND_DECIMALS)
    return round(round(x, SNAP_DECIMALS), ROUND_DECIMALS)


_PROB_EPS = 1e-6


@dataclass(frozen=True)
class LapScore:
    """Per-race, per-cutoff lap-forecast score (columns of reports/lap_forecast_by_race.csv)."""

    n_laps: int
    lap_rmse_s: float
    remaining_time_medae_s: float
    crps_s: float


def join_targets(forecast: pd.DataFrame, target: pd.DataFrame) -> pd.DataFrame:
    """Inner join of forecasts and actual target laps; drivers with no forecast drop out."""
    cols = ["driver", "lap", "lap_time_s"]
    return forecast.merge(target[cols], on=["driver", "lap"], how="inner")


def _ndtr(z: FloatArray) -> FloatArray:
    return 0.5 * (1.0 + np.asarray(_erf(z / math.sqrt(2.0)), dtype=np.float64))


def gaussian_crps(y: FloatArray, mean: FloatArray, sd: FloatArray) -> FloatArray:
    """Closed-form CRPS of N(mean, sd^2) at ``y`` (seconds)."""
    sd = np.maximum(sd, 1e-9)
    z = (y - mean) / sd
    pdf = np.exp(-0.5 * z**2) / math.sqrt(2.0 * math.pi)
    return np.asarray(sd * (z * (2.0 * _ndtr(z) - 1.0) + 2.0 * pdf - 1.0 / _SQRT_PI))


def score_laps(joined: pd.DataFrame) -> LapScore:
    """RMSE over target laps; median over drivers of |sum(pred) - sum(actual)|; mean CRPS."""
    if joined.empty:
        return LapScore(0, math.nan, math.nan, math.nan)
    y = joined["lap_time_s"].to_numpy(dtype=float)
    mean = joined["mean_s"].to_numpy(dtype=float)
    err = mean - y
    per_driver = pd.Series(err).groupby(joined["driver"].to_numpy()).sum().abs()
    crps = gaussian_crps(y, mean, joined["sd_s"].to_numpy(dtype=float))
    return LapScore(
        len(err),
        float(np.sqrt(np.mean(err**2))),
        float(per_driver.median()),
        float(np.mean(crps)),
    )


def standardized_abs_residuals(joined: pd.DataFrame) -> FloatArray:
    """|y - mean| / sd per target lap: the conformal nonconformity score."""
    sd = np.maximum(joined["sd_s"].to_numpy(dtype=float), 1e-9)
    resid = joined["lap_time_s"].to_numpy(dtype=float) - joined["mean_s"].to_numpy(dtype=float)
    return np.asarray(np.abs(resid) / sd)


def conformal_scale(pool: FloatArray, level: float) -> float | None:
    """Split-conformal multiplier on sd for a central ``level`` interval; None with no pool."""
    n = len(pool)
    if n == 0:
        return None
    q = min(1.0, math.ceil((n + 1) * level) / n)
    return float(np.quantile(pool, q, method="higher"))


def covered(joined: pd.DataFrame, lo: str, hi: str) -> int:
    """Target laps inside the interval ``[joined[lo], joined[hi]]``."""
    y = joined["lap_time_s"]
    return int(((y >= joined[lo]) & (y <= joined[hi])).sum())


def covered_scaled(joined: pd.DataFrame, scale: float) -> int:
    """Target laps inside mean +/- scale * sd."""
    return int((standardized_abs_residuals(joined) <= scale).sum())


def hazard_scores(p: FloatArray, y: FloatArray) -> tuple[float, float]:
    """Mean log-loss and Brier score of event probabilities ``p`` against outcomes ``y``."""
    q = np.clip(p, _PROB_EPS, 1.0 - _PROB_EPS)
    log_loss = -np.mean(y * np.log(q) + (1.0 - y) * np.log(1.0 - q))
    return float(log_loss), float(np.mean((p - y) ** 2))


def tuples_of(df: pd.DataFrame) -> list[Any]:
    """Rows as untyped namedtuples (pandas-stubs types ``itertuples`` fields as scalars)."""
    return list(df.itertuples())
