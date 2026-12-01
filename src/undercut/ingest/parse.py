"""Pure parsers from raw TracingInsights JSON dicts to tidy frames (SPEC §5.2-5.3).

No file I/O here (CLAUDE.md conventions). Missing values in the raw JSON are the string
``"None"``; every numeric/boolean field goes through the helpers below.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

from undercut.ingest.clean import parse_status_codes

LOG = logging.getLogger(__name__)

# A pit lap longer than this multiple of the driver clean median is a stoppage, not a stop.
STOPPAGE_FACTOR = 3.0

# Circuits that are street circuits, by circuit_key (never by event name; CLAUDE.md #3).
# 22 Monte Carlo, 61 Singapore, 144 Baku, 149 Jeddah, 151 Miami, 152 Las Vegas.
STREET_CIRCUIT_KEYS = frozenset({22, 61, 144, 149, 151, 152})

SESSION_DIRS: dict[str, str] = {
    "Race": "Race",
    "Sprint": "Sprint",
    "Qualifying": "Qualifying",
    "Practice 1": "Practice 1",
    "Practice 2": "Practice 2",
    "Practice 3": "Practice 3",
}


def _is_missing(x: object) -> bool:
    return (
        x is None or (isinstance(x, str) and x == "None") or (isinstance(x, float) and np.isnan(x))
    )


def to_float(values: list[Any]) -> pd.Series:
    return pd.Series([np.nan if _is_missing(v) else float(v) for v in values], dtype="float64")


def to_int(values: list[Any]) -> pd.Series:
    return pd.Series([pd.NA if _is_missing(v) else int(float(v)) for v in values], dtype="Int64")


def to_bool(values: list[Any]) -> pd.Series:
    def conv(v: Any) -> Any:
        if _is_missing(v):
            return pd.NA
        return bool(v) if isinstance(v, (bool, np.bool_)) else str(v).lower() == "true"

    return pd.Series([conv(v) for v in values], dtype="boolean")


def to_str(values: list[Any]) -> pd.Series:
    return pd.Series([None if _is_missing(v) else str(v) for v in values], dtype="object")


def _col(raw: dict[str, list[Any]], key: str, n: int) -> list[Any]:
    return raw.get(key, ["None"] * n)


def parse_laps(raw: dict[str, list[Any]], meta: dict[str, Any]) -> pd.DataFrame:
    """Raw ``session_laptimes.json`` -> ``laps`` frame without cleaning columns."""
    n = len(raw["lap"])
    df = pd.DataFrame(
        {
            "season": meta["season"],
            "round": meta["round"],
            "circuit_key": meta["circuit_key"],
            "session_type": meta["session_type"],
            "driver": to_str(raw["drv"]),
            "team": to_str(_col(raw, "team", n)),
            "lap": to_int(raw["lap"]),
            "lap_time_s": to_float(raw["time"]),
            "compound": to_str(_col(raw, "compound", n)),
            "tyre_age": to_int(_col(raw, "life", n)),
            "fresh": to_bool(_col(raw, "fresh", n)),
            "stint": to_int(_col(raw, "stint", n)),
            "pit_in": ~to_float(_col(raw, "pin", n)).isna(),
            "pit_out": ~to_float(_col(raw, "pout", n)).isna(),
            "position": to_int(_col(raw, "pos", n)),
            "track_status_codes": to_str(_col(raw, "status", n)),
            "lap_start_s": to_float(_col(raw, "lST", n)),
            "track_temp_c": to_float(_col(raw, "wTT", n)),
            "air_temp_c": to_float(_col(raw, "wAT", n)),
            "rain": to_bool(_col(raw, "wR", n)),
            "deleted": to_bool(_col(raw, "del", n)),
        }
    )
    df["track_status_codes"] = df["track_status_codes"].fillna("")
    n_orphan = int(df["driver"].isna().sum())
    if n_orphan:
        LOG.warning(
            "%s %s %s: dropping %d rows with no driver",
            meta["season"],
            meta["round"],
            meta["session_type"],
            n_orphan,
        )
        df = df.dropna(subset=["driver"])
    df = df.sort_values(["driver", "lap"], kind="stable").reset_index(drop=True)
    df["prev_track_status_codes"] = (
        df.groupby("driver", sort=False)["track_status_codes"].shift(1).fillna("")
    )
    df["gap_ahead_s"] = gap_ahead_s(df)
    return df


def gap_ahead_s(laps: pd.DataFrame) -> pd.Series:
    """lap_start_s minus lap_start_s of the car one position ahead on the same lap (SPEC §5.4)."""
    ahead = laps[["lap", "position", "lap_start_s"]].dropna(subset=["position"]).copy()
    ahead["position"] = ahead["position"].astype("int64") + 1  # the car behind looks up p-1
    ahead = ahead.drop_duplicates(["lap", "position"]).rename(columns={"lap_start_s": "ahead_s"})
    key = laps[["lap", "position"]].copy()
    key["position"] = key["position"].astype("Int64")
    ahead["position"] = ahead["position"].astype("Int64")
    merged = key.merge(ahead, on=["lap", "position"], how="left")
    gap = laps["lap_start_s"].to_numpy() - merged["ahead_s"].to_numpy()
    return pd.Series(gap.astype("float64"), index=laps.index)


def parse_event_meta(
    season: int, event_name: str, corners: dict[str, Any], session_info: dict[str, Any]
) -> dict[str, Any]:
    """Event-level facts from ``corners.json`` and ``session_info.json`` (Race folder)."""
    inner = session_info["session_info"]
    start_local = datetime.fromisoformat(inner["StartDate"])
    h, m, s = (int(p) for p in inner["GmtOffset"].lstrip("-").split(":"))
    offset = timedelta(hours=h, minutes=m, seconds=s)
    if inner["GmtOffset"].startswith("-"):
        offset = -offset
    return {
        "season": season,
        "event_name": event_name,
        "circuit_key": int(corners["CircuitKey"]),
        "circuit_name": str(corners["CircuitName"]),
        "total_laps": int(session_info["total_laps"]),
        "start_utc": pd.Timestamp(start_local - offset, tz="UTC"),
        "pit_loss_ref_green": _opt_float(corners.get("PitLossNormal")),
        "pit_loss_ref_sc": _opt_float(corners.get("PitLossSC")),
        "pit_loss_ref_vsc": _opt_float(corners.get("PitLossVSC")),
        "street_circuit": int(corners["CircuitKey"]) in STREET_CIRCUIT_KEYS,
    }


def _opt_float(x: Any) -> float:
    return np.nan if _is_missing(x) else float(x)


def assign_rounds(events: list[dict[str, Any]]) -> None:
    """Round = 1-indexed rank of the race start time within the season, over races actually
    held. ``LayoutRound`` in corners.json is a layout field, not the calendar round
    (docs/decisions.md). Mutates ``events`` in place.
    """
    by_season: dict[int, list[dict[str, Any]]] = {}
    for ev in events:
        by_season.setdefault(ev["season"], []).append(ev)
    for evs in by_season.values():
        for rnd, ev in enumerate(sorted(evs, key=lambda e: (e["start_utc"], e["event_name"])), 1):
            ev["round"] = rnd


def _contiguous_runs(laps: list[int]) -> list[list[int]]:
    runs: list[list[int]] = []
    for lap in laps:
        if runs and lap == runs[-1][-1] + 1:
            runs[-1].append(lap)
        else:
            runs.append([lap])
    return runs


def build_neutralizations(laps: pd.DataFrame) -> pd.DataFrame:
    """SC / VSC / RED events from lap track-status codes of one race (SPEC §5.3)."""
    kinds = {"SC": {"4"}, "VSC": {"6", "7"}, "RED": {"5"}}
    codes = laps[["lap", "track_status_codes"]].copy()
    codes["codes"] = codes["track_status_codes"].map(parse_status_codes)
    rows: list[dict[str, Any]] = []
    for kind, wanted in kinds.items():
        flagged = sorted(
            int(x)
            for x in codes.loc[codes["codes"].map(lambda c, w=wanted: bool(c & w)), "lap"].unique()
        )
        for run in _contiguous_runs(flagged):
            rows.append({"type": kind, "start_lap": run[0], "end_lap": run[-1]})
    out = pd.DataFrame(rows, columns=["type", "start_lap", "end_lap"])
    out["source"] = "lap_status"
    return out


def build_stints(laps: pd.DataFrame) -> pd.DataFrame:
    """One row per driver x stint of a session (SPEC §5.3)."""
    g = (
        laps.dropna(subset=["stint"])
        .sort_values(["driver", "stint", "lap"])
        .groupby(["driver", "stint"], sort=False)
    )
    out = g.agg(
        compound=("compound", "first"),
        start_lap=("lap", "min"),
        end_lap=("lap", "max"),
        start_age=("tyre_age", "first"),
        fresh=("fresh", "first"),
        n_clean_laps=("is_clean", "sum"),
    ).reset_index()
    out["n_clean_laps"] = out["n_clean_laps"].astype("int64")
    return out


def build_pit_stops(laps: pd.DataFrame) -> pd.DataFrame:
    """loss_s = in-lap + out-lap - 2 x driver clean median (SPEC §5.3)."""
    clean = laps.loc[laps["is_clean"]]
    median_s: dict[str, float] = {
        str(d): float(v) for d, v in clean.groupby("driver")["lap_time_s"].median().items()
    }
    lookup: dict[tuple[str, int], tuple[float, str]] = {
        (str(d), int(lap)): (float(t), str(c))
        for d, lap, t, c in zip(
            laps["driver"], laps["lap"], laps["lap_time_s"], laps["track_status_codes"], strict=True
        )
    }
    rows: list[dict[str, Any]] = []
    for driver, lap in zip(
        laps.loc[laps["pit_in"], "driver"], laps.loc[laps["pit_in"], "lap"], strict=True
    ):
        key_in, key_out = (str(driver), int(lap)), (str(driver), int(lap) + 1)
        if key_out not in lookup or key_in[0] not in median_s:
            continue
        in_s, in_codes = lookup[key_in]
        out_s, out_codes = lookup[key_out]
        codes = parse_status_codes(in_codes) | parse_status_codes(out_codes)
        if "5" in codes:
            continue  # red-flag stops are not modelled in v1 (SPEC §5.5)
        under = "SC" if "4" in codes else "VSC" if codes & {"6", "7"} else "GREEN"
        base_s = median_s[key_in[0]]
        loss = in_s + out_s - 2.0 * base_s
        if np.isnan(loss) or max(in_s, out_s) > STOPPAGE_FACTOR * base_s:
            continue  # red-flag or garage stoppage, not a pit stop (docs/decisions.md)
        rows.append({"driver": key_in[0], "lap": key_in[1], "loss_s": float(loss), "under": under})
    return pd.DataFrame(rows, columns=["driver", "lap", "loss_s", "under"])
