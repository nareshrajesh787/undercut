"""Pandera contracts (SPEC §5.3) and lake invariants (SPEC §5.2, §5.4).

Synthetic tests always run. Tests on the real lake need `make data` and skip without it.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pandera.errors as pae
import pytest

from undercut.ingest.build import TABLES
from undercut.ingest.clean import EXCLUDE_REASONS, apply_cleaning
from undercut.ingest.contracts import SCHEMAS

LAKE = Path(__file__).resolve().parents[2] / "data" / "lake"


def good_laps() -> pd.DataFrame:
    df = pd.DataFrame(
        {
            "season": 2025,
            "round": 1,
            "circuit_key": 63,
            "session_type": "Race",
            "driver": ["VER", "VER", "NOR"],
            "team": "T",
            "lap": pd.array([1, 2, 2], dtype="Int64"),
            "lap_time_s": [95.0, 90.0, 91.0],
            "compound": ["SOFT", "SOFT", "HARD"],
            "tyre_age": pd.array([1, 2, 5], dtype="Int64"),
            "fresh": pd.array([True, True, False], dtype="boolean"),
            "stint": pd.array([1, 1, 1], dtype="Int64"),
            "pit_in": False,
            "pit_out": False,
            "position": pd.array([1, 1, 2], dtype="Int64"),
            "track_status_codes": "1",
            "prev_track_status_codes": ["", "1", "1"],
            "lap_start_s": [0.0, 95.0, 96.0],
            "gap_ahead_s": [float("nan"), float("nan"), 1.0],
            "track_temp_c": 30.0,
            "air_temp_c": 22.0,
            "rain": pd.array([False] * 3, dtype="boolean"),
            "deleted": pd.array([False] * 3, dtype="boolean"),
        }
    )
    return apply_cleaning(df)


def test_good_frame_passes() -> None:
    SCHEMAS["laps"].validate(good_laps(), lazy=True)


@pytest.mark.parametrize(
    ("column", "value"),
    [("compound", "BANANA"), ("track_status_codes", "x"), ("exclude_reason", "because")],
)
def test_bad_values_are_rejected(column: str, value: str) -> None:
    df = good_laps()
    df[column] = df[column].astype("object")
    df.loc[df.index[0], column] = value
    with pytest.raises(pae.SchemaErrors):
        SCHEMAS["laps"].validate(df, lazy=True)


def test_duplicate_lap_key_is_rejected() -> None:
    df = pd.concat([good_laps(), good_laps().head(1)], ignore_index=True)
    with pytest.raises(pae.SchemaErrors):
        SCHEMAS["laps"].validate(df, lazy=True)


def test_excluded_lap_without_reason_is_rejected() -> None:
    df = good_laps()
    df.loc[df.index[0], "is_clean"] = False
    df.loc[df.index[0], "exclude_reason"] = pd.NA
    with pytest.raises(pae.SchemaErrors):
        SCHEMAS["laps"].validate(df, lazy=True)


def test_every_lake_table_has_a_schema() -> None:
    assert set(SCHEMAS) == set(TABLES)


@pytest.fixture(scope="module")
def lake() -> dict[str, pd.DataFrame]:
    if not (LAKE / "laps.parquet").exists():
        pytest.skip("lake not built; run `make data`")
    return {name: pd.read_parquet(LAKE / f"{name}.parquet") for name in TABLES}


@pytest.mark.parametrize("name", TABLES)
def test_real_lake_tables_satisfy_contracts(lake: dict[str, pd.DataFrame], name: str) -> None:
    SCHEMAS[name].validate(lake[name], lazy=True)


def test_every_excluded_lap_has_a_reason(lake: dict[str, pd.DataFrame]) -> None:
    laps = lake["laps"]
    excluded = laps[~laps["is_clean"]]
    assert excluded["exclude_reason"].notna().all()
    assert set(excluded["exclude_reason"]) <= EXCLUDE_REASONS
    assert laps[laps["is_clean"]]["exclude_reason"].isna().all()


def test_2026_bahrain_event_is_sepang_not_sakhir(lake: dict[str, pd.DataFrame]) -> None:
    s = lake["sessions"]
    b26 = s[(s["season"] == 2026) & s["event_name"].str.contains("Bahrain")]
    assert set(b26["circuit_name"]) == {"Kuala Lumpur"}
    sakhir = set(s[(s["season"] < 2026) & s["event_name"].str.contains("Bahrain")]["circuit_key"])
    assert not (set(b26["circuit_key"]) & sakhir)


def test_2026_has_distinct_madrid_and_barcelona_circuits(lake: dict[str, pd.DataFrame]) -> None:
    s = lake["sessions"]
    s26 = s[(s["season"] == 2026) & (s["session_type"] == "Race")]
    spanish = set(s26[s26["event_name"] == "Spanish Grand Prix"]["circuit_name"])
    barcelona = set(s26[s26["event_name"] == "Barcelona Grand Prix"]["circuit_name"])
    assert spanish == {"Madring"}
    assert barcelona == {"Catalunya"}


def test_one_circuit_key_per_race(lake: dict[str, pd.DataFrame]) -> None:
    s = lake["sessions"]
    assert not s.duplicated(["season", "round", "session_type"]).any()
    assert s.groupby(["season", "round"])["circuit_key"].nunique().max() == 1
