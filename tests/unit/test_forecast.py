"""Forecast and score building blocks (SPEC §9)."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from undercut.forecast.build import (
    clean_json,
    dump_json,
    p_at_least_one,
    stop_category,
    tyre_ages,
)
from undercut.forecast.io import write_new
from undercut.forecast.pick import pick_race
from undercut.forecast.score import realized_wear_slopes
from undercut.types import HazardSpec, Stop


def test_stop_category() -> None:
    assert [stop_category(n) for n in (0, 1, 2, 3, 5)] == ["p1", "p1", "p2", "p3plus", "p3plus"]


def test_clean_json_replaces_nan_and_inf() -> None:
    out = clean_json({"a": float("nan"), "b": np.float64("inf"), "c": np.int64(3), "d": [1.5]})
    assert out == {"a": None, "b": None, "c": 3, "d": [1.5]}
    assert json.loads(dump_json({"x": np.nan})) == {"x": None}


def test_write_new_refuses_to_overwrite(tmp_path: Path) -> None:
    path = tmp_path / "forecasts" / "2099" / "1-1.json"
    write_new(path, {"a": 1})
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        write_new(path, {"a": 2})
    assert path.read_bytes() == before


def test_p_at_least_one_matches_closed_form_without_vsc() -> None:
    n = 30
    h = HazardSpec(np.full(n, 0.02), np.zeros(n), 0.3, 0.5)
    assert p_at_least_one(h, "SC") == pytest.approx(1 - 0.98**n)
    assert p_at_least_one(h, "VSC") == 0.0


def test_p_at_least_one_is_in_unit_interval_and_grows_with_hazard() -> None:
    n = 40
    low = HazardSpec(np.full(n, 0.01), np.full(n, 0.01), 0.2, 0.5)
    high = HazardSpec(np.full(n, 0.03), np.full(n, 0.02), 0.2, 0.5)
    for kind in ("SC", "VSC"):
        assert 0 <= p_at_least_one(low, kind) < p_at_least_one(high, kind) <= 1


def test_tyre_ages_reset_at_stops() -> None:
    assert tyre_ages((Stop(4, 1),), 6) == [0, 1, 2, 0, 1, 2]


def test_pick_race_windows(tmp_path: Path) -> None:
    now = dt.datetime(2026, 12, 5, 12, tzinfo=dt.UTC)
    sessions = pd.DataFrame(
        {
            "season": [2026, 2026],
            "round": [22, 23],
            "circuit_key": [10, 70],
            "session_type": ["Race", "Race"],
            "start_utc": pd.to_datetime(["2026-11-29T16:00:00Z", "2026-12-06T13:00:00Z"]),
        }
    )
    assert pick_race(sessions, "forecast", now, tmp_path) == (2026, 23)
    assert pick_race(sessions, "score", now, tmp_path) is None
    f = tmp_path / "forecasts" / "2026" / "22-10.json"
    f.parent.mkdir(parents=True)
    f.write_text("{}")
    later = dt.datetime(2026, 11, 30, 12, tzinfo=dt.UTC)
    assert pick_race(sessions, "score", later, tmp_path) == (2026, 22)
    assert pick_race(sessions, "forecast", now, tmp_path) == (2026, 23)
    (tmp_path / "forecasts" / "2026" / "23-70.json").write_text("{}")
    assert pick_race(sessions, "forecast", now, tmp_path) is None


def test_realized_wear_slope_recovers_known_slope() -> None:
    rng = np.random.default_rng(0)
    rows = []
    for i, d in enumerate(("AAA", "BBB", "CCC")):
        offset = rng.normal(0, 0.3)
        for start in (5 + 3 * i, 30 + 7 * i):  # two stints per driver break lap/age collinearity
            for age in range(18):
                rows.append(
                    {
                        "driver": d,
                        "lap": start + age,
                        "compound": "MEDIUM",
                        "tyre_age": age,
                        "lap_time_s": 90
                        + offset
                        + 0.08 * age
                        - 0.05 * (start + age)
                        + rng.normal(0, 0.05),
                        "is_clean": True,
                    }
                )
    slopes = realized_wear_slopes(pd.DataFrame(rows))
    assert slopes["MEDIUM"] == pytest.approx(0.08, abs=0.05)
    assert slopes["SOFT"] is None and slopes["HARD"] is None
