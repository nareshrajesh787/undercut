"""M2 pit loss and M3 hazard (SPEC §6.2). Written first."""

from __future__ import annotations

import numpy as np
import pandas as pd
from models_synth import TOTAL_LAPS, make_lake

from undercut.models.hazard import neutralization_outcomes
from undercut.models.registry import get_hazard_model, get_pit_loss_model
from undercut.types import HazardSpec, PitLossDist, RaceKey, TrackState


def test_pit_loss_blends_empirical_and_reference():
    lake, keys = make_lake()
    m = get_pit_loss_model(lake, keys[-1])
    for s in TrackState:
        d = m.predict(10, s)
        assert isinstance(d, PitLossDist)
        assert d.sd_s > 0 and 0 <= d.slow_tail_p < 1 and d.slow_tail_extra_s >= 0
    green = m.predict(10, TrackState.GREEN).median_s
    assert 21.0 < green < 22.5  # empirical 22 vs reference 21
    assert m.predict(999, TrackState.GREEN).median_s > 0  # unseen circuit falls back


def test_leakage_pit_loss_ignores_target_and_later_races():
    lake, keys = make_lake(extra_rounds=2)
    target = keys[5]
    base = get_pit_loss_model(lake, target).predict(10, TrackState.GREEN)
    p = lake["pit_stops"].copy()
    hit = (p["season"] * 100 + p["round"]) >= target.season * 100 + target.round
    p.loc[hit, "loss_s"] += 40.0
    other = get_pit_loss_model({**lake, "pit_stops": p}, target).predict(10, TrackState.GREEN)
    assert other == base


def test_hazard_shapes_and_bounds():
    lake, keys = make_lake()
    h = get_hazard_model("M3", lake, keys[-1]).hazard(keys[-1], TOTAL_LAPS, False)
    assert isinstance(h, HazardSpec)
    assert h.sc_entry.shape == (TOTAL_LAPS,) == h.vsc_entry.shape
    assert (h.sc_entry >= 0).all() and (h.sc_entry + h.vsc_entry < 1).all()
    assert 0 < h.sc_exit <= 1 and 0 < h.vsc_exit <= 1


def test_hazard_constant_is_flat_and_m3_has_lap1_spike():
    lake, keys = make_lake()
    t = keys[-1]
    c = get_hazard_model("constant", lake, t).hazard(t, TOTAL_LAPS, False)
    assert np.allclose(c.sc_entry, c.sc_entry[0])
    m = get_hazard_model("M3", lake, t).hazard(t, TOTAL_LAPS, False)
    assert m.sc_entry[0] != m.sc_entry[1]


def test_street_circuits_have_higher_prior_rate():
    lake, keys = make_lake()
    n = lake["neutralizations"]
    street = keys[2]  # circuit 12 is the street circuit in the synthetic lake
    extra = [
        {
            "season": street.season,
            "round": street.round,
            "circuit_key": street.circuit_key,
            "session_type": "Race",
            "type": "SC",
            "start_lap": s,
            "end_lap": s,
            "source": "x",
        }
        for s in range(10, 45, 3)
    ]
    lake = {**lake, "neutralizations": pd.concat([n, pd.DataFrame(extra)], ignore_index=True)}
    m = get_hazard_model("M3", lake, keys[-1])
    unseen = RaceKey(2025, 9, 999)
    assert (
        m.hazard(unseen, TOTAL_LAPS, True).sc_entry[20]
        > m.hazard(unseen, TOTAL_LAPS, False).sc_entry[20]
    )


def test_outcomes_semantics():
    lake, keys = make_lake()
    o = neutralization_outcomes(lake, keys[0], TOTAL_LAPS)
    assert len(o) == TOTAL_LAPS
    row = lambda lap, col: o.loc[o["lap"] == lap, col].item()  # noqa: E731
    assert row(5, "sc_start") == 1 and row(5, "at_risk_sc")
    assert not row(6, "at_risk_sc")  # lap 5 is neutralized, so lap 6 cannot start an SC
    assert row(1, "at_risk_sc")


def test_leakage_hazard_ignores_target_and_later_races():
    lake, keys = make_lake(extra_rounds=2)
    target = keys[5]
    base = get_hazard_model("M3", lake, target).hazard(target, TOTAL_LAPS, False)
    n = lake["neutralizations"].copy()
    hit = (n["season"] * 100 + n["round"]) >= target.season * 100 + target.round
    n.loc[hit, "start_lap"] = 2
    n.loc[hit, "end_lap"] = 30
    other = get_hazard_model("M3", {**lake, "neutralizations": n}, target).hazard(
        target, TOTAL_LAPS, False
    )
    assert np.array_equal(base.sc_entry, other.sc_entry)
    assert np.array_equal(base.vsc_entry, other.vsc_entry)
    assert (base.sc_exit, base.vsc_exit) == (other.sc_exit, other.vsc_exit)
