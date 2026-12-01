"""Interfaces shared by models (SPEC §6), strategy (SPEC §7) and evaluation (SPEC §8).

Owner-owned: do not edit without asking (KICKOFF Phase 2). The Phase 2 gate
(`scripts/gates/phase2.py`) and the TypeScript engine (Phase 4) both depend on the exact
semantics written here, so any change needs a docs/decisions.md entry and regenerated
golden cases.

Index conventions
-----------------
Laps are 1-indexed in data and in prose (CLAUDE.md). Arrays are 0-indexed, so the value
for lap ``t`` lives at index ``t - 1``. Tyre age ``a`` is the number of laps already
completed on the tyre at the *start* of a lap (0 for a new tyre), so running one lap
takes it from ``a`` to ``a + 1``.

DP semantics (SPEC §7.1)
------------------------
Decision epochs are laps ``t = 1..N``. At the start of lap ``t`` the state is
``(c, a, m, s)``: compound index ``c``, tyre age ``a`` in ``0..a_max``, used-compound
bitmask ``m`` (bit ``k`` set once compound ``k`` has been run) and track state ``s``
(TrackState) for lap ``t``, which is observed before deciding.

* Actions: stay out (-1), or pit for compound ``k`` (allowed only for ``t >= 2``). A
  pit costs ``pit_loss_s[s]`` and fits a new tyre: ``c = k``, ``a = 0``, ``m |= 1 << k``.
* Lap cost after the action: ``lap_time_s[c, a, t - 1] + slowdown_s[s]``; then ``a += 1``.
  A lap that would take ``a`` above ``a_max`` is infeasible (infinite cost).
* Track-state transition from lap ``t`` to ``t + 1`` (``P_t``):
  GREEN -> SC with ``hazard.sc_entry[t]``, GREEN -> VSC with ``hazard.vsc_entry[t]``,
  otherwise GREEN; SC -> GREEN with ``hazard.sc_exit``, else stays SC; VSC -> GREEN with
  ``hazard.vsc_exit``, else stays VSC. There is no SC <-> VSC transition.
* Lap 1 state: GREEN with ``1 - sc_entry[0] - vsc_entry[0]``, SC with ``sc_entry[0]``,
  VSC with ``vsc_entry[0]`` (the lap-1 spike of M3 lives in index 0).
* Terminal (after lap N): cost 0 if ``popcount(m) >= min_dry_compounds``, else infinite.
* Initial state: ``c = start_compound``, ``a = start_age``, ``m = 1 << start_compound``.
* Objective: expected total race time (sum of lap costs and pit losses).

An *open-loop plan* is a fixed tuple of ``Stop``s, executed whatever the track state.
Because the track state does not depend on the driver's actions, its expected time is
``sum_t E[lap cost on lap t] + sum_stops E[pit_loss_s[s_t]]`` under the marginal state
distribution of each lap. ``open_loop_time_s`` is the minimum of that over all feasible
plans, and ``sc_option_value_s = open_loop_time_s - expected_time_s`` (always >= 0).

Evaluation contract (SPEC §8)
-----------------------------
* Cutoffs are fractions of race distance; ``cutoff_lap = floor(cutoff * total_laps)``.
* A forecast for race R at a cutoff may use: laps of R with ``lap <= cutoff_lap``, cleaned
  again with only those laps (``training_laps``), plus anything from races that started
  before R. Nothing else (CLAUDE.md #2).
* Targets are the laps of R with ``lap > cutoff_lap`` and ``is_clean`` in the lake.
* Per race and cutoff: ``lap_rmse_s`` = RMSE over target laps; ``remaining_time_medae_s`` =
  median over drivers of ``|sum(predicted) - sum(actual)|`` over that driver's target laps.
  Drivers with no forecast are left out of both.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Protocol

import numpy as np
import numpy.typing as npt
import pandas as pd

from undercut.ingest.clean import apply_cleaning

FloatArray = npt.NDArray[np.float64]
Int8Array = npt.NDArray[np.int8]

#: The lake as loaded by `make data`: table name -> frame (SPEC §5.3).
Lake = Mapping[str, pd.DataFrame]

DRY_COMPOUNDS: tuple[str, ...] = ("SOFT", "MEDIUM", "HARD")
CUTOFFS: tuple[float, ...] = (0.25, 0.5, 0.75)
LAP_MODELS: tuple[str, ...] = ("M0", "M0b", "M1")
STAY: int = -1

#: Columns every lap forecast frame carries, in this order.
FORECAST_COLUMNS: tuple[str, ...] = (
    "driver",
    "lap",
    "mean_s",
    "sd_s",
    "lo50_s",
    "hi50_s",
    "lo80_s",
    "hi80_s",
)


class TrackState(IntEnum):
    GREEN = 0
    SC = 1
    VSC = 2


@dataclass(frozen=True, order=True)
class RaceKey:
    """A race. Joins use ``circuit_key``, never the event name (CLAUDE.md #3)."""

    season: int
    round: int
    circuit_key: int


def cutoff_lap(total_laps: int, cutoff: float) -> int:
    """Last lap a forecast at ``cutoff`` may see."""
    return math.floor(cutoff * total_laps + 1e-9)


def training_laps(race_laps: pd.DataFrame, last_lap: int) -> pd.DataFrame:
    """Laps of one session up to ``last_lap``, cleaned again with only those laps.

    The lake's ``is_clean`` uses the whole-race median for the slow-outlier rule, which
    would leak later laps into training (CLAUDE.md #2).
    """
    return apply_cleaning(race_laps.loc[race_laps["lap"] <= last_lap])


# ----------------------------------------------------------------------------- models §6


@dataclass(frozen=True)
class Priors:
    """Gaussian prior over the shared linear terms of M1 (SPEC §6.1), from earlier races only.

    ``names`` labels the entries of ``mean`` and the rows/columns of ``cov``. Cliff terms
    (``kappa_s``, ``knee_laps``) and traffic offsets enter as fixed offsets.
    """

    names: tuple[str, ...]
    mean: FloatArray
    cov: FloatArray
    sigma_s: float
    source_races: frozenset[RaceKey]
    kappa_s: Mapping[str, float] = field(default_factory=dict)
    knee_laps: Mapping[str, float] = field(default_factory=dict)


class PriorBuilder(Protocol):
    def __call__(self, lake: Lake, target: RaceKey) -> Priors:
        """Build priors for ``target`` from races that started before it, and nothing else."""
        ...


class FittedLapModel(Protocol):
    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        """``rows`` has driver, lap, compound, tyre_age, track_temp_c, gap_ahead_s.
        Returns a frame with ``FORECAST_COLUMNS``, one row per input row."""
        ...

    def update(self, laps: pd.DataFrame) -> FittedLapModel:
        """Exact conjugate update with newly observed clean laps (SPEC §6.1)."""
        ...


class LapModel(Protocol):
    name: str

    def fit(self, train: pd.DataFrame, priors: Priors | None) -> FittedLapModel: ...


class RaceForecaster(Protocol):
    def __call__(self, lake: Lake, race: RaceKey, cutoff: float, model: str) -> pd.DataFrame:
        """Forecast every target lap of ``race`` (see the module docstring) with ``model``
        (one of ``LAP_MODELS``), using actual remaining stints. Returns ``FORECAST_COLUMNS``.
        Implemented as ``undercut.eval.backtest.forecast_race``."""
        ...


@dataclass(frozen=True)
class PitLossDist:
    """M2 pit-loss distribution for one circuit and track state (SPEC §6.2)."""

    median_s: float
    sd_s: float
    slow_tail_p: float
    slow_tail_extra_s: float


class PitLossModel(Protocol):
    def predict(self, circuit_key: int, state: TrackState) -> PitLossDist: ...


@dataclass(frozen=True)
class HazardSpec:
    """Per-lap neutralization entry probabilities and geometric exit rates (SPEC §6.2 M3).

    ``sc_entry[i]`` is P(SC on lap i+1 | GREEN on lap i); index 0 is the lap-1 probability.
    """

    sc_entry: FloatArray
    vsc_entry: FloatArray
    sc_exit: float
    vsc_exit: float

    @staticmethod
    def zero(total_laps: int) -> HazardSpec:
        return HazardSpec(np.zeros(total_laps), np.zeros(total_laps), 1.0, 1.0)


class HazardModel(Protocol):
    def hazard(self, race: RaceKey, total_laps: int, street_circuit: bool) -> HazardSpec: ...


# --------------------------------------------------------------------------- strategy §7


@dataclass(frozen=True, order=True)
class Stop:
    """Pit at the start of ``lap`` (>= 2) for a new tyre of compound index ``compound``."""

    lap: int
    compound: int


@dataclass(frozen=True)
class DPProblem:
    """One driver's race as a stochastic DP (semantics in the module docstring).

    ``lap_time_s`` has shape ``(len(compounds), a_max, total_laps)``: the green-flag time
    of lap ``t`` (index ``t - 1``) on compound ``c`` with tyre age ``a`` at lap start.
    ``slowdown_s`` and ``pit_loss_s`` have shape ``(3,)``, indexed by TrackState, and
    ``slowdown_s[GREEN] == 0``.
    """

    total_laps: int
    compounds: tuple[str, ...]
    a_max: int
    lap_time_s: FloatArray
    slowdown_s: FloatArray
    pit_loss_s: FloatArray
    hazard: HazardSpec
    start_compound: int
    start_age: int
    min_dry_compounds: int = 2


@dataclass(frozen=True)
class DPSolution:
    """Output of ``undercut.strategy.dp.solve(problem)`` (SPEC §7.1 outputs 1-5).

    ``value_s`` has shape ``(N + 1, C, a_max + 1, 2**C, 3)``: the expected remaining time
    from the start of lap ``t`` (index ``t - 1``) in that state, before acting; index ``N``
    is the terminal cost. ``policy`` has shape ``(N, C, a_max + 1, 2**C, 3)`` with ``STAY``
    or the compound index to pit for. ``sc_reaction`` / ``vsc_reaction`` have shape
    ``(N, a_max + 1)``: whether to pit if SC / VSC is out on lap ``t``, along the compound
    and bitmask the green-flag plan has at lap ``t``. ``stop_family_s`` maps 1, 2, 3 stops
    to the expected time of the best open-loop plan with exactly that many stops (``inf``
    if none is feasible).
    """

    expected_time_s: float
    value_s: FloatArray
    policy: Int8Array
    green_plan: tuple[Stop, ...]
    open_loop_time_s: float
    sc_option_value_s: float
    stop_family_s: Mapping[int, float]
    sc_reaction: npt.NDArray[np.bool_]
    vsc_reaction: npt.NDArray[np.bool_]


@dataclass(frozen=True)
class SimResult:
    """Output of ``undercut.strategy.sim.simulate(problem, solution, n_scenarios, seed)``:
    the closed-loop policy run on sampled track states (SPEC §7.2)."""

    times_s: FloatArray
    n_stops: npt.NDArray[np.int64]
    p10_s: float
    p50_s: float
    p90_s: float


class Solver(Protocol):
    def __call__(self, problem: DPProblem) -> DPSolution: ...


class Simulator(Protocol):
    def __call__(
        self, problem: DPProblem, solution: DPSolution, n_scenarios: int, seed: int
    ) -> SimResult: ...
