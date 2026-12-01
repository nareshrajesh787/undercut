"""Gaussian linear lap-time model with exact conjugate updates (SPEC §6.1).

lap = mu_d + delta_c + (beta_c + b_{k,c}) * a + kappa_c * max(0, a - knee_c)^2
      + phi * t + gamma * (track_temp - ref) + eps,     eps ~ N(0, sigma^2)

The shared terms (delta, beta, phi, gamma), the driver paces mu_d and the team wear
deviations b_{k,c} form one Gaussian posterior kept as a precision matrix and a
precision-weighted mean (``prec``, ``eta``). Observing laps adds ``X'X / sigma^2`` and
``X'y / sigma^2``, so any sequence of updates equals the batch fit (a tested property).
Traffic (M4) and the cliff terms are fixed offsets; cliff terms default to zero.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from undercut.types import DRY_COMPOUNDS, FloatArray, Priors

SHARED_NAMES: tuple[str, ...] = (
    "delta_MEDIUM",
    "delta_HARD",
    "beta_SOFT",
    "beta_MEDIUM",
    "beta_HARD",
    "phi",
    "gamma",
)
N_SHARED = len(SHARED_NAMES)
IDX = {n: i for i, n in enumerate(SHARED_NAMES)}
PHI_MEAN = -0.055
PHI_SD = 0.005
MU_SD_S = 50.0
TEAM_SD_S_PER_LAP = 0.015
DEFAULT_SIGMA_S = 0.6
SIGMA_PRIOR_LAPS = 300.0

DEFAULT_MEAN: FloatArray = np.array([0.3, 0.6, 0.05, 0.05, 0.05, PHI_MEAN, 0.0])
DEFAULT_SD: FloatArray = np.array([0.4, 0.5, 0.05, 0.05, 0.05, PHI_SD, 0.1])


@dataclass(frozen=True)
class ModelPriors(Priors):
    """``Priors`` plus what a fit needs to know about its race.

    ``calibration`` maps a cutoff fraction to split-conformal width multipliers
    ``(scale_50, scale_80)`` learned from earlier races only. ``total_laps`` lets a fit work
    out which cutoff fraction its training laps correspond to.
    """

    total_laps: int | None = None
    calibration: Mapping[float, tuple[float, float]] = field(default_factory=dict)


def default_priors() -> ModelPriors:
    return ModelPriors(
        names=SHARED_NAMES,
        mean=DEFAULT_MEAN.copy(),
        cov=np.diag(DEFAULT_SD**2),
        sigma_s=DEFAULT_SIGMA_S,
        source_races=frozenset(),
    )


def _cliff(rows: pd.DataFrame, kappa: Mapping[str, float], knee: Mapping[str, float]) -> FloatArray:
    out = np.zeros(len(rows))
    if not kappa:
        return out
    age = rows["tyre_age"].to_numpy(dtype=float)
    comp = rows["compound"].to_numpy(dtype=object)
    for c, k in kappa.items():
        m = comp == c
        out[m] = k * np.maximum(0.0, age[m] - knee.get(c, 0.0)) ** 2
    return out


def shared_design(rows: pd.DataFrame, ref_temp_c: float) -> tuple[FloatArray, np.ndarray]:
    """Design block for (delta, beta, phi, gamma); second return is the row validity mask."""
    n = len(rows)
    x = np.zeros((n, N_SHARED))
    comp = rows["compound"].to_numpy(dtype=object)
    age = rows["tyre_age"].to_numpy(dtype=float)
    lap = rows["lap"].to_numpy(dtype=float)
    temp = (
        rows["track_temp_c"].to_numpy(dtype=float) if "track_temp_c" in rows else np.full(n, np.nan)
    )
    temp = np.where(np.isnan(temp), ref_temp_c, temp)
    for c in DRY_COMPOUNDS:
        m = comp == c
        if c != "SOFT":
            x[m, IDX[f"delta_{c}"]] = 1.0
        x[m, IDX[f"beta_{c}"]] = age[m]
    x[:, IDX["phi"]] = lap
    x[:, IDX["gamma"]] = temp - ref_temp_c
    valid = np.isin(comp, DRY_COMPOUNDS) & np.isfinite(age) & np.isfinite(lap)
    return x, valid


def prior_precision(priors: Priors) -> FloatArray:
    cov = np.asarray(priors.cov, dtype=float)
    return np.asarray(np.linalg.inv(cov + 1e-12 * np.eye(len(cov))), dtype=float)


class LapState:
    """Posterior over the free parameters, ordered ``[shared (if free)] + rest``.

    ``rest`` holds ``mu|<driver>`` and (when teams are enabled) ``b|<team>|<compound>``.
    """

    def __init__(
        self,
        *,
        rest_names: tuple[str, ...],
        prec: FloatArray,
        eta: FloatArray,
        free_shared: bool,
        with_teams: bool,
        prior_mean: FloatArray,
        mu0_s: float,
        ref_temp_c: float,
        sigma_s: float,
        team_of: Mapping[str, str],
        kappa_s: Mapping[str, float],
        knee_laps: Mapping[str, float],
        n_obs: int,
    ) -> None:
        self.rest_names = rest_names
        self.prec = prec
        self.eta = eta
        self.free_shared = free_shared
        self.with_teams = with_teams
        self.prior_mean = prior_mean
        self.mu0_s = mu0_s
        self.ref_temp_c = ref_temp_c
        self.sigma_s = sigma_s
        self.team_of = dict(team_of)
        self.kappa_s = dict(kappa_s)
        self.knee_laps = dict(knee_laps)
        self.n_obs = n_obs
        self.rest_index = {n: i for i, n in enumerate(rest_names)}
        self.mean: FloatArray = np.asarray(np.linalg.solve(prec, eta), dtype=float)
        self._cov: FloatArray | None = None

    @property
    def n_shared_free(self) -> int:
        return N_SHARED if self.free_shared else 0

    @property
    def cov(self) -> FloatArray:
        if self._cov is None:
            self._cov = np.asarray(np.linalg.inv(self.prec), dtype=float)
        return self._cov

    @property
    def shared_mean(self) -> FloatArray:
        return self.mean[:N_SHARED] if self.free_shared else self.prior_mean

    def shared_cov(self) -> FloatArray:
        return self.cov[:N_SHARED, :N_SHARED]

    # ------------------------------------------------------------------ encoding

    def _rest_design(self, rows: pd.DataFrame, x_age: FloatArray) -> tuple[FloatArray, np.ndarray]:
        n = len(rows)
        q = len(self.rest_names)
        x = np.zeros((n, q))
        drivers = rows["driver"].to_numpy(dtype=object)
        valid = np.zeros(n, dtype=bool)
        mu_cols = np.array([self.rest_index.get(f"mu|{d}", -1) for d in drivers], dtype=int)
        has = mu_cols >= 0
        x[np.flatnonzero(has), mu_cols[has]] = 1.0
        valid |= has
        if self.with_teams:
            comp = rows["compound"].to_numpy(dtype=object)
            for i in np.flatnonzero(has):
                team = self.team_of.get(str(drivers[i]))
                col = self.rest_index.get(f"b|{team}|{comp[i]}", -1)
                if col >= 0:
                    x[i, col] = x_age[i]
        return x, valid

    def encode(self, rows: pd.DataFrame) -> tuple[FloatArray, FloatArray, np.ndarray]:
        """Return ``(X, offset_s, valid)`` for the free parameters, fixed offsets and validity."""
        xs, v1 = shared_design(rows, self.ref_temp_c)
        age = rows["tyre_age"].to_numpy(dtype=float)
        xr, v2 = self._rest_design(rows, age)
        offset = self.mu0_s + _cliff(rows, self.kappa_s, self.knee_laps)
        if self.free_shared:
            x = np.hstack([xs, xr])
        else:
            x = xr
            offset = offset + xs @ self.prior_mean
        return x, offset, v1 & v2

    # ------------------------------------------------------------------ inference

    def extended(self, rows: pd.DataFrame) -> LapState:
        """Add parameters for drivers (and team x compound pairs) first seen in ``rows``."""
        team_of = dict(self.team_of)
        if "team" in rows:
            for d, t in zip(rows["driver"], rows["team"], strict=True):
                if pd.notna(t):
                    team_of.setdefault(str(d), str(t))
        new: list[str] = []
        for d in sorted({str(d) for d in rows["driver"]}):
            if f"mu|{d}" not in self.rest_index:
                new.append(f"mu|{d}")
        if self.with_teams:
            pairs = {
                (team_of[str(d)], str(c))
                for d, c in zip(rows["driver"], rows["compound"], strict=True)
                if str(d) in team_of
            }
            for t, c in sorted(pairs):
                if f"b|{t}|{c}" not in self.rest_index:
                    new.append(f"b|{t}|{c}")
        if not new:
            out = self._copy()
            out.team_of = team_of
            return out
        add = np.array(
            [1.0 / MU_SD_S**2 if n.startswith("mu|") else 1.0 / TEAM_SD_S_PER_LAP**2 for n in new]
        )
        k = len(self.prec)
        prec = np.zeros((k + len(new), k + len(new)))
        prec[:k, :k] = self.prec
        prec[k:, k:] = np.diag(add)
        eta = np.concatenate([self.eta, np.zeros(len(new))])
        return LapState(
            rest_names=(*self.rest_names, *new),
            prec=prec,
            eta=eta,
            free_shared=self.free_shared,
            with_teams=self.with_teams,
            prior_mean=self.prior_mean,
            mu0_s=self.mu0_s,
            ref_temp_c=self.ref_temp_c,
            sigma_s=self.sigma_s,
            team_of=team_of,
            kappa_s=self.kappa_s,
            knee_laps=self.knee_laps,
            n_obs=self.n_obs,
        )

    def _copy(self, *, sigma_s: float | None = None) -> LapState:
        return LapState(
            rest_names=self.rest_names,
            prec=self.prec,
            eta=self.eta,
            free_shared=self.free_shared,
            with_teams=self.with_teams,
            prior_mean=self.prior_mean,
            mu0_s=self.mu0_s,
            ref_temp_c=self.ref_temp_c,
            sigma_s=self.sigma_s if sigma_s is None else sigma_s,
            team_of=self.team_of,
            kappa_s=self.kappa_s,
            knee_laps=self.knee_laps,
            n_obs=self.n_obs,
        )

    def observe(self, rows: pd.DataFrame) -> LapState:
        """Exact conjugate update with observed laps (``lap_time_s`` column required)."""
        grown = self.extended(rows)
        x, offset, valid = grown.encode(rows)
        y = rows["lap_time_s"].to_numpy(dtype=float) - offset
        ok = valid & np.isfinite(y)
        x, y = x[ok], y[ok]
        w = 1.0 / grown.sigma_s**2
        return LapState(
            rest_names=grown.rest_names,
            prec=grown.prec + w * (x.T @ x),
            eta=grown.eta + w * (x.T @ y),
            free_shared=grown.free_shared,
            with_teams=grown.with_teams,
            prior_mean=grown.prior_mean,
            mu0_s=grown.mu0_s,
            ref_temp_c=grown.ref_temp_c,
            sigma_s=grown.sigma_s,
            team_of=grown.team_of,
            kappa_s=grown.kappa_s,
            knee_laps=grown.knee_laps,
            n_obs=grown.n_obs + int(ok.sum()),
        )

    def residuals(self, rows: pd.DataFrame) -> FloatArray:
        x, offset, valid = self.encode(rows)
        pred = offset + x @ self.mean
        res = rows["lap_time_s"].to_numpy(dtype=float) - pred
        return res[valid & np.isfinite(res)]

    def predict_raw(self, rows: pd.DataFrame) -> tuple[FloatArray, FloatArray]:
        """Posterior predictive ``(mean_s, sd_s)``; NaN for rows the model cannot score."""
        x, offset, valid = self.encode(rows)
        mean = offset + x @ self.mean
        var = np.einsum("ij,jk,ik->i", x, self.cov, x) + self.sigma_s**2
        mean = np.where(valid, mean, np.nan)
        sd = np.where(valid, np.sqrt(np.maximum(var, 0.0)), np.nan)
        return mean, sd


def initial_state(
    priors: Priors,
    *,
    free_shared: bool,
    with_teams: bool,
    mu0_s: float,
    ref_temp_c: float,
    sigma_s: float,
) -> LapState:
    mean = np.asarray(priors.mean, dtype=float)
    if free_shared:
        prec = prior_precision(priors)
        eta = prec @ mean
    else:
        prec = np.zeros((0, 0))
        eta = np.zeros(0)
    return LapState(
        rest_names=(),
        prec=prec,
        eta=eta,
        free_shared=free_shared,
        with_teams=with_teams,
        prior_mean=mean,
        mu0_s=mu0_s,
        ref_temp_c=ref_temp_c,
        sigma_s=sigma_s,
        team_of={},
        kappa_s=priors.kappa_s,
        knee_laps=priors.knee_laps,
        n_obs=0,
    )


def fit_state(
    rows: pd.DataFrame,
    priors: Priors,
    *,
    free_shared: bool = True,
    with_teams: bool = True,
    mu0_s: float | None = None,
    ref_temp_c: float | None = None,
    sigma_s: float | None = None,
) -> LapState:
    """Batch fit on clean dry rows. ``sigma_s`` defaults to a blend of the prior sigma and
    the in-race residual rms (weight ``SIGMA_PRIOR_LAPS`` laps on the prior)."""
    y = rows["lap_time_s"].to_numpy(dtype=float)
    finite_y = y[np.isfinite(y)]
    mu0 = (float(finite_y.mean()) if len(finite_y) else 0.0) if mu0_s is None else mu0_s
    temp = rows["track_temp_c"].to_numpy(dtype=float) if "track_temp_c" in rows else np.array([])
    if ref_temp_c is not None:
        ref = ref_temp_c
    else:
        ref = float(temp[np.isfinite(temp)].mean()) if np.isfinite(temp).any() else 30.0
    sigma0 = priors.sigma_s if sigma_s is None else sigma_s
    state = initial_state(
        priors,
        free_shared=free_shared,
        with_teams=with_teams,
        mu0_s=mu0,
        ref_temp_c=ref,
        sigma_s=sigma0,
    ).observe(rows)
    if sigma_s is None:
        res = state.residuals(rows)
        if len(res):
            n = float(len(res))
            var = (SIGMA_PRIOR_LAPS * priors.sigma_s**2 + n * float(np.mean(res**2))) / (
                SIGMA_PRIOR_LAPS + n
            )
            base = initial_state(
                priors,
                free_shared=free_shared,
                with_teams=with_teams,
                mu0_s=mu0,
                ref_temp_c=ref,
                sigma_s=float(np.sqrt(var)),
            )
            state = base.observe(rows)
    return state
