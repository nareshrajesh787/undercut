"""Error gallery: the worst races for M1 at half distance, each with a diagnosed cause (SPEC §8.5).

The cause is assigned by fixed rules from lake facts, in this order, and the facts are
written next to it as ``evidence``. Anything the rules cannot explain is "unexplained";
no cause is written by inspection.

1. red flag: a RED neutralization in the race.
2. rain: a wet or intermediate tyre lap, or the rain flag on at least 1% of laps.
3. unusual strategy: the median stops of classified drivers differs by at least 1 from the
   median at the same circuit in earlier races (needs at least one earlier race there).
4. safety car: at least 2 SC/VSC periods, or neutralized laps on at least 15% of the race.
5. unexplained.
Damage, traffic and energy deployment cannot be read from the lake and are not assigned.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from undercut.eval.metrics import tuples_of
from undercut.types import Lake

N_RACES = 6
CUTOFF = 0.5
RAIN_SHARE = 0.01
SC_PERIODS = 2
SC_LAP_SHARE = 0.15
WET = ("INTERMEDIATE", "WET")


def race_slice(df: pd.DataFrame, season: int, rnd: int) -> pd.DataFrame:
    return df[(df["season"] == season) & (df["round"] == rnd) & (df["session_type"] == "Race")]


def median_stops(lake: Lake, season: int, rnd: int, total_laps: int) -> float:
    laps = race_slice(lake["laps"], season, rnd)
    last = laps.sort_values("lap").groupby("driver").tail(1)
    done = {str(d) for d in last.loc[last["lap"] >= 0.9 * total_laps, "driver"]}
    stops = race_slice(lake["pit_stops"], season, rnd).groupby("driver").size()
    return float(np.median([int(stops.get(d, 0)) for d in done])) if done else float("nan")


def diagnose(lake: Lake, season: int, rnd: int, circuit_key: int) -> tuple[str, str]:
    laps = race_slice(lake["laps"], season, rnd)
    neut = race_slice(lake["neutralizations"], season, rnd)
    sessions = lake["sessions"]
    race = race_slice(sessions, season, rnd).iloc[0]
    total = int(race["total_laps"])
    red = neut[neut["type"] == "RED"]
    if len(red):
        r = red.iloc[0]
        return (
            "red flag",
            f"{len(red)} red-flag period(s), first on laps {int(r.start_lap)}-{int(r.end_lap)}",
        )
    wet_laps = int(laps["compound"].isin(WET).sum())
    rain_share = float(laps["rain"].astype(float).mean()) if len(laps) else 0.0
    if wet_laps or rain_share >= RAIN_SHARE:
        return (
            "rain",
            f"rain flag on {rain_share:.1%} of laps; {wet_laps} laps on wet-weather tyres",
        )
    races = sessions[
        (sessions["session_type"] == "Race") & (sessions["circuit_key"] == circuit_key)
    ]
    before = races[
        (races["season"] < season) | ((races["season"] == season) & (races["round"] < rnd))
    ]
    here = median_stops(lake, season, rnd, total)
    prev = [
        median_stops(lake, int(x.season), int(x.round), int(x.total_laps))
        for x in tuples_of(before)
    ]
    prev = [p for p in prev if np.isfinite(p)]
    if prev and abs(here - float(np.median(prev))) >= 1.0:
        return (
            "unusual strategy",
            f"median {here:g} stops against {float(np.median(prev)):g} "
            f"in {len(prev)} earlier race(s) here",
        )
    sc = neut[neut["type"].isin(["SC", "VSC"])]
    sc_laps = int((sc["end_lap"] - sc["start_lap"] + 1).sum()) if len(sc) else 0
    if len(sc) >= SC_PERIODS or sc_laps / max(total, 1) >= SC_LAP_SHARE:
        kinds = ", ".join(f"{k} {n}" for k, n in sc.groupby("type").size().items())
        return "safety car", f"{len(sc)} neutralization periods ({kinds}) covering {sc_laps} laps"
    return (
        "unexplained",
        f"no red flag, rain, strategy or neutralization signal in the lake (median {here:g} stops)",
    )


def build_gallery(lake: Lake, lap_table: pd.DataFrame) -> pd.DataFrame:
    m1 = lap_table[
        (lap_table["model"] == "M1")
        & np.isclose(lap_table["cutoff"], CUTOFF)
        & lap_table["remaining_time_medae_s"].notna()
    ]
    worst = m1.sort_values(
        ["remaining_time_medae_s", "season", "round"], ascending=[False, True, True]
    )
    rows = []
    for r in tuples_of(worst.head(N_RACES)):
        cause, evidence = diagnose(lake, int(r.season), int(r.round), int(r.circuit_key))
        name = race_slice(lake["sessions"], int(r.season), int(r.round)).iloc[0]["event_name"]
        rows.append(
            {
                "season": int(r.season),
                "round": int(r.round),
                "circuit_key": int(r.circuit_key),
                "event_name": str(name),
                "remaining_time_medae_s": float(r.remaining_time_medae_s),
                "cause": cause,
                "evidence": evidence,
            }
        )
    return pd.DataFrame(rows)


def write_gallery_md(gallery: pd.DataFrame, path: Path) -> None:
    lines = [
        "# Error gallery",
        "",
        "The six dry races 2024-2026 where M1's median remaining-time error at 50% distance "
        "is largest "
        "(SPEC §8.5). Causes are assigned by fixed rules from lake facts, listed in "
        '`src/undercut/eval/gallery.py`; "unexplained" means the rules found nothing. '
        "Source: `reports/lap_forecast_by_race.csv`.",
        "",
        "| Race | Season | Error (s) | Cause | Evidence |",
        "|---|---|---|---|---|",
    ]
    for r in tuples_of(gallery):
        lines.append(
            f"| {r.event_name} | {r.season} | {r.remaining_time_medae_s:.1f} | "
            f"{r.cause} | {r.evidence} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
