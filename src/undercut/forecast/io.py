"""Reading and writing forecast and score files. Forecast files are append-only (SPEC §9.3)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from undercut.forecast.build import dump_json


def forecast_path(root: Path, season: int, rnd: int, circuit_key: int) -> Path:
    return root / "forecasts" / str(season) / f"{rnd}-{circuit_key}.json"


def score_path(root: Path, season: int, rnd: int, circuit_key: int) -> Path:
    return root / "scores" / str(season) / f"{rnd}-{circuit_key}.json"


def write_new(path: Path, obj: dict[str, Any]) -> bytes:
    """Create ``path`` with ``obj``; refuse if it exists (mode ``x``). Returns the bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = dump_json(obj).encode()
    with path.open("xb") as fh:
        fh.write(data)
    return data


def read_forecast(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    return json.loads(raw), raw
