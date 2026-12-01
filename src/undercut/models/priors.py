"""Empirical-Bayes priors for M1 from earlier races only (SPEC §6.1, CLAUDE.md #2).

``build_priors(lake, target)`` fits the shared terms race by race for every dry race that
started before ``target`` (a weak-prior version of M1), then takes a weighted mean and
covariance of the per-race estimates. Weights favour the same ``circuit_key`` and, for the
2026 era, 2026 races. phi is fixed at N(-0.055, 0.005^2) as the spec demands. The
split-conformal width factors are computed from M1's standardized residuals on earlier races
only, per cutoff fraction.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from undercut.models._index import (
    LakeIndex,
    RaceId,
    as_ids,
    as_int,
    earlier_races,
    lake_index,
    total_laps_of,
)
from undercut.models.core import (
    DEFAULT_MEAN,
    DEFAULT_SD,
    DEFAULT_SIGMA_S,
    IDX,
    N_SHARED,
    PHI_MEAN,
    PHI_SD,
    SHARED_NAMES,
    ModelPriors,
    default_priors,
    fit_state,
)
from undercut.models.lap import Z50, Z80, BayesLapModel
from undercut.types import CUTOFFS, FloatArray, Lake, RaceKey, cutoff_lap, training_laps

MIN_RACE_LAPS = 150
MIN_VALID_RACES = 3
SAME_CIRCUIT_WEIGHT = 3.0
SAME_ERA_WEIGHT = 4.0
ERA_START_SEASON = 2026
CAL_RACES = 40
CAL_MIN_LAPS = 200
FLOOR_SD: FloatArray = np.array([0.03, 0.03, 0.003, 0.003, 0.003, PHI_SD, 0.002])
VAGUE_SD: FloatArray = np.array([0.5, 0.6, 0.1, 0.1, 0.1, PHI_SD, 0.2])
_PARAMS = [i for i in range(N_SHARED) if i != IDX["phi"]]


@dataclass(frozen=True)
class RaceEstimate:
    mean: FloatArray
    sd: FloatArray
    rms_s: float
    n: int


def _vague_priors() -> ModelPriors:
    return ModelPriors(
        names=SHARED_NAMES,
        mean=DEFAULT_MEAN.copy(),
        cov=np.diag(VAGUE_SD**2),
        sigma_s=DEFAULT_SIGMA_S,
        source_races=frozenset(),
    )


def race_estimate(idx: LakeIndex, rid: RaceId) -> RaceEstimate | None:
    """Per-race estimate of the shared terms (cached on the lake index)."""
    if rid in idx.estimates:
        cached = idx.estimates[rid]
        return cached if isinstance(cached, RaceEstimate) else None
    rows = idx.race_dry_clean(rid)
    est: RaceEstimate | None = None
    if len(rows) >= MIN_RACE_LAPS:
        st = fit_state(rows, _vague_priors(), free_shared=True, with_teams=False)
        res = st.residuals(rows)
        est = RaceEstimate(
            mean=st.shared_mean.copy(),
            sd=np.sqrt(np.diag(st.shared_cov())),
            rms_s=float(np.sqrt(np.mean(res**2))),
            n=len(rows),
        )
    idx.estimates[rid] = est
    return est


def _aggregate(
    ests: list[RaceEstimate], w: FloatArray, era_factor: float
) -> tuple[FloatArray, FloatArray]:
    mean = DEFAULT_MEAN.copy()
    cov = np.diag(DEFAULT_SD**2)
    if ests:
        m = np.stack([e.mean for e in ests])
        valid = np.stack([e.sd < 0.5 * VAGUE_SD for e in ests]).astype(float)
        valid[:, IDX["phi"]] = 0.0
        wv = w[:, None] * valid
        for j in _PARAMS:
            n_eff = float(wv[:, j].sum())
            k = float((valid[:, j]).sum())
            if k < MIN_VALID_RACES:
                continue
            mean[j] = float((wv[:, j] * m[:, j]).sum() / n_eff)
        for j in _PARAMS:
            for k_ in _PARAMS:
                pw = wv[:, j] * valid[:, k_]
                if (valid[:, j] * valid[:, k_]).sum() < MIN_VALID_RACES:
                    continue
                cov[j, k_] = float(
                    (pw * (m[:, j] - mean[j]) * (m[:, k_] - mean[k_])).sum() / pw.sum()
                )
    cov[IDX["phi"], :] = 0.0
    cov[:, IDX["phi"]] = 0.0
    cov[IDX["phi"], IDX["phi"]] = PHI_SD**2
    mean[IDX["phi"]] = PHI_MEAN
    f = np.ones(N_SHARED)
    for name in ("delta_MEDIUM", "delta_HARD", "beta_SOFT", "beta_MEDIUM", "beta_HARD"):
        f[IDX[name]] = np.sqrt(era_factor)
    cov = cov * np.outer(f, f)
    cov = (cov + cov.T) / 2.0
    vals, vecs = np.linalg.eigh(cov)
    cov = (vecs * np.maximum(vals, 1e-10)) @ vecs.T
    d = np.sqrt(np.diag(cov))
    boost = np.maximum(FLOOR_SD / np.maximum(d, 1e-12), 1.0)
    cov = cov * np.outer(boost, boost)
    return mean, cov


def build_priors(lake: Lake, target: RaceKey, *, calibrate: bool = True) -> ModelPriors:
    """Priors for ``target`` from races that started before it, and nothing else."""
    idx = lake_index(lake)
    prior = earlier_races(lake, target)
    ests: list[RaceEstimate] = []
    keys: list[RaceKey] = []
    weights: list[float] = []
    for r, rid in zip(prior.itertuples(), as_ids(prior), strict=True):
        est = race_estimate(idx, rid)
        if est is None:
            continue
        w = 1.0
        if as_int(r.circuit_key) == target.circuit_key:
            w *= SAME_CIRCUIT_WEIGHT
        if target.season >= ERA_START_SEASON and as_int(r.season) >= ERA_START_SEASON:
            w *= SAME_ERA_WEIGHT
        ests.append(est)
        keys.append(RaceKey(as_int(r.season), as_int(r.round), as_int(r.circuit_key)))
        weights.append(w)
    if not ests:
        base = default_priors()
        return ModelPriors(
            names=base.names,
            mean=base.mean,
            cov=base.cov,
            sigma_s=base.sigma_s,
            source_races=frozenset(),
            total_laps=total_laps_of(lake, target),
        )
    n_era = sum(1 for k in keys if k.season >= ERA_START_SEASON)
    era = 1.0 + 1.0 / (1.0 + n_era) if target.season >= ERA_START_SEASON else 1.0
    w_arr = np.asarray(weights)
    mean, cov = _aggregate(ests, w_arr, era)
    rms = np.array([e.rms_s for e in ests])
    order = np.argsort(rms)
    cum = np.cumsum(w_arr[order])
    sigma = float(rms[order][np.searchsorted(cum, cum[-1] / 2.0)])
    pri = ModelPriors(
        names=SHARED_NAMES,
        mean=mean,
        cov=cov,
        sigma_s=sigma,
        source_races=frozenset(keys),
        total_laps=total_laps_of(lake, target),
    )
    if not calibrate:
        return pri
    return ModelPriors(
        names=pri.names,
        mean=pri.mean,
        cov=pri.cov,
        sigma_s=pri.sigma_s,
        source_races=pri.source_races,
        total_laps=pri.total_laps,
        calibration=calibration_for(lake, target),
    )


# ------------------------------------------------------------------------- calibration


def _zscores(lake: Lake, idx: LakeIndex, key: RaceKey, cutoff: float) -> FloatArray | None:
    """Standardized M1 residuals on the later laps of an earlier race (raw, uncalibrated)."""
    cache_key = ((key.season, key.round), cutoff)
    if cache_key in idx.zscores:
        got = idx.zscores[cache_key]
        return got if isinstance(got, np.ndarray) else None
    out: FloatArray | None = None
    full = idx.full.get((key.season, key.round))
    total = total_laps_of(lake, key)
    if full is not None and total:
        last = cutoff_lap(total, cutoff)
        train = training_laps(full, last)
        target = full[(full["lap"] > last) & full["is_clean"].astype(bool)]
        priors = build_priors(lake, key, calibrate=False)
        if priors.source_races and len(target):
            fitted = BayesLapModel("M1", free_shared=True, conformal=False).fit(train, priors)
            pred = fitted.predict(target)
            z = (target["lap_time_s"].to_numpy(dtype=float) - pred["mean_s"].to_numpy()) / pred[
                "sd_s"
            ].to_numpy()
            z = z[np.isfinite(z)]
            if len(z):
                out = z
    idx.zscores[cache_key] = out
    return out


def calibration_for(lake: Lake, target: RaceKey) -> dict[float, tuple[float, float]]:
    """Split-conformal width factors per cutoff fraction from the latest earlier races."""
    idx = lake_index(lake)
    prior = earlier_races(lake, target)
    keys = [
        RaceKey(as_int(r.season), as_int(r.round), as_int(r.circuit_key))
        for r in prior.itertuples()
    ]
    out: dict[float, tuple[float, float]] = {}
    for c in CUTOFFS:
        pool: list[FloatArray] = []
        for key in reversed(keys):
            if len(pool) >= CAL_RACES:
                break
            z = _zscores(lake, idx, key, c)
            if z is not None:
                pool.append(np.abs(z))
        allz = np.concatenate(pool) if pool else np.array([])
        if len(allz) < CAL_MIN_LAPS:
            continue
        s50 = float(np.quantile(allz, 0.5)) / Z50
        s80 = float(np.quantile(allz, 0.8)) / Z80
        out[c] = (float(np.clip(s50, 0.3, 4.0)), float(np.clip(s80, 0.3, 4.0)))
    return out
