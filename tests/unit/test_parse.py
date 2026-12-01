"""Parser behaviour on small synthetic raw payloads (SPEC §5.2-5.3)."""

from __future__ import annotations

import pandas as pd

from undercut.ingest.clean import apply_cleaning
from undercut.ingest.parse import (
    assign_rounds,
    build_neutralizations,
    build_pit_stops,
    parse_event_meta,
    parse_laps,
    to_float,
)

META = {"season": 2026, "round": 1, "circuit_key": 12, "session_type": "Race"}


def raw_laps() -> dict[str, list]:
    return {
        "drv": ["AAA", "AAA", "AAA", "BBB", "BBB", "BBB"],
        "lap": [1, 2, 3, 1, 2, 3],
        "time": [100.0, "None", 90.0, 101.0, 91.0, 92.0],
        "compound": ["SOFT"] * 6,
        "life": [1, 2, "None", 1, 2, 3],
        "pos": [1, 1, 1, 2, 2, 2],
        "status": ["1", "124", "1", "1", "1", "1"],
        "pin": ["None"] * 6,
        "pout": ["None", "None", 55.0, "None", "None", "None"],
        "lST": [0.0, 100.0, 190.0, 1.5, 102.0, 193.0],
        "fresh": [True] * 6,
        "stint": [1] * 6,
    }


def test_none_strings_become_missing_values() -> None:
    df = parse_laps(raw_laps(), META)
    assert df["lap_time_s"].isna().sum() == 1
    assert df["tyre_age"].isna().sum() == 1
    assert df.loc[df["lap"] == 3, "pit_out"].tolist() == [True, False]


def test_prev_status_is_per_driver_and_empty_on_lap1() -> None:
    df = parse_laps(raw_laps(), META).set_index(["driver", "lap"])
    assert df.loc[("AAA", 1), "prev_track_status_codes"] == ""
    assert df.loc[("AAA", 3), "prev_track_status_codes"] == "124"
    assert df.loc[("BBB", 2), "prev_track_status_codes"] == "1"


def test_gap_ahead_is_lap_start_minus_car_ahead_on_same_lap() -> None:
    df = parse_laps(raw_laps(), META).set_index(["driver", "lap"])
    assert df.loc[("BBB", 2), "gap_ahead_s"] == 2.0  # 102.0 - 100.0
    assert pd.isna(df.loc[("AAA", 2), "gap_ahead_s"])  # the leader has no car ahead


def test_rows_without_a_driver_are_dropped() -> None:
    raw = raw_laps()
    raw["drv"][0] = "None"
    df = parse_laps(raw, META)
    assert len(df) == 5
    assert df["driver"].notna().all()


def test_to_float_handles_none_string() -> None:
    assert to_float(["None", 1, 2.5]).isna().tolist() == [True, False, False]


def test_round_is_rank_by_start_time_not_layout_round() -> None:
    a = pd.Timestamp("2026-03-08", tz="UTC")
    events = [
        {"season": 2026, "event_name": "B", "start_utc": a + pd.Timedelta(days=7)},
        {"season": 2026, "event_name": "A", "start_utc": a},
        {"season": 2025, "event_name": "C", "start_utc": a},
    ]
    assign_rounds(events)
    assert [e["round"] for e in events] == [2, 1, 1]


def test_event_meta_uses_circuit_key_and_utc_start() -> None:
    corners = {"CircuitKey": 12, "CircuitName": "Kuala Lumpur", "PitLossNormal": 26.9}
    info = {
        "total_laps": 55,
        "session_info": {"StartDate": "2026-10-04T15:00:00", "GmtOffset": "08:00:00"},
    }
    meta = parse_event_meta(2026, "Bahrain Grand Prix", corners, info)
    assert meta["circuit_key"] == 12
    assert meta["circuit_name"] == "Kuala Lumpur"
    assert meta["start_utc"] == pd.Timestamp("2026-10-04T07:00:00", tz="UTC")
    assert pd.isna(meta["pit_loss_ref_sc"])


def test_neutralizations_group_contiguous_laps_and_parse_every_char() -> None:
    laps = pd.DataFrame(
        {
            "lap": [1, 2, 3, 4, 6, 7, 9],
            "track_status_codes": ["1", "14", "124", "1", "4", "1", "6"],
        }
    )
    out = build_neutralizations(laps)
    sc = out[out["type"] == "SC"][["start_lap", "end_lap"]].to_dict("records")
    assert sc == [{"start_lap": 2, "end_lap": 3}, {"start_lap": 6, "end_lap": 6}]
    vsc = out[out["type"] == "VSC"][["start_lap", "end_lap"]].to_dict("records")
    assert vsc == [{"start_lap": 9, "end_lap": 9}]


def _pit_race(extra_time_s: float = 0.0, status: str = "1") -> pd.DataFrame:
    laps = pd.DataFrame(
        {
            "driver": ["AAA"] * 8,
            "lap": list(range(1, 9)),
            "lap_time_s": [95.0, 90.0, 90.0, 90.0, 112.0 + extra_time_s, 111.0, 90.0, 90.0],
            "compound": ["SOFT"] * 8,
            "tyre_age": [1, 2, 3, 4, 5, 1, 2, 3],
            "pit_in": [False] * 4 + [True] + [False] * 3,
            "pit_out": [False] * 5 + [True] + [False] * 2,
            "track_status_codes": ["1"] * 4 + [status] + ["1"] * 3,
            "prev_track_status_codes": [""] + ["1"] * 3 + ["1", status] + ["1"] * 2,
        }
    )
    return apply_cleaning(laps)


def test_pit_loss_is_in_plus_out_minus_twice_clean_median() -> None:
    out = build_pit_stops(_pit_race())
    assert len(out) == 1
    assert out.loc[0, "loss_s"] == 112.0 + 111.0 - 2 * 90.0
    assert out.loc[0, "under"] == "GREEN"


def test_pit_under_sc_and_vsc_are_labelled() -> None:
    assert build_pit_stops(_pit_race(status="4")).loc[0, "under"] == "SC"
    assert build_pit_stops(_pit_race(status="67")).loc[0, "under"] == "VSC"


def test_red_flag_pit_stops_are_dropped() -> None:
    assert build_pit_stops(_pit_race(status="5")).empty


def test_stationary_stoppage_over_three_times_median_is_dropped() -> None:
    assert build_pit_stops(_pit_race(extra_time_s=600.0)).empty
