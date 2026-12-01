"""M2 pit loss per circuit and track state (SPEC §6.2).

Core: a normal around a blend of the circuit's empirical median and its reference value.
The reference (``circuits.pit_loss_ref_*``) is on a different scale from the lake's
``pit_stops.loss_s`` under SC/VSC (the lake loss includes the slow lap), so the reference
is first shifted by the global gap between empirical medians and references for that state.
The blend weight on the empirical median is ``n / (n + K)``. Slow stops form a tail:
``slow_tail_p`` is the share of stops above ``median + 3 sd`` and ``slow_tail_extra_s`` the
mean amount by which those stops exceed the median. Only races before the target are used.
"""

from __future__ import annotations

import numpy as np

from undercut.models._index import as_int, earlier_races
from undercut.types import Lake, PitLossDist, RaceKey, TrackState

K_BLEND = 8.0
MAD_TO_SD = 1.4826
TAIL_SDS = 3.0
MIN_SD_S = 0.3
_REF_COLUMN = {
    TrackState.GREEN: "pit_loss_ref_green",
    TrackState.SC: "pit_loss_ref_sc",
    TrackState.VSC: "pit_loss_ref_vsc",
}


def _robust_sd(x: np.ndarray) -> float:
    if len(x) < 3:
        return float("nan")
    return max(float(np.median(np.abs(x - np.median(x)))) * MAD_TO_SD, MIN_SD_S)


class PitLossM2:
    def __init__(self, lake: Lake, target: RaceKey) -> None:
        prior = earlier_races(lake, target, dry_only=False)
        stops = lake["pit_stops"]
        stops = stops[stops["session_type"] == "Race"].merge(
            prior[["season", "round"]], on=["season", "round"]
        )
        circuits = lake["circuits"]
        circuits = circuits[circuits["season"] <= target.season].sort_values("season")
        ref = circuits.drop_duplicates("circuit_key", keep="last").set_index("circuit_key")
        self.ref = ref
        self.stops = stops
        self.global_median: dict[TrackState, float] = {}
        self.global_sd: dict[TrackState, float] = {}
        self.tail_p: dict[TrackState, float] = {}
        self.tail_extra: dict[TrackState, float] = {}
        self.offset: dict[TrackState, float] = {}
        defaults = {TrackState.GREEN: 22.0, TrackState.SC: 14.0, TrackState.VSC: 15.0}
        for s in TrackState:
            x = stops.loc[stops["under"] == s.name, "loss_s"].to_numpy(dtype=float)
            col = _REF_COLUMN[s]
            has_ref = col in ref and bool(ref[col].notna().any())
            ref_med = float(ref[col].median()) if has_ref else float("nan")
            if len(x) >= 5:
                med = float(np.median(x))
                sd = _robust_sd(x)
                thresh = med + TAIL_SDS * sd
                tail = x[x > thresh]
                self.global_median[s] = med
                self.global_sd[s] = sd
                self.tail_p[s] = float(len(tail) / len(x))
                self.tail_extra[s] = float(np.mean(tail - med)) if len(tail) else 2.0 * sd
                self.offset[s] = med - ref_med if np.isfinite(ref_med) else 0.0
            else:
                fallback = ref_med if np.isfinite(ref_med) else defaults[s]
                self.global_median[s] = fallback
                self.global_sd[s] = 1.5 if s is TrackState.GREEN else 8.0
                self.tail_p[s] = 0.02
                self.tail_extra[s] = 2.0 * self.global_sd[s]
                self.offset[s] = 0.0
        self._ref_values: dict[TrackState, dict[int, float]] = {
            s: {as_int(k): float(v) for k, v in ref[_REF_COLUMN[s]].dropna().items()}
            for s in TrackState
            if _REF_COLUMN[s] in ref
        }
        self._by_circuit = {
            (as_int(ck), str(u)): g["loss_s"].to_numpy(dtype=float)
            for (ck, u), g in stops.groupby(["circuit_key", "under"])
        }

    def predict(self, circuit_key: int, state: TrackState) -> PitLossDist:
        x = self._by_circuit.get((circuit_key, state.name), np.array([]))
        ref_val = self._ref_values[state].get(circuit_key, float("nan"))
        prior_center = (
            ref_val + self.offset[state] if np.isfinite(ref_val) else self.global_median[state]
        )
        n = len(x)
        w = n / (n + K_BLEND)
        median = w * float(np.median(x)) + (1.0 - w) * prior_center if n else prior_center
        sd_c = _robust_sd(x)
        sd_g = self.global_sd[state]
        sd = (
            sd_g
            if not np.isfinite(sd_c)
            else float(np.sqrt((n * sd_c**2 + K_BLEND * sd_g**2) / (n + K_BLEND)))
        )
        return PitLossDist(
            median_s=float(median),
            sd_s=float(max(sd, MIN_SD_S)),
            slow_tail_p=self.tail_p[state],
            slow_tail_extra_s=self.tail_extra[state],
        )
