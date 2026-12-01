"""Build the six-table Parquet lake from the pinned raw checkouts (SPEC §5.3).

I/O lives here and in ``fetch.py``; the transforms are in ``parse.py`` and ``clean.py``.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd

from undercut.ingest.clean import WET_COMPOUNDS, WET_RACE_FRACTION, apply_cleaning
from undercut.ingest.fetch import fetch_all, load_manifest
from undercut.ingest.parse import (
    SESSION_DIRS,
    assign_rounds,
    build_neutralizations,
    build_pit_stops,
    build_stints,
    parse_event_meta,
    parse_laps,
)

LOG = logging.getLogger(__name__)
TABLES = ("sessions", "laps", "stints", "neutralizations", "pit_stops", "circuits")
KEY = ["season", "round", "circuit_key", "session_type"]

# SPEC §5.4 reference counts (2022-2026 races as of 2026-11-11).
REFERENCE_COUNTS = {"races": 112, "race_laps": 124_920, "dry_races": 98, "clean_laps": 87_656}
REFERENCE_CUTOFF_UTC = pd.Timestamp("2026-11-12", tz="UTC")


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _events(raw_dir: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for season_dir in sorted(p for p in raw_dir.iterdir() if p.is_dir() and p.name.isdigit()):
        for ev in sorted(
            p for p in season_dir.iterdir() if p.is_dir() and not p.name.startswith(".")
        ):
            race = ev / "Race"
            if not (race / "session_laptimes.json").is_file():
                LOG.warning("skipping %s/%s: no Race laps", season_dir.name, ev.name)
                continue
            meta = parse_event_meta(
                int(season_dir.name),
                ev.name,
                _read(race / "corners.json"),
                _read(race / "session_info.json"),
            )
            meta["dir"] = ev
            events.append(meta)
    assign_rounds(events)
    return events


def build_tables(raw_dir: Path) -> dict[str, pd.DataFrame]:
    sessions: list[dict[str, Any]] = []
    laps_parts: list[pd.DataFrame] = []
    stints_parts: list[pd.DataFrame] = []
    neut_parts: list[pd.DataFrame] = []
    pit_parts: list[pd.DataFrame] = []
    circuits: dict[tuple[int, int], dict[str, Any]] = {}

    for ev in _events(raw_dir):
        ev_dir: Path = ev["dir"]
        circuits[(ev["season"], ev["circuit_key"])] = {
            "season": ev["season"],
            "circuit_key": ev["circuit_key"],
            "circuit_name": ev["circuit_name"],
            "pit_loss_ref_green": ev["pit_loss_ref_green"],
            "pit_loss_ref_sc": ev["pit_loss_ref_sc"],
            "pit_loss_ref_vsc": ev["pit_loss_ref_vsc"],
            "street_circuit": ev["street_circuit"],
        }
        is_sprint_weekend = (ev_dir / "Sprint" / "session_laptimes.json").is_file()
        for session_type, sub in SESSION_DIRS.items():
            path = ev_dir / sub / "session_laptimes.json"
            if not path.is_file():
                continue
            meta = {
                "season": ev["season"],
                "round": ev["round"],
                "circuit_key": ev["circuit_key"],
                "session_type": session_type,
            }
            laps = apply_cleaning(parse_laps(_read(path), meta))
            n_wet = int(laps["compound"].isin(WET_COMPOUNDS).sum())
            is_race = session_type == "Race"
            sessions.append(
                {
                    **meta,
                    "event_name": ev["event_name"],
                    "circuit_name": ev["circuit_name"],
                    "total_laps": ev["total_laps"] if is_race else pd.NA,
                    "start_utc": ev["start_utc"] if is_race else pd.NaT,
                    "is_sprint_weekend": is_sprint_weekend,
                    "is_wet": bool(len(laps) and n_wet / len(laps) > WET_RACE_FRACTION),
                }
            )
            laps_parts.append(laps)
            stints_parts.append(build_stints(laps).assign(**meta))
            if is_race:
                neut_parts.append(
                    build_neutralizations(laps).assign(
                        **{k: meta[k] for k in KEY[:3]}, session_type="Race"
                    )
                )
                pit_parts.append(build_pit_stops(laps).assign(**meta))

    circuit_rows: list[dict[str, Any]] = sorted(
        circuits.values(), key=lambda row: (row["season"], row["circuit_key"])
    )
    sort_laps = [*KEY, "driver", "lap"]
    tables: dict[str, pd.DataFrame] = {
        "sessions": pd.DataFrame(sessions).astype({"total_laps": "Int64"}),
        "laps": pd.concat(laps_parts, ignore_index=True).sort_values(sort_laps, kind="stable"),
        "stints": pd.concat(stints_parts, ignore_index=True),
        "neutralizations": pd.concat(neut_parts, ignore_index=True),
        "pit_stops": pd.concat(pit_parts, ignore_index=True),
        "circuits": pd.DataFrame(circuit_rows),
    }
    tables["sessions"] = tables["sessions"].sort_values(KEY, kind="stable")
    tables["stints"] = tables["stints"].sort_values([*KEY, "driver", "stint"], kind="stable")
    tables["neutralizations"] = tables["neutralizations"].sort_values(
        [*KEY, "type", "start_lap"], kind="stable"
    )
    tables["pit_stops"] = tables["pit_stops"].sort_values([*KEY, "driver", "lap"], kind="stable")
    return {k: v.reset_index(drop=True) for k, v in tables.items()}


def reference_counts(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Observed vs SPEC §5.4 reference counts, restricted to races before the cutoff."""
    s = tables["sessions"]
    races = s[(s["session_type"] == "Race") & (s["start_utc"] < REFERENCE_CUTOFF_UTC)]
    keys = races[["season", "round"]]
    laps = tables["laps"]
    race_laps = laps[laps["session_type"] == "Race"].merge(keys, on=["season", "round"])
    observed = {
        "races": len(races),
        "race_laps": len(race_laps),
        "dry_races": int((~races["is_wet"]).sum()),
        "clean_laps": int(race_laps["is_clean"].sum()),
    }
    return pd.DataFrame(
        [
            {
                "metric": m,
                "reference": ref,
                "observed": observed[m],
                "rel_diff": (observed[m] - ref) / ref,
            }
            for m, ref in REFERENCE_COUNTS.items()
        ]
    )


def write_lake(tables: dict[str, pd.DataFrame], lake_dir: Path, shas: dict[str, str]) -> None:
    lake_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_parquet(lake_dir / f"{name}.parquet", index=False)
    build = {"source_shas": shas, "rows": {n: len(t) for n, t in tables.items()}}
    (lake_dir / "_build.json").write_text(json.dumps(build, indent=2, sort_keys=True) + "\n")


def run(root: Path) -> dict[str, pd.DataFrame]:
    manifest = root / "data" / "manifest.json"
    raw_dir = root / ".cache" / "raw"
    fetch_all(manifest, raw_dir)
    tables = build_tables(raw_dir)
    shas = {s: e["sha"] for s, e in load_manifest(manifest).items()}
    write_lake(tables, root / "data" / "lake", shas)
    counts = reference_counts(tables)
    (root / "reports").mkdir(exist_ok=True)
    counts.to_csv(root / "reports" / "data_counts.csv", index=False, float_format="%.6f")
    return tables
