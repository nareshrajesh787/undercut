"""Entry points for the other agents (eval, strategy, export).

from undercut.models.registry import (
    build_priors, get_lap_model, get_hazard_model, get_pit_loss_model)

priors = build_priors(lake, target)               # earlier races only
fitted = get_lap_model("M1").fit(train, priors)   # name in {"M0", "M0b", "M1"}
fcst = fitted.predict(rows)                        # FORECAST_COLUMNS (+ raw 80% for M0b/M1)
hz = get_hazard_model("M3", lake, target)          # or "constant"; HazardModel protocol
pl = get_pit_loss_model(lake, target)              # PitLossModel protocol
"""

from __future__ import annotations

from undercut.models.hazard import SAME_SEASON_WEIGHT, ConstantHazard, M3Hazard
from undercut.models.lap import M0, BayesLapModel
from undercut.models.pitloss import PitLossM2
from undercut.models.priors import build_priors
from undercut.types import LAP_MODELS, HazardModel, Lake, LapModel, PitLossModel, RaceKey

HAZARD_MODELS = ("M3", "constant", "constant_recent")


def get_lap_model(
    name: str,
    *,
    conformal: bool = True,
    mu0_s: float | None = None,
    ref_temp_c: float | None = None,
    sigma_s: float | None = None,
) -> LapModel:
    """``conformal=False`` returns uncalibrated M0b/M1 intervals. The other keywords pin
    data-derived constants (tests of batch vs sequential updates)."""
    if name == "M0":
        return M0()
    if name in ("M0b", "M1"):
        return BayesLapModel(
            name,
            free_shared=name == "M1",
            conformal=conformal,
            mu0_s=mu0_s,
            ref_temp_c=ref_temp_c,
            sigma_s=sigma_s,
        )
    raise KeyError(f"unknown lap model {name!r}; choose from {LAP_MODELS}")


def get_hazard_model(name: str, lake: Lake, target: RaceKey) -> HazardModel:
    if name == "M3":
        return M3Hazard(lake, target)
    if name == "constant":
        return ConstantHazard(lake, target)
    if name == "constant_recent":
        return ConstantHazard(lake, target, season_weight=SAME_SEASON_WEIGHT)
    raise KeyError(f"unknown hazard model {name!r}; choose from {HAZARD_MODELS}")


def get_pit_loss_model(lake: Lake, target: RaceKey) -> PitLossModel:
    return PitLossM2(lake, target)


__all__ = ["build_priors", "get_hazard_model", "get_lap_model", "get_pit_loss_model"]
