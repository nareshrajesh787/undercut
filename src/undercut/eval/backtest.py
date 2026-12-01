"""Rolling-cutoff lap-forecast backtest (SPEC §8.1).

``forecast_race`` is the single entry point that sees race data. It uses only laps of the
race with ``lap <= cutoff_lap`` (re-cleaned with ``training_laps``) plus priors built from
races that started earlier (CLAUDE.md #2). M0 is implemented here. M0b and M1 come from the
models package (``get_lap_model`` and ``build_priors``), imported lazily.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any, Literal, Protocol

import numpy as np
import pandas as pd

from undercut.types import (
    FORECAST_COLUMNS,
    LAP_MODELS,
    FittedLapModel,
    Lake,
    LapModel,
    Priors,
    RaceKey,
    cutoff_lap,
    training_laps,
)

LAKE_TABLES = ("sessions", "laps", "stints", "neutralizations", "pit_stops", "circuits")
FEATURE_COLUMNS = ["driver", "lap", "compound", "tyre_age", "track_temp_c", "gap_ahead_s"]
Z50 = 0.6744897501960817
Z80 = 1.2815515655446004
M0_SD_FLOOR_S = 0.05

#: ``default``: priors from every earlier race. ``pre2026``: from 2022-2025 only (era-shift
#: setting a). ``none``: vague shared priors, in-race updating only (era-shift setting c).
PriorMode = Literal["default", "pre2026", "none"]


class ModelsAPI(Protocol):
    """What this module needs from ``undercut.models`` (SPEC §6)."""

    def get_lap_model(self, name: str) -> LapModel: ...

    def build_priors(self, lake: Lake, target: RaceKey) -> Priors: ...


def load_lake(lake_dir: Path) -> dict[str, pd.DataFrame]:
    """Read the six lake tables written by ``make data``."""
    return {name: pd.read_parquet(lake_dir / f"{name}.parquet") for name in LAKE_TABLES}


def load_models_api() -> ModelsAPI:
    """Import the models package lazily; it may not be merged yet."""
    try:
        mod = importlib.import_module("undercut.models")
    except ImportError as exc:  # pragma: no cover - depends on merge order
        raise RuntimeError("undercut.models is not available") from exc
    for attr in ("get_lap_model", "build_priors"):
        if not hasattr(mod, attr):
            raise RuntimeError(f"undercut.models lacks {attr}")
    api: ModelsAPI = mod
    return api


def race_laps(lake: Lake, race: RaceKey) -> pd.DataFrame:
    laps = lake["laps"]
    mask = (
        (laps["season"] == race.season)
        & (laps["round"] == race.round)
        & (laps["session_type"] == "Race")
    )
    return laps.loc[mask]


def total_laps(lake: Lake, race: RaceKey) -> int:
    s = lake["sessions"]
    row = s[
        (s["season"] == race.season) & (s["round"] == race.round) & (s["session_type"] == "Race")
    ]
    return int(row["total_laps"].iloc[0])


def target_laps(laps: pd.DataFrame, last_lap: int) -> pd.DataFrame:
    """Clean laps of the race after the cutoff (the lake's ``is_clean``; SPEC §8 targets)."""
    return laps[(laps["lap"] > last_lap) & laps["is_clean"].astype(bool)]


def restrict_to_pre2026(lake: Lake, race: RaceKey) -> dict[str, pd.DataFrame]:
    """Drop every 2026 lap-derived row except the target race (era-shift setting a)."""
    out: dict[str, pd.DataFrame] = {}
    for name, df in lake.items():
        if "season" in df.columns and "round" in df.columns:
            keep = (df["season"] < 2026) | (
                (df["season"] == race.season) & (df["round"] == race.round)
            )
            out[name] = df.loc[keep]
        else:
            out[name] = df
    return out


def _normal_frame(drivers: pd.Series, laps: pd.Series, mean: Any, sd: Any) -> pd.DataFrame:
    mean_a = np.asarray(mean, dtype=float)
    sd_a = np.asarray(sd, dtype=float)
    return pd.DataFrame(
        {
            "driver": drivers.to_numpy(),
            "lap": laps.to_numpy(),
            "mean_s": mean_a,
            "sd_s": sd_a,
            "lo50_s": mean_a - Z50 * sd_a,
            "hi50_s": mean_a + Z50 * sd_a,
            "lo80_s": mean_a - Z80 * sd_a,
            "hi80_s": mean_a + Z80 * sd_a,
        }
    )


def forecast_m0(train_clean: pd.DataFrame, target: pd.DataFrame) -> pd.DataFrame:
    """M0: each driver's mean clean lap up to the cutoff, flat over the rest of the race.

    The predictive sd is the pooled within-driver sd of the training laps.
    """
    grp = train_clean.groupby("driver")["lap_time_s"]
    mean = grp.mean()
    mean_by_driver = mean.to_dict()
    resid = train_clean["lap_time_s"] - (
        train_clean["driver"].astype(object).map(mean_by_driver).astype(float)
    )
    dof = max(len(train_clean) - len(mean), 1)
    sd = max(float(np.sqrt((resid**2).sum() / dof)), M0_SD_FLOOR_S) if len(mean) else 1.0
    tgt = target[target["driver"].isin(mean.index)]
    pred = tgt["driver"].astype(object).map(mean_by_driver).astype(float)
    return _normal_frame(tgt["driver"], tgt["lap"], pred, np.full(len(tgt), sd))


PriorsCache = dict[tuple[RaceKey, str], Priors]


def forecast_race(
    lake: Lake,
    race: RaceKey,
    cutoff: float,
    model: str,
    *,
    prior_mode: PriorMode = "default",
    priors_cache: PriorsCache | None = None,
    models_api: ModelsAPI | None = None,
) -> pd.DataFrame:
    """Forecast every target lap of ``race`` after ``cutoff`` (types.RaceForecaster).

    Fits on ``training_laps(race_laps, cutoff_lap)`` filtered to clean laps, with priors
    from earlier races only. Returns ``FORECAST_COLUMNS`` (one row per driver and lap for
    drivers the model can forecast).
    """
    if model not in LAP_MODELS:
        raise ValueError(f"unknown lap model {model!r}")
    laps = race_laps(lake, race)
    last = cutoff_lap(total_laps(lake, race), cutoff)
    train = training_laps(laps, last)
    train_clean = train[train["is_clean"].astype(bool)]
    # Forecast every later lap with known features, not only the clean ones: whether a future
    # lap is clean depends on the future itself, so selecting on it would leak (CLAUDE.md #2).
    # Scoring joins to the clean targets afterwards.
    later = laps[laps["lap"] > last]
    target = later[later["tyre_age"].notna() & later["compound"].notna()]
    if train_clean.empty:  # e.g. a wet start: nothing clean before the cutoff to forecast from
        return pd.DataFrame({c: pd.Series(dtype=float) for c in FORECAST_COLUMNS})
    if model == "M0":
        return forecast_m0(train_clean, target)

    api = models_api or load_models_api()
    priors: Priors | None = None
    if prior_mode != "none":
        key = (race, prior_mode)
        if priors_cache is not None and key in priors_cache:
            priors = priors_cache[key]
        else:
            src = restrict_to_pre2026(lake, race) if prior_mode == "pre2026" else lake
            priors = api.build_priors(src, race)
            if priors_cache is not None:
                priors_cache[key] = priors
    fitted: FittedLapModel = api.get_lap_model(model).fit(train_clean, priors)
    rows = target[FEATURE_COLUMNS].reset_index(drop=True)
    out = fitted.predict(rows)
    out = out.reset_index(drop=True)
    return out[list(FORECAST_COLUMNS)]
