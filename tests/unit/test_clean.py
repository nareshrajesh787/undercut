"""Cleaning rules, SPEC §5.4. Written before the implementation."""

from __future__ import annotations

import pandas as pd
import pytest

from undercut.ingest.clean import EXCLUDE_REASONS, apply_cleaning, parse_status_codes


def make_laps(rows: list[dict]) -> pd.DataFrame:
    base = {
        "driver": "AAA",
        "lap": 2,
        "lap_time_s": 90.0,
        "compound": "MEDIUM",
        "tyre_age": 2,
        "pit_in": False,
        "pit_out": False,
        "track_status_codes": "1",
        "prev_track_status_codes": "1",
    }
    return pd.DataFrame([{**base, **r} for r in rows])


def reason_of(row: dict, extra: list[dict] | None = None) -> tuple[bool, str | None]:
    # surround the lap with ordinary clean laps so the race median is 90.0
    filler = [{"driver": "BBB", "lap": n, "lap_time_s": 90.0} for n in range(2, 42)]
    df = make_laps([row, *filler, *(extra or [])])
    out = apply_cleaning(df)
    first = out.iloc[0]
    reason = first["exclude_reason"]
    return bool(first["is_clean"]), None if pd.isna(reason) else str(reason)


def test_parse_status_codes_reads_every_character() -> None:
    assert parse_status_codes("124") == {"1", "2", "4"}
    assert parse_status_codes("1") == {"1"}
    assert parse_status_codes("None") == set()
    assert parse_status_codes(None) == set()


def test_clean_lap_has_no_reason() -> None:
    assert reason_of({}) == (True, None)


def test_lap1_excluded() -> None:
    assert reason_of({"lap": 1, "prev_track_status_codes": ""}) == (False, "lap1")


@pytest.mark.parametrize("field", ["pit_in", "pit_out"])
def test_pit_laps_excluded(field: str) -> None:
    assert reason_of({field: True}) == (False, "pit")


@pytest.mark.parametrize("code", ["2", "4", "6", "7", "124", "5"])
def test_any_non_green_char_excludes(code: str) -> None:
    assert reason_of({"track_status_codes": code}) == (False, "not_green")


def test_restart_lap_after_neutralisation_excluded() -> None:
    assert reason_of({"track_status_codes": "1", "prev_track_status_codes": "4"}) == (
        False,
        "restart",
    )


@pytest.mark.parametrize("compound", ["INTERMEDIATE", "WET", "UNKNOWN", None])
def test_non_dry_compound_excluded(compound: str | None) -> None:
    assert reason_of({"compound": compound}) == (False, "wet_compound")


def test_missing_tyre_age_excluded() -> None:
    assert reason_of({"tyre_age": None}) == (False, "missing_age")


def test_slow_outlier_threshold_is_five_percent_of_median() -> None:
    assert reason_of({"lap_time_s": 94.0}) == (True, None)
    assert reason_of({"lap_time_s": 94.6}) == (False, "slow_outlier")


def test_missing_lap_time_is_not_clean() -> None:
    clean, reason = reason_of({"lap_time_s": None})
    assert not clean and reason == "slow_outlier"


def test_wet_race_excludes_every_lap() -> None:
    wet = [{"driver": "CCC", "lap": n, "compound": "INTERMEDIATE"} for n in range(2, 7)]
    clean, reason = reason_of({}, extra=wet)  # 5 of 46 laps = 10.9% > 5%
    assert (clean, reason) == (False, "wet_race")


def test_exactly_five_percent_is_not_wet() -> None:
    wet = [{"driver": "CCC", "lap": 2, "compound": "WET"}]
    filler = [{"driver": "DDD", "lap": n} for n in range(2, 10)]
    df = make_laps([{}, *[{"driver": "BBB", "lap": n} for n in range(2, 12)], *wet, *filler])
    out = apply_cleaning(df)
    assert out["is_clean"].iloc[0]  # 1 wet of 20 laps is exactly 5%


def test_median_ignores_non_candidate_laps() -> None:
    slow_sc = [
        {"driver": "CCC", "lap": n, "lap_time_s": 140.0, "track_status_codes": "4"}
        for n in range(2, 8)
    ]
    assert reason_of({}, extra=slow_sc) == (True, None)


def test_every_excluded_lap_has_reason_and_clean_laps_none() -> None:
    rows = [
        {"lap": 1},
        {"pit_in": True},
        {"track_status_codes": "4"},
        {"compound": "WET"},
        {"tyre_age": None},
        {"lap_time_s": 200.0},
        {"lap_time_s": None},
        {},
    ]
    out = apply_cleaning(make_laps(rows))
    excluded = out[~out["is_clean"]]
    assert excluded["exclude_reason"].notna().all()
    assert set(excluded["exclude_reason"]) <= EXCLUDE_REASONS
    assert out[out["is_clean"]]["exclude_reason"].isna().all()


def test_does_not_mutate_input() -> None:
    df = make_laps([{}])
    before = df.copy()
    apply_cleaning(df)
    pd.testing.assert_frame_equal(df, before)
