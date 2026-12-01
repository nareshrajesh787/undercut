"""Lap-time models M0, M0b and M1 behind the ``LapModel`` protocol (SPEC §6.1-§6.2).

* M0: driver's mean clean lap up to the cutoff (the floor).
* M0b: M1 structure with the shared terms fixed at the prior mean; only mu_d is fit.
* M1: Bayesian linear model, shared terms and mu_d and team wear deviations updated exactly.

Rows for drivers (or compounds) the model has no basis for come back as NaN, so every model
forecasts the same drivers. Predictive intervals are normal around ``mean_s``; M1 and M0b
widths are multiplied by split-conformal factors from ``ModelPriors.calibration`` (earlier
races only) and also report the uncalibrated 80% interval as ``lo80_raw_s``/``hi80_raw_s``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from undercut.models._index import dry_clean
from undercut.models.core import (
    LapState,
    ModelPriors,
    default_priors,
    fit_state,
)
from undercut.types import CUTOFFS, FORECAST_COLUMNS, FittedLapModel, FloatArray, Priors

Z50 = 0.6744897501960817
Z80 = 1.2815515655446004
RAW_COLUMNS = ("lo80_raw_s", "hi80_raw_s")


def usable(laps: pd.DataFrame) -> pd.DataFrame:
    """Clean dry rows with a time and tyre age. Uses ``is_clean`` when the frame has it."""
    if "is_clean" in laps:
        return dry_clean(laps)
    out = laps.copy()
    out["is_clean"] = True
    return dry_clean(out)


def _frame(
    rows: pd.DataFrame,
    mean: FloatArray,
    sd: FloatArray,
    *,
    s50: float,
    s80: float,
    raw_sd: FloatArray | None,
) -> pd.DataFrame:
    out = pd.DataFrame(
        {
            "driver": rows["driver"].to_numpy(),
            "lap": rows["lap"].to_numpy(),
            "mean_s": mean,
            "sd_s": sd * s80,
            "lo50_s": mean - Z50 * s50 * sd,
            "hi50_s": mean + Z50 * s50 * sd,
            "lo80_s": mean - Z80 * s80 * sd,
            "hi80_s": mean + Z80 * s80 * sd,
        },
        index=rows.index,
    )
    assert tuple(out.columns) == FORECAST_COLUMNS
    if raw_sd is not None:
        out["lo80_raw_s"] = mean - Z80 * raw_sd
        out["hi80_raw_s"] = mean + Z80 * raw_sd
    return out


def scales_for(priors: Priors | None, train: pd.DataFrame) -> tuple[float, float]:
    """Interpolate the conformal ``(scale_50, scale_80)`` at this fit's cutoff fraction."""
    if not isinstance(priors, ModelPriors) or not priors.calibration or not priors.total_laps:
        return 1.0, 1.0
    frac = float(train["lap"].max()) / priors.total_laps
    keys = sorted(priors.calibration)
    s50 = float(np.interp(frac, keys, [priors.calibration[k][0] for k in keys]))
    s80 = float(np.interp(frac, keys, [priors.calibration[k][1] for k in keys]))
    return s50, s80


# --------------------------------------------------------------------------------- M0


class FittedM0:
    def __init__(self, n: dict[str, int], s: dict[str, float], ss: dict[str, float]) -> None:
        self.n, self.s, self.ss = n, s, ss

    def _sd(self) -> float:
        n = sum(self.n.values())
        dof = n - len(self.n)
        if dof <= 0:
            return float("nan")
        sse = sum(self.ss[d] - self.s[d] ** 2 / self.n[d] for d in self.n)
        return float(np.sqrt(max(sse, 0.0) / dof))

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        means = {d: self.s[d] / self.n[d] for d in self.n}
        mean: FloatArray = np.asarray(
            rows["driver"].map(means).to_numpy(dtype=float), dtype=np.float64
        )
        sd = np.full(len(rows), self._sd())
        return _frame(
            rows, mean, np.where(np.isnan(mean), np.nan, sd), s50=1.0, s80=1.0, raw_sd=None
        )

    def update(self, laps: pd.DataFrame) -> FittedLapModel:
        n, s, ss = dict(self.n), dict(self.s), dict(self.ss)
        for d, g in usable(laps).groupby("driver"):
            y = g["lap_time_s"].to_numpy(dtype=float)
            n[str(d)] = n.get(str(d), 0) + len(y)
            s[str(d)] = s.get(str(d), 0.0) + float(y.sum())
            ss[str(d)] = ss.get(str(d), 0.0) + float((y**2).sum())
        return FittedM0(n, s, ss)


class M0:
    name = "M0"

    def fit(self, train: pd.DataFrame, priors: Priors | None) -> FittedLapModel:
        return FittedM0({}, {}, {}).update(train)


# ------------------------------------------------------------------------------ M0b/M1


class FittedBayes:
    def __init__(self, state: LapState, s50: float, s80: float) -> None:
        self.state, self.s50, self.s80 = state, s50, s80

    @property
    def shared_mean(self) -> FloatArray:
        return self.state.shared_mean

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        mean, sd = self.state.predict_raw(rows)
        return _frame(rows, mean, sd, s50=self.s50, s80=self.s80, raw_sd=sd)

    def update(self, laps: pd.DataFrame) -> FittedLapModel:
        return FittedBayes(self.state.observe(usable(laps)), self.s50, self.s80)


class BayesLapModel:
    """M1 (``free_shared=True``) or M0b (``False``). Keyword overrides pin the data-derived
    constants (``mu0_s``, ``ref_temp_c``, ``sigma_s``) so batch and sequential fits agree."""

    def __init__(
        self,
        name: str,
        *,
        free_shared: bool,
        conformal: bool = True,
        mu0_s: float | None = None,
        ref_temp_c: float | None = None,
        sigma_s: float | None = None,
    ) -> None:
        self.name = name
        self.free_shared = free_shared
        self.conformal = conformal
        self.mu0_s = mu0_s
        self.ref_temp_c = ref_temp_c
        self.sigma_s = sigma_s

    def fit(self, train: pd.DataFrame, priors: Priors | None) -> FittedLapModel:
        pri = priors if priors is not None else default_priors()
        state = fit_state(
            usable(train),
            pri,
            free_shared=self.free_shared,
            with_teams=self.free_shared,
            mu0_s=self.mu0_s,
            ref_temp_c=self.ref_temp_c,
            sigma_s=self.sigma_s,
        )
        s50, s80 = scales_for(priors, train) if self.conformal else (1.0, 1.0)
        return FittedBayes(state, s50, s80)


__all__ = ["CUTOFFS", "M0", "BayesLapModel", "FittedBayes", "FittedM0", "scales_for", "usable"]
