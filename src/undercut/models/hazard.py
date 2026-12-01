"""M3 neutralization hazard and the constant-rate baseline (SPEC §6.2).

Discrete-time hazard per lap, separately for SC and VSC:

    h(lap) = lap-1 spike                                   (lap 1)
           = early-phase rate x circuit factor             (laps 2..early_end)
           = base rate x circuit factor                    (later laps)

The circuit factor is a partially pooled ratio (circuit -> street/non-street group -> global)
on ``circuit_key``. Exit rates are geometric: ``1 / mean duration`` in laps. Everything is
estimated from races that started before the target; races of the target's own season are
up-weighted so an unusual season (2026 VSC rate) is picked up as it unfolds.

``neutralization_outcomes`` defines the scoring unit shared with the evaluation: lap ``l`` is
*at risk* for a type when lap ``l - 1`` was green (any SC/VSC/red interval covers a lap
otherwise), and the outcome is whether an interval of that type starts on lap ``l``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from undercut.models._index import as_int, earlier_races
from undercut.types import FloatArray, HazardSpec, Lake, RaceKey

TYPES = ("SC", "VSC")
SAME_SEASON_WEIGHT = 8.0
EARLY_FRACTION = 0.1
POOL_CIRCUIT_LAPS = 2000.0
POOL_GROUP_LAPS = 1500.0
POOL_EARLY_LAPS = 200.0
LAP1_PSEUDO = (0.5, 3.5)  # Beta prior pseudo-counts (events, non-events) for the lap-1 spike
MAX_ENTRY = 0.3
LAP1_DECAY = 0.5  # per season of age, on the lap-1 spike only (first-lap incident rates shift)


def neutralization_outcomes(lake: Lake, race: RaceKey, total_laps: int) -> pd.DataFrame:
    """One row per lap 1..N: ``at_risk_sc/vsc`` and ``sc_start/vsc_start`` (see module doc)."""
    neut = lake["neutralizations"]
    mine = neut[
        (neut["season"] == race.season)
        & (neut["round"] == race.round)
        & (neut["session_type"] == "Race")
    ]
    covered = np.zeros(total_laps + 2, dtype=bool)
    for r in mine.itertuples():
        covered[max(as_int(r.start_lap), 1) : min(as_int(r.end_lap), total_laps) + 1] = True
    laps = np.arange(1, total_laps + 1)
    at_risk = np.ones(total_laps, dtype=bool)
    at_risk[1:] = ~covered[1:total_laps]
    out = pd.DataFrame({"lap": laps, "at_risk_sc": at_risk, "at_risk_vsc": at_risk})
    for t in TYPES:
        starts = set(mine.loc[mine["type"] == t, "start_lap"].astype(int))
        out[f"{t.lower()}_start"] = [int(lap in starts and at_risk[lap - 1]) for lap in laps]
    return out


@dataclass
class _Stats:
    """Weighted exposures/events for one type."""

    lap1_events: float = 0.0
    lap1_races: float = 0.0
    early_events: float = 0.0
    early_laps: float = 0.0
    rest_events: float = 0.0
    rest_laps: float = 0.0
    dur_sum: float = 0.0
    dur_n: float = 0.0
    circuit: dict[int, tuple[float, float]] | None = None  # circuit_key -> (events, laps)
    group: dict[bool, tuple[float, float]] | None = None


def _collect(
    lake: Lake,
    target: RaceKey,
    same_season_weight: float = SAME_SEASON_WEIGHT,
    lap1_decay: float = LAP1_DECAY,
) -> tuple[dict[str, _Stats], dict[str, dict[int, tuple[float, float]]], dict[int, bool]]:
    prior = earlier_races(lake, target, dry_only=False)
    street = lake["circuits"].drop_duplicates("circuit_key", keep="last")
    street_of = dict(zip(street["circuit_key"].astype(int), street["street_circuit"], strict=True))
    stats = {t: _Stats() for t in TYPES}
    per_circuit: dict[str, dict[int, tuple[float, float]]] = {t: {} for t in TYPES}
    neut = lake["neutralizations"]
    neut = neut[neut["session_type"] == "Race"]
    by_race = {k: g for k, g in neut.groupby(["season", "round"])}
    for r in prior.itertuples():
        total = as_int(r.total_laps)
        key = RaceKey(as_int(r.season), as_int(r.round), as_int(r.circuit_key))
        w = same_season_weight if key.season == target.season else 1.0
        out = neutralization_outcomes(lake, key, total)
        early_end = max(3, math.ceil(EARLY_FRACTION * total))
        lap = out["lap"].to_numpy()
        for t in TYPES:
            s = stats[t]
            risk = out[f"at_risk_{t.lower()}"].to_numpy()
            ev = out[f"{t.lower()}_start"].to_numpy()
            w1 = w * lap1_decay ** (target.season - key.season)
            s.lap1_events += w1 * float(ev[0])
            s.lap1_races += w1
            early = (lap >= 2) & (lap <= early_end) & risk
            rest = (lap > early_end) & risk
            s.early_events += w * float(ev[early].sum())
            s.early_laps += w * float(early.sum())
            e_rest, x_rest = float(ev[rest].sum()), float(rest.sum())
            s.rest_events += w * e_rest
            s.rest_laps += w * x_rest
            ce, cx = per_circuit[t].get(key.circuit_key, (0.0, 0.0))
            per_circuit[t][key.circuit_key] = (ce + w * e_rest, cx + w * x_rest)
            g = by_race.get((key.season, key.round))
            if g is not None:
                d = g[g["type"] == t]
                dur = (d["end_lap"] - d["start_lap"] + 1).to_numpy(dtype=float)
                s.dur_sum += w * float(dur.sum())
                s.dur_n += w * len(dur)
    return stats, per_circuit, {int(k): bool(v) for k, v in street_of.items()}


def _exit(s: _Stats, default: float) -> float:
    if s.dur_n <= 0:
        return default
    return float(min(1.0, max(0.05, (s.dur_n + 1.0) / (s.dur_sum + 1.0 / default))))


class ConstantHazard:
    """Baseline: one per-lap entry rate per type over every at-risk lap, lap 1 included.

    ``season_weight=1`` (registry name ``"constant"``) pools all earlier races equally. The
    stricter ``"constant_recent"`` gives the target's own season M3's weight, so M3 has to win
    on structure alone; both are reported (docs/decisions.md).
    """

    def __init__(self, lake: Lake, target: RaceKey, season_weight: float = 1.0) -> None:
        stats, _, _ = _collect(lake, target, season_weight, 1.0)
        self.rate: dict[str, float] = {}
        self.exit: dict[str, float] = {}
        for t in TYPES:
            s = stats[t]
            events = s.lap1_events + s.early_events + s.rest_events
            laps = s.lap1_races + s.early_laps + s.rest_laps
            self.rate[t] = (events + 0.5) / (laps + 50.0)
            self.exit[t] = _exit(s, 0.3 if t == "SC" else 0.5)

    def hazard(self, race: RaceKey, total_laps: int, street_circuit: bool) -> HazardSpec:
        return HazardSpec(
            np.full(total_laps, self.rate["SC"]),
            np.full(total_laps, self.rate["VSC"]),
            self.exit["SC"],
            self.exit["VSC"],
        )


class M3Hazard:
    def __init__(self, lake: Lake, target: RaceKey) -> None:
        stats, per_circuit, street_of = _collect(lake, target)
        self.stats = stats
        self.per_circuit = per_circuit
        self.street_of = street_of
        self.exit = {t: _exit(stats[t], 0.3 if t == "SC" else 0.5) for t in TYPES}

    def _rates(self, t: str, circuit_key: int, street: bool) -> tuple[float, float, float]:
        """(lap-1 probability, early-phase rate, later-phase rate) for one type."""
        s = self.stats[t]
        a, b = LAP1_PSEUDO
        p1 = (s.lap1_events + a) / (s.lap1_races + a + b)
        glob = (s.rest_events + 0.5) / (s.rest_laps + 100.0)
        gs = [
            (e, x)
            for ck, (e, x) in self.per_circuit[t].items()
            if self.street_of.get(ck, False) == street
        ]
        ge, gx = (sum(e for e, _ in gs), sum(x for _, x in gs))
        group = (ge + POOL_GROUP_LAPS * glob) / (gx + POOL_GROUP_LAPS)
        ce, cx = self.per_circuit[t].get(circuit_key, (0.0, 0.0))
        rest = (ce + POOL_CIRCUIT_LAPS * group) / (cx + POOL_CIRCUIT_LAPS)
        early_ratio = (s.early_events + POOL_EARLY_LAPS * glob) / (s.early_laps + POOL_EARLY_LAPS)
        early = early_ratio * rest / glob
        return p1, early, rest

    def hazard(self, race: RaceKey, total_laps: int, street_circuit: bool) -> HazardSpec:
        arrays: dict[str, FloatArray] = {}
        early_end = max(3, math.ceil(EARLY_FRACTION * total_laps))
        for t in TYPES:
            p1, early, rest = self._rates(t, race.circuit_key, street_circuit)
            h = np.full(total_laps, rest)
            h[1:early_end] = early
            h[0] = p1
            arrays[t] = np.minimum(h, MAX_ENTRY)
        return HazardSpec(arrays["SC"], arrays["VSC"], self.exit["SC"], self.exit["VSC"])
