"""Neutralization-hazard evaluation (SPEC §6.2 M3, §8.2): M3 versus a constant rate.

Event definition. Lap ``t`` of a race is *eligible* when ``t == 1`` or no neutralization
(SC, VSC or RED) covers lap ``t - 1``. The outcome on an eligible lap is 1 when a
neutralization of the evaluated type starts on lap ``t`` (on lap 1: is active on lap 1).
``HazardSpec.sc_entry[t - 1]`` is the model's probability for lap ``t``.
"""

from __future__ import annotations

import importlib
from typing import Any, Protocol

import numpy as np
import pandas as pd

from undercut.eval.backtest import total_laps
from undercut.eval.metrics import hazard_scores, tuples_of
from undercut.types import FloatArray, HazardModel, Lake, RaceKey

KINDS = ("SC", "VSC")


class HazardAPI(Protocol):
    def get_hazard_model(self, name: str, lake: Lake, target: RaceKey) -> HazardModel: ...


def load_hazard_api() -> HazardAPI:
    try:
        mod = importlib.import_module("undercut.models")
    except ImportError as exc:  # pragma: no cover - depends on merge order
        raise RuntimeError("undercut.models is not available") from exc
    if not hasattr(mod, "get_hazard_model"):
        raise RuntimeError("undercut.models lacks get_hazard_model")
    api: HazardAPI = mod
    return api


def race_neutralizations(lake: Lake, race: RaceKey) -> pd.DataFrame:
    n = lake["neutralizations"]
    return n[
        (n["season"] == race.season) & (n["round"] == race.round) & (n["session_type"] == "Race")
    ]


def entry_outcomes(neut: pd.DataFrame, total: int, kind: str) -> tuple[FloatArray, FloatArray]:
    """Eligible lap numbers and 0/1 outcomes for ``kind`` entries in one race."""
    covered = np.zeros(total + 2, dtype=bool)
    for r in tuples_of(neut):
        covered[int(r.start_lap) : int(r.end_lap) + 1] = True
    starts = {int(r.start_lap) for r in tuples_of(neut) if r.type == kind}
    active_lap1 = any(
        r.type == kind and int(r.start_lap) <= 1 <= int(r.end_lap) for r in tuples_of(neut)
    )
    laps: list[int] = []
    y: list[float] = []
    for t in range(1, total + 1):
        if t > 1 and covered[t - 1]:
            continue
        laps.append(t)
        y.append(float(active_lap1 if t == 1 else t in starts))
    return np.asarray(laps, dtype=float), np.asarray(y, dtype=float)


def constant_rate(lake: Lake, race: RaceKey, kind: str) -> float:
    """Pooled per-lap entry rate of ``kind`` over races that started before ``race``."""
    s = lake["sessions"]
    races = s[(s["session_type"] == "Race") & s["total_laps"].notna()]
    order = races["season"] * 100 + races["round"]
    earlier = races[order < race.season * 100 + race.round]
    events = 0.0
    eligible = 0
    for r in tuples_of(earlier):
        key = RaceKey(int(r.season), int(r.round), int(r.circuit_key))
        _, y = entry_outcomes(race_neutralizations(lake, key), int(r.total_laps), kind)
        events += float(y.sum())
        eligible += len(y)
    return events / eligible if eligible else 0.0


def _street(lake: Lake, race: RaceKey) -> bool:
    c = lake["circuits"]
    row = c[(c["season"] == race.season) & (c["circuit_key"] == race.circuit_key)]
    return bool(row["street_circuit"].iloc[0]) if len(row) else False


def evaluate_race(lake: Lake, race: RaceKey, api: HazardAPI | None = None) -> list[dict[str, Any]]:
    """Rows of reports/hazard_2026.csv for one race: type x model."""
    api = api or load_hazard_api()
    total = total_laps(lake, race)
    neut = race_neutralizations(lake, race)
    spec = api.get_hazard_model("M3", lake, race).hazard(race, total, _street(lake, race))
    rows: list[dict[str, Any]] = []
    for kind in KINDS:
        laps, y = entry_outcomes(neut, total, kind)
        idx = laps.astype(int) - 1
        m3 = (spec.sc_entry if kind == "SC" else spec.vsc_entry)[idx]
        const = np.full(len(y), constant_rate(lake, race, kind))
        for name, p in (("M3", m3), ("constant", const)):
            ll, brier = hazard_scores(np.asarray(p, dtype=float), y)
            rows.append(
                {
                    "season": race.season,
                    "round": race.round,
                    "circuit_key": race.circuit_key,
                    "type": kind,
                    "model": name,
                    "n_laps": len(y),
                    "log_loss": ll,
                    "brier": brier,
                }
            )
    return rows
