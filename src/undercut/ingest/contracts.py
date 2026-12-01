"""Pandera data contracts for the six lake tables (SPEC §5.3)."""

from __future__ import annotations

import pandera.pandas as pa
from pandera import Check

from undercut.ingest.clean import EXCLUDE_REASONS

SESSION_TYPES = ["Race", "Sprint", "Qualifying", "Practice 1", "Practice 2", "Practice 3"]
COMPOUNDS = ["SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET", "UNKNOWN", "TEST_UNKNOWN"]
KEY = ["season", "round", "circuit_key", "session_type"]


def _col(dtype: str | None, *checks: Check, nullable: bool = False) -> pa.Column:
    return pa.Column(dtype, list(checks), nullable=nullable, coerce=False)


_season = _col("int64", Check.in_range(2022, 2030))
_round = _col("int64", Check.in_range(1, 30))
_circuit_key = _col("int64", Check.ge(1))
_session = _col(None, Check.isin(SESSION_TYPES))
_lap_count = Check.in_range(1, 100)

sessions_schema = pa.DataFrameSchema(
    {
        "season": _season,
        "round": _round,
        "circuit_key": _circuit_key,
        "session_type": _session,
        "event_name": _col(None, Check.str_length(min_value=3)),
        "circuit_name": _col(None, Check.str_length(min_value=2)),
        "total_laps": _col("Int64", Check.in_range(1, 100), nullable=True),
        "start_utc": _col(None, nullable=True),
        "is_sprint_weekend": _col("bool"),
        "is_wet": _col("bool"),
    },
    unique=KEY,
    checks=Check(
        lambda df: (df["session_type"] != "Race") | df["total_laps"].notna(),
        error="Race sessions need total_laps",
    ),
)

laps_schema = pa.DataFrameSchema(
    {
        "season": _season,
        "round": _round,
        "circuit_key": _circuit_key,
        "session_type": _session,
        "driver": _col(None, Check.str_matches(r"^[A-Z0-9]{3}$")),
        "team": _col(None, nullable=True),
        "lap": _col("Int64", Check.in_range(1, 100)),
        "lap_time_s": _col("float64", Check.in_range(20.0, 10000.0), nullable=True),
        "compound": _col(None, Check.isin(COMPOUNDS), nullable=True),
        "tyre_age": _col("Int64", Check.in_range(0, 100), nullable=True),
        "fresh": _col("boolean", nullable=True),
        "stint": _col("Int64", Check.in_range(1, 20), nullable=True),
        "pit_in": _col("bool"),
        "pit_out": _col("bool"),
        "position": _col("Int64", Check.in_range(1, 30), nullable=True),
        "track_status_codes": _col(None, Check.str_matches(r"^[0-9]*$")),
        "prev_track_status_codes": _col(None, Check.str_matches(r"^[0-9]*$")),
        "lap_start_s": _col("float64", Check.ge(-1000.0), nullable=True),
        "gap_ahead_s": _col("float64", nullable=True),
        "track_temp_c": _col("float64", Check.in_range(-10.0, 80.0), nullable=True),
        "air_temp_c": _col("float64", Check.in_range(-10.0, 60.0), nullable=True),
        "rain": _col("boolean", nullable=True),
        "deleted": _col("boolean", nullable=True),
        "is_clean": _col("bool"),
        "exclude_reason": _col(None, Check.isin(sorted(EXCLUDE_REASONS)), nullable=True),
    },
    unique=[*KEY, "driver", "lap"],
    checks=Check(
        lambda df: df["is_clean"] == df["exclude_reason"].isna(),
        error="exclude_reason must be null exactly when is_clean",
    ),
)

stints_schema = pa.DataFrameSchema(
    {
        "season": _season,
        "round": _round,
        "circuit_key": _circuit_key,
        "session_type": _session,
        "driver": _col(None, Check.str_matches(r"^[A-Z0-9]{3}$")),
        "stint": _col("Int64", Check.in_range(1, 20)),
        "compound": _col(None, Check.isin(COMPOUNDS), nullable=True),
        "start_lap": _col("Int64", Check.ge(1)),
        "end_lap": _col("Int64", Check.ge(1)),
        "start_age": _col("Int64", Check.in_range(0, 100), nullable=True),
        "fresh": _col("boolean", nullable=True),
        "n_clean_laps": _col("int64", Check.ge(0)),
    },
    unique=[*KEY, "driver", "stint"],
    checks=Check(lambda df: df["end_lap"] >= df["start_lap"], error="end_lap < start_lap"),
)

neutralizations_schema = pa.DataFrameSchema(
    {
        "season": _season,
        "round": _round,
        "circuit_key": _circuit_key,
        "session_type": _session,
        "type": _col(None, Check.isin(["SC", "VSC", "RED"])),
        "start_lap": _col("int64", Check.ge(1)),
        "end_lap": _col("int64", Check.ge(1)),
        "source": _col(None, Check.str_length(min_value=1)),
    },
    unique=[*KEY, "type", "start_lap"],
    checks=Check(lambda df: df["end_lap"] >= df["start_lap"], error="end_lap < start_lap"),
)

pit_stops_schema = pa.DataFrameSchema(
    {
        "season": _season,
        "round": _round,
        "circuit_key": _circuit_key,
        "session_type": _session,
        "driver": _col(None, Check.str_matches(r"^[A-Z0-9]{3}$")),
        "lap": _col("int64", Check.in_range(1, 100)),
        "loss_s": _col("float64", Check.in_range(-30.0, 600.0)),
        "under": _col(None, Check.isin(["GREEN", "SC", "VSC"])),
    },
    unique=[*KEY, "driver", "lap"],
)

circuits_schema = pa.DataFrameSchema(
    {
        "season": _season,
        "circuit_key": _circuit_key,
        "circuit_name": _col(None, Check.str_length(min_value=2)),
        "pit_loss_ref_green": _col("float64", Check.in_range(5.0, 60.0), nullable=True),
        "pit_loss_ref_sc": _col("float64", Check.in_range(2.0, 60.0), nullable=True),
        "pit_loss_ref_vsc": _col("float64", Check.in_range(2.0, 60.0), nullable=True),
        "street_circuit": _col("bool"),
    },
    unique=["season", "circuit_key"],
)

SCHEMAS: dict[str, pa.DataFrameSchema] = {
    "sessions": sessions_schema,
    "laps": laps_schema,
    "stints": stints_schema,
    "neutralizations": neutralizations_schema,
    "pit_stops": pit_stops_schema,
    "circuits": circuits_schema,
}
