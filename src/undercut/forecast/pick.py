"""Pick the race a scheduled workflow should act on (SPEC §9.1).

``forecast``: the next race starting within ``LOOKAHEAD_H`` hours that has no forecast yet.
``score``: the latest race that started within ``LOOKBACK_H`` hours and has a forecast but
no score. Prints ``<season> <round>`` and exits 0, or prints nothing and exits 0 when
there is nothing to do.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import pandas as pd

from undercut.eval.metrics import tuples_of

LOOKAHEAD_H = 30.0
LOOKBACK_H = 48.0


def pick_race(
    sessions: pd.DataFrame, mode: str, now: dt.datetime, root: Path
) -> tuple[int, int] | None:
    races = sessions[(sessions["session_type"] == "Race") & sessions["start_utc"].notna()]
    for r in tuples_of(races.sort_values("start_utc")):
        start = pd.Timestamp(r.start_utc).to_pydatetime()
        hours = (start - now).total_seconds() / 3600.0
        stem = f"{int(r.round)}-{int(r.circuit_key)}.json"
        fpath = root / "forecasts" / str(int(r.season)) / stem
        spath = root / "scores" / str(int(r.season)) / stem
        if mode == "forecast" and 0.0 < hours <= LOOKAHEAD_H and not fpath.exists():
            return int(r.season), int(r.round)
        if (
            mode == "score"
            and -LOOKBACK_H <= hours <= 0.0
            and fpath.exists()
            and not spath.exists()
        ):
            return int(r.season), int(r.round)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("forecast", "score"))
    ap.add_argument("--lake", type=Path, default=Path("data/lake"))
    ap.add_argument("--root", type=Path, default=Path.cwd())
    args = ap.parse_args()
    sessions = pd.read_parquet(args.lake / "sessions.parquet")
    found = pick_race(sessions, args.mode, dt.datetime.now(dt.UTC), args.root)
    if found:
        sys.stdout.write(f"{found[0]} {found[1]}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
