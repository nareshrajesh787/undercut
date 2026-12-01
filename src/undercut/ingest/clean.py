"""Lap cleaning rules (SPEC §5.4). Pure functions: no I/O.

Reason priority when several rules apply to one lap:
wet_race > lap1 > pit > wet_compound > not_green > restart > missing_age > slow_outlier.
A lap with no lap time has no usable pace, so it is reported as ``slow_outlier``
(docs/decisions.md).
"""

from __future__ import annotations

import pandas as pd

DRY_COMPOUNDS = frozenset({"SOFT", "MEDIUM", "HARD"})
WET_COMPOUNDS = frozenset({"INTERMEDIATE", "WET"})
EXCLUDE_REASONS = frozenset(
    {
        "not_green",
        "restart",
        "lap1",
        "pit",
        "wet_compound",
        "wet_race",
        "slow_outlier",
        "missing_age",
    }
)
WET_RACE_FRACTION = 0.05
SLOW_OUTLIER_FACTOR = 1.05
GREEN = "1"


def parse_status_codes(status: object) -> set[str]:
    """Parse a concatenated track-status string (``"124"``) into its codes (SPEC §5.2)."""
    if status is None or (isinstance(status, float) and pd.isna(status)):
        return set()
    text = str(status)
    if text in ("None", ""):
        return set()
    return set(text)


def _is_green(status: object) -> bool:
    return parse_status_codes(status) == {GREEN}


def apply_cleaning(laps: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of ``laps`` (one session) with ``is_clean`` and ``exclude_reason``."""
    out = laps.copy()
    compound = out["compound"]
    n_laps = len(out)
    wet_laps = int(compound.isin(WET_COMPOUNDS).sum())
    wet_race = n_laps > 0 and wet_laps / n_laps > WET_RACE_FRACTION

    green = out["track_status_codes"].map(_is_green)
    prev_green = out["prev_track_status_codes"].map(_is_green)
    is_lap1 = out["lap"] <= 1
    is_pit = out["pit_in"].astype(bool) | out["pit_out"].astype(bool)
    dry = compound.isin(DRY_COMPOUNDS)
    has_age = out["tyre_age"].notna()
    has_time = out["lap_time_s"].notna()

    candidate = green & prev_green & ~is_lap1 & ~is_pit & dry & has_age & has_time
    median_s = out.loc[candidate & (not wet_race), "lap_time_s"].median()
    if pd.isna(median_s):
        slow = ~has_time | candidate  # no baseline: nothing can be called clean
    else:
        slow = ~has_time | (out["lap_time_s"] >= SLOW_OUTLIER_FACTOR * median_s)

    reason = pd.Series(pd.NA, index=out.index, dtype="object")
    # assign lowest priority first so higher priority overwrites
    reason[slow] = "slow_outlier"
    reason[~has_age] = "missing_age"
    reason[~green & prev_green] = "not_green"  # placeholder, refined below
    reason[green & ~prev_green] = "restart"
    reason[~green] = "not_green"
    reason[~dry] = "wet_compound"
    reason[is_pit] = "pit"
    reason[is_lap1] = "lap1"
    if wet_race:
        reason[:] = "wet_race"

    out["exclude_reason"] = reason
    out["is_clean"] = reason.isna()
    return out
