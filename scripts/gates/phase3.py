"""Phase 3 acceptance gate: forecast pipeline (KICKOFF Phase 3; SPEC §9, §10.2, §12).

Usage:
    make gate-3                          # full gate, including the online replay checks
    make gate-3 GATE_ARGS=--offline      # CI: skips the online checks; prints
                                         # "GATE 3: OFFLINE PASS", never "GATE 3: PASS"

Prints one PASS/FAIL/SKIP line per check and a final line. Exits 0 on PASS (or on
OFFLINE PASS with --offline). The online checks call `gh` and `git fetch`; everything
else is local, so CI runs the offline part.

CLI contract (SPEC §10.2):
  undercut forecast <season> <round> [--dry-run] [--root DIR] [--lake DIR]
      writes ROOT/forecasts/<season>/<round>-<circuit_key>.json and refuses (non-zero
      exit, file untouched) if that file already exists (SPEC §9.3, CLAUDE.md #4).
  undercut score <season> <round> [--root DIR] [--lake DIR]
      reads ROOT/forecasts/... and writes ROOT/scores/<season>/<round>-<circuit_key>.json.
  ROOT defaults to the repo, LAKE to ROOT/data/lake.

Forecast file (SPEC §9.2), exactly these top-level keys:
  schema_version (1), season, round, circuit_key, dry_run (bool), generated_utc (ISO-8601
  UTC), code_sha (40 hex), data_release (str), model_versions ({name: version}, at least
  M1, M2, M3, dp), valid_for ("dry"), data_cutoff_utc (ISO-8601 UTC, <= race start),
  wear_slope_s_per_lap ({compound: {p10, p50, p90}}, >= 2 dry compounds),
  stop_count ({p1, p2, p3plus}, sums to 1), p_sc, p_vsc (P(at least one) in [0, 1]),
  reference_car (strategy block + start_compound),
  drivers (list of strategy block + driver + start_compound).
  Strategy block, exactly: expected_time_s, stop_family_s ({"1","2","3"}: float or null),
  green_plan ([{lap, compound}]), pit_windows ([{stop, p10, p50, p90}] in laps),
  sc_reaction ({pit_under_sc_laps, pit_under_vsc_laps}), sc_option_value_s.

Score file (SPEC §9.4), exactly these top-level keys:
  schema_version (1), season, round, circuit_key, dry_run, generated_utc, code_sha,
  forecast_sha256 (sha256 of the forecast file bytes), in_scope (false if the race was
  wet), wear_slope ({compound: {realized_s_per_lap, hit, abs_error_s_per_lap}}),
  stop_count ({realized: {p1, p2, p3plus}, log_score, baseline_log_score}),
  sc and vsc ({occurred, p, brier}), pit_windows ({n_drivers, share_inside}),
  remaining_time_error_s ({"0.25", "0.5", "0.75"}).

Score definitions the gate recomputes from the lake (Race session of the scored race):
  * classified driver: max lap >= 0.9 * total_laps; stops = that driver's pit_stops rows.
  * stop category: <= 1 stop -> p1, 2 -> p2, >= 3 -> p3plus.
    log_score = mean over classified drivers of ln(max(p_category, 1e-12)).
    baseline_log_score: the same, with p = category frequency over classified drivers
    of dry races in 2022-2025 that started before the scored race.
  * sc/vsc: occurred = any neutralization of that type; brier = (p - occurred)^2.
  * pit_windows: top 10 = classified drivers whose position on their last lap is <= 10.
    A driver is inside when their number of stops equals the number of windows of their
    own driver block (reference_car if they have none) and stop k's lap lies in
    [p10_k, p90_k] for every k. share_inside = inside / n_drivers.
  * remaining_time_error_s equals remaining_time_medae_s of the M1 rows for this race
    in reports/lap_forecast_by_race.csv (SPEC §8 definitions).
  * wear_slope: hit == (p10 <= realized <= p90), abs_error == |realized - p50|.

Schedules ("keyed to the session times in sessions"): for every Race of the latest
season in the lake, in UTC: forecast.yml fires in [start - 23 h, start - 1 h],
ingest.yml in [start + 1 h, start + 4 h], score.yml in [start + 3 h, start + 30 h].
No workflow may fire more than 4 x (number of races) times a year (no blanket crons).

The gate is owned by the project owner. Do not edit it to make a check pass (CLAUDE.md #7).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())
LAKE = ROOT / "data" / "lake"
WORKFLOWS = ROOT / ".github" / "workflows"
APPEND_ONLY_SCRIPT = ROOT / "scripts" / "ci" / "forecast_append_only.py"

REPLAY_SEASON, REPLAY_ROUND = 2025, 24  # 2025 Abu Dhabi (SPEC §9.1); circuit checked below
REPLAY_CIRCUIT_NAME = "Yas Marina"
DRY = ("SOFT", "MEDIUM", "HARD")
CUTOFF_KEYS = ("0.25", "0.5", "0.75")
LAKE_TABLES = ("sessions", "laps", "stints", "neutralizations", "pit_stops", "circuits")
RACE_TABLES = ("laps", "stints", "neutralizations", "pit_stops")
FORECAST_TIMEOUT_S = 900
EPS = 1e-6

FORECAST_KEYS = {
    "schema_version", "season", "round", "circuit_key", "dry_run", "generated_utc", "code_sha",
    "data_release", "model_versions", "valid_for", "data_cutoff_utc", "wear_slope_s_per_lap",
    "stop_count", "p_sc", "p_vsc", "reference_car", "drivers",
}
STRATEGY_KEYS = {
    "expected_time_s", "stop_family_s", "green_plan", "pit_windows", "sc_reaction",
    "sc_option_value_s",
}
SCORE_KEYS = {
    "schema_version", "season", "round", "circuit_key", "dry_run", "generated_utc", "code_sha",
    "forecast_sha256", "in_scope", "wear_slope", "stop_count", "sc", "vsc", "pit_windows",
    "remaining_time_error_s",
}
# workflow -> window around race start, in hours
SCHEDULE_WINDOWS = {
    "forecast.yml": (-23.0, -1.0),
    "ingest.yml": (1.0, 4.0),
    "score.yml": (3.0, 30.0),
}
WRITE_ALLOWED = {"forecast.yml", "score.yml", "ingest.yml"}  # ingest uploads the lake asset


class CheckFailed(Exception):
    pass


class CheckSkipped(Exception):
    pass


@dataclass
class Result:
    cid: str
    title: str
    status: str
    detail: str = ""


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise CheckFailed(msg)


def run(cmd: list[str], timeout_s: int = 120, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout_s, check=False)


def tail(text: str, n: int = 6) -> str:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    return " | ".join(lines[-n:])


_cache: dict[str, Any] = {}
OFFLINE = False


def pd() -> Any:
    if "pd" not in _cache:
        _cache["pd"] = importlib.import_module("pandas")
    return _cache["pd"]


def yaml() -> Any:
    if "yaml" not in _cache:
        _cache["yaml"] = importlib.import_module("yaml")
    return _cache["yaml"]


def lake() -> dict[str, Any]:
    if "lake" not in _cache:
        tables = {}
        for name in LAKE_TABLES:
            path = LAKE / f"{name}.parquet"
            require(path.exists(), f"missing {path.relative_to(ROOT)}; run `make data`")
            tables[name] = pd().read_parquet(path)
        _cache["lake"] = tables
    return _cache["lake"]


def replay_race() -> Any:
    s = lake()["sessions"]
    r = s[(s["season"] == REPLAY_SEASON) & (s["round"] == REPLAY_ROUND) & (s["session_type"] == "Race")]
    require(len(r) == 1, f"no Race row for {REPLAY_SEASON} round {REPLAY_ROUND} in sessions")
    row = r.iloc[0]
    require(REPLAY_CIRCUIT_NAME in str(row["circuit_name"]),
            f"{REPLAY_SEASON} round {REPLAY_ROUND} is {row['circuit_name']}, not {REPLAY_CIRCUIT_NAME}")
    return row


def race_start(row: Any) -> dt.datetime:
    return pd().Timestamp(row["start_utc"]).to_pydatetime().astimezone(dt.timezone.utc)


def rel_forecast(season: int, rnd: int, ck: int) -> str:
    return f"forecasts/{season}/{rnd}-{ck}.json"


def rel_score(season: int, rnd: int, ck: int) -> str:
    return f"scores/{season}/{rnd}-{ck}.json"


def online() -> None:
    if OFFLINE:
        raise CheckSkipped("online check skipped (--offline)")


# ------------------------------------------------------------------ running the CLI


def cli(args: list[str], timeout_s: int = FORECAST_TIMEOUT_S) -> subprocess.CompletedProcess[str]:
    return run(["uv", "run", "undercut", *args], timeout_s=timeout_s)


def tmpdir() -> Path:
    if "tmp" not in _cache:
        _cache["tmp"] = Path(tempfile.mkdtemp(prefix="gate3-"))
    return _cache["tmp"]


def forecast_into(root: Path, lake_dir: Path = LAKE) -> tuple[Path, subprocess.CompletedProcess[str]]:
    row = replay_race()
    proc = cli(["forecast", str(REPLAY_SEASON), str(REPLAY_ROUND), "--dry-run",
                "--root", str(root), "--lake", str(lake_dir)])
    return root / rel_forecast(REPLAY_SEASON, REPLAY_ROUND, int(row["circuit_key"])), proc


def main_forecast() -> tuple[Path, dict[str, Any]]:
    """The replay forecast on the full lake, written once into a scratch root."""
    if "fc" not in _cache:
        root = tmpdir() / "root-a"
        path, proc = forecast_into(root)
        require(proc.returncode == 0, f"`undercut forecast` exit {proc.returncode}: {tail(proc.stderr or proc.stdout)}")
        require(path.is_file(), f"forecast not written to {path.relative_to(root)} under --root")
        _cache["fc"] = (path, json.loads(path.read_text()))
    return _cache["fc"]


def main_score() -> tuple[Path, dict[str, Any]]:
    if "sc" not in _cache:
        fpath, _ = main_forecast()
        root = fpath.parents[2]
        row = replay_race()
        proc = cli(["score", str(REPLAY_SEASON), str(REPLAY_ROUND), "--root", str(root), "--lake", str(LAKE)])
        require(proc.returncode == 0, f"`undercut score` exit {proc.returncode}: {tail(proc.stderr or proc.stdout)}")
        rel = rel_score(REPLAY_SEASON, REPLAY_ROUND, int(row["circuit_key"]))
        path = root / rel
        require(path.is_file(), f"score not written to {rel} under --root")
        _cache["sc"] = (path, json.loads(path.read_text()))
    return _cache["sc"]


# ------------------------------------------------------------------ schema validation


def is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def parse_utc(x: Any, what: str) -> dt.datetime:
    require(isinstance(x, str), f"{what} must be an ISO-8601 string")
    try:
        t = dt.datetime.fromisoformat(x.replace("Z", "+00:00"))
    except ValueError as e:
        raise CheckFailed(f"{what}={x!r} is not ISO-8601") from e
    require(t.tzinfo is not None and t.utcoffset() == dt.timedelta(0), f"{what} must be UTC")
    return t


def exact_keys(obj: Any, keys: set[str], what: str) -> None:
    require(isinstance(obj, dict), f"{what} must be an object")
    missing, extra = keys - set(obj), set(obj) - keys
    require(not missing and not extra, f"{what}: missing {sorted(missing)}, unexpected {sorted(extra)}")


def check_strategy(b: Any, what: str, total_laps: int, extra: set[str]) -> None:
    exact_keys(b, STRATEGY_KEYS | extra, what)
    require(b["start_compound"] in DRY, f"{what}.start_compound {b['start_compound']!r} not dry")
    require(is_num(b["expected_time_s"]) and b["expected_time_s"] > 0, f"{what}.expected_time_s")
    exact_keys(b["stop_family_s"], {"1", "2", "3"}, f"{what}.stop_family_s")
    fams = [v for v in b["stop_family_s"].values() if v is not None]
    require(bool(fams) and all(is_num(v) for v in fams), f"{what}.stop_family_s needs numbers (null if infeasible)")
    require(b["expected_time_s"] <= min(fams) + EPS, f"{what}: closed-loop time above the best stop family")
    require(is_num(b["sc_option_value_s"]) and b["sc_option_value_s"] >= -EPS, f"{what}.sc_option_value_s < 0")
    plan = b["green_plan"]
    require(isinstance(plan, list) and len(plan) > 0, f"{what}.green_plan must be a non-empty list")
    laps = []
    for s in plan:
        exact_keys(s, {"lap", "compound"}, f"{what}.green_plan[]")
        require(is_int(s["lap"]) and 2 <= s["lap"] <= total_laps, f"{what}.green_plan lap {s['lap']}")
        require(s["compound"] in DRY, f"{what}.green_plan compound {s['compound']!r}")
        laps.append(s["lap"])
    require(laps == sorted(set(laps)), f"{what}.green_plan laps not strictly increasing")
    used = {b["start_compound"], *(s["compound"] for s in plan)}
    require(len(used) >= 2, f"{what}.green_plan uses a single dry compound")
    wins = b["pit_windows"]
    require(isinstance(wins, list) and len(wins) > 0, f"{what}.pit_windows must be a non-empty list")
    for k, w in enumerate(wins, start=1):
        exact_keys(w, {"stop", "p10", "p50", "p90"}, f"{what}.pit_windows[]")
        require(w["stop"] == k, f"{what}.pit_windows stops must be numbered 1..n")
        require(all(is_int(w[q]) for q in ("p10", "p50", "p90")), f"{what}.pit_windows must be integer laps")
        require(1 <= w["p10"] <= w["p50"] <= w["p90"] <= total_laps, f"{what}.pit_windows stop {k} out of order")
    react = b["sc_reaction"]
    exact_keys(react, {"pit_under_sc_laps", "pit_under_vsc_laps"}, f"{what}.sc_reaction")
    for key, v in react.items():
        require(isinstance(v, list) and all(is_int(x) and 2 <= x <= total_laps for x in v)
                and v == sorted(set(v)), f"{what}.sc_reaction.{key} must be sorted unique laps in 2..N")


def check_forecast(f: Any, total_laps: int, start: dt.datetime) -> None:
    exact_keys(f, FORECAST_KEYS, "forecast")
    require(f["schema_version"] == 1, "schema_version must be 1")
    row = replay_race()
    require((f["season"], f["round"], f["circuit_key"]) == (REPLAY_SEASON, REPLAY_ROUND, int(row["circuit_key"])),
            "season/round/circuit_key do not match the race")
    require(f["dry_run"] is True, "a --dry-run forecast must say dry_run: true")
    parse_utc(f["generated_utc"], "generated_utc")
    require(isinstance(f["code_sha"], str) and re.fullmatch(r"[0-9a-f]{40}", f["code_sha"]) is not None,
            "code_sha must be a 40-hex git SHA")
    require(isinstance(f["data_release"], str) and bool(f["data_release"].strip()), "data_release empty")
    mv = f["model_versions"]
    require(isinstance(mv, dict) and {"M1", "M2", "M3", "dp"} <= set(mv)
            and all(isinstance(v, str) and v for v in mv.values()), "model_versions needs M1, M2, M3, dp strings")
    require(f["valid_for"] == "dry", "valid_for must be 'dry'")
    cut = parse_utc(f["data_cutoff_utc"], "data_cutoff_utc")
    require(cut <= start, f"data_cutoff_utc {cut} is after the race start {start}")
    ws = f["wear_slope_s_per_lap"]
    require(isinstance(ws, dict) and len(ws) >= 2 and set(ws) <= set(DRY), "wear_slope_s_per_lap: >= 2 dry compounds")
    for c, q in ws.items():
        exact_keys(q, {"p10", "p50", "p90"}, f"wear_slope_s_per_lap.{c}")
        require(all(is_num(q[k]) for k in q) and q["p10"] <= q["p50"] <= q["p90"], f"wear_slope {c} quantiles out of order")
    sc = f["stop_count"]
    exact_keys(sc, {"p1", "p2", "p3plus"}, "stop_count")
    require(all(is_num(v) and 0 <= v <= 1 for v in sc.values()) and abs(sum(sc.values()) - 1) <= EPS,
            "stop_count probabilities must lie in [0, 1] and sum to 1")
    for k in ("p_sc", "p_vsc"):
        require(is_num(f[k]) and 0 <= f[k] <= 1, f"{k} must be in [0, 1]")
    check_strategy(f["reference_car"], "reference_car", total_laps, {"start_compound"})
    drivers = f["drivers"]
    require(isinstance(drivers, list), "drivers must be a list")
    codes = [d.get("driver") if isinstance(d, dict) else None for d in drivers]
    require(len(codes) == len(set(codes)), "duplicate drivers")
    for d in drivers:
        check_strategy(d, f"drivers[{d.get('driver')}]", total_laps, {"driver", "start_compound"})


def strip_volatile(f: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in f.items() if k not in {"generated_utc", "data_release"}}


# ------------------------------------------------------------------ checks: CLI and forecast


def c_cli_help() -> str:
    fp = cli(["forecast", "--help"], 120)
    require(fp.returncode == 0, f"`undercut forecast --help` exit {fp.returncode}: {tail(fp.stderr)}")
    for flag in ("--dry-run", "--root", "--lake"):
        require(flag in fp.stdout, f"`undercut forecast` lacks {flag}")
    sp = cli(["score", "--help"], 120)
    require(sp.returncode == 0, f"`undercut score --help` exit {sp.returncode}: {tail(sp.stderr)}")
    for flag in ("--root", "--lake"):
        require(flag in sp.stdout, f"`undercut score` lacks {flag}")
    return "forecast and score subcommands with --dry-run/--root/--lake"


def c_forecast_schema() -> str:
    path, f = main_forecast()
    row = replay_race()
    check_forecast(f, int(row["total_laps"]), race_start(row))
    return f"{path.name}: §9.2 keys exact, {len(f['drivers'])} drivers + reference car"


def c_forecast_deterministic() -> str:
    _, a = main_forecast()
    path, proc = forecast_into(tmpdir() / "root-b")
    require(proc.returncode == 0, f"second forecast run failed: {tail(proc.stderr)}")
    b = json.loads(path.read_text())
    require(strip_volatile(a) == strip_volatile(b), "two runs on the same lake differ (unseeded randomness?)")
    return "two runs identical apart from generated_utc"


def c_forecast_no_leak() -> str:
    """Remove the race itself and everything after it from the lake: the forecast must not move."""
    row = replay_race()
    here = REPLAY_SEASON * 100 + REPLAY_ROUND
    tl = tmpdir() / "lake-truncated"
    tl.mkdir(parents=True, exist_ok=True)
    for name in LAKE_TABLES:
        df = lake()[name].copy()
        if "round" in df.columns:
            order = df["season"] * 100 + df["round"]
            keep = order <= here
            if name in RACE_TABLES:
                keep &= ~((order == here) & (df["session_type"] == "Race"))
            df = df.loc[keep].copy()
            if name == "sessions":  # the race's own outcome flag must not be read
                m = (df["season"] == REPLAY_SEASON) & (df["round"] == REPLAY_ROUND) & (df["session_type"] == "Race")
                df.loc[m, "is_wet"] = ~df.loc[m, "is_wet"].astype(bool)
        df.to_parquet(tl / f"{name}.parquet", index=False)
    if (LAKE / "_build.json").exists():
        shutil.copy(LAKE / "_build.json", tl / "_build.json")
    _, full = main_forecast()
    path, proc = forecast_into(tmpdir() / "root-trunc", tl)
    require(proc.returncode == 0, f"forecast on the truncated lake failed: {tail(proc.stderr)}")
    cut = json.loads(path.read_text())
    a, b = strip_volatile(full), strip_volatile(cut)
    diff = sorted(k for k in a if a.get(k) != b.get(k))
    require(not diff, f"forecast changed when the race and later events were removed: {diff}")
    return f"identical without race {REPLAY_SEASON}-{REPLAY_ROUND} (circuit {int(row['circuit_key'])}) and later events"


def c_no_overwrite() -> str:
    path, _ = main_forecast()
    before = path.read_bytes()
    _, proc = forecast_into(path.parents[2])
    require(proc.returncode != 0, "`undercut forecast` overwrote an existing forecast file (exit 0)")
    require(path.read_bytes() == before, "existing forecast file was modified")
    return "refuses to overwrite; file untouched"


# ------------------------------------------------------------------ checks: score


def classified(race_laps: Any, total: int) -> Any:
    last = race_laps.sort_values("lap").groupby("driver").tail(1)
    return last[last["lap"] >= 0.9 * total]


def category(n: int) -> str:
    return "p1" if n <= 1 else "p2" if n == 2 else "p3plus"


def race_frames(season: int, rnd: int) -> tuple[Any, Any, Any]:
    L = lake()

    def sel(df: Any) -> Any:
        return df[(df["season"] == season) & (df["round"] == rnd) & (df["session_type"] == "Race")]

    return sel(L["laps"]), sel(L["pit_stops"]), sel(L["neutralizations"])


def c_score_schema() -> str:
    _, s = main_score()
    fpath, f = main_forecast()
    exact_keys(s, SCORE_KEYS, "score")
    require(s["schema_version"] == 1, "schema_version must be 1")
    require((s["season"], s["round"], s["circuit_key"]) == (f["season"], f["round"], f["circuit_key"]),
            "race keys differ from the forecast")
    require(s["dry_run"] is True, "score of a dry-run forecast must say dry_run: true")
    parse_utc(s["generated_utc"], "generated_utc")
    require(s["forecast_sha256"] == hashlib.sha256(fpath.read_bytes()).hexdigest(),
            "forecast_sha256 != sha256 of the forecast file")
    row = replay_race()
    require(s["in_scope"] is (not bool(row["is_wet"])), "in_scope must be false exactly when the race was wet")
    exact_keys(s["wear_slope"], set(f["wear_slope_s_per_lap"]), "score.wear_slope")
    for c, w in s["wear_slope"].items():
        exact_keys(w, {"realized_s_per_lap", "hit", "abs_error_s_per_lap"}, f"wear_slope.{c}")
        if w["realized_s_per_lap"] is None:
            require(w["hit"] is None and w["abs_error_s_per_lap"] is None,
                    f"wear_slope.{c}: null realized needs null hit/error")
            continue
        q = f["wear_slope_s_per_lap"][c]
        r = w["realized_s_per_lap"]
        require(is_num(r), f"wear_slope.{c}.realized must be a number")
        require(w["hit"] is (q["p10"] <= r <= q["p90"]), f"wear_slope.{c}.hit inconsistent with the interval")
        require(is_num(w["abs_error_s_per_lap"]) and abs(w["abs_error_s_per_lap"] - abs(r - q["p50"])) <= EPS,
                f"wear_slope.{c}.abs_error != |realized - p50|")
    n_real = sum(w["realized_s_per_lap"] is not None for w in s["wear_slope"].values())
    require(n_real >= 1, "no compound has a realized wear slope")
    return f"§9.4 keys exact, forecast hash matches, {n_real} realized wear slopes consistent"


def c_score_stop_counts() -> str:
    _, s = main_score()
    _, f = main_forecast()
    row = replay_race()
    laps, stops, _ = race_frames(REPLAY_SEASON, REPLAY_ROUND)
    cls = classified(laps, int(row["total_laps"]))
    n_stops = stops.groupby("driver").size()
    cats = [category(int(n_stops.get(d, 0))) for d in cls["driver"]]
    require(len(cats) > 0, "no classified drivers")
    realized = {k: cats.count(k) for k in ("p1", "p2", "p3plus")}
    exact_keys(s["stop_count"], {"realized", "log_score", "baseline_log_score"}, "score.stop_count")
    require(s["stop_count"]["realized"] == realized, f"realized {s['stop_count']['realized']} != {realized}")
    ls = float(np.mean([math.log(max(f["stop_count"][c], 1e-12)) for c in cats]))
    require(abs(s["stop_count"]["log_score"] - ls) <= EPS, f"log_score {s['stop_count']['log_score']} != {ls:.6f}")
    ses = lake()["sessions"]
    hist = ses[(ses["session_type"] == "Race") & (~ses["is_wet"].astype(bool)) & ses["season"].between(2022, 2025)
               & (ses["start_utc"] < row["start_utc"])]
    counts = {"p1": 0, "p2": 0, "p3plus": 0}
    for h in hist.itertuples():
        hl, hs, _ = race_frames(int(h.season), int(h.round))
        hn = hs.groupby("driver").size()
        for d in classified(hl, int(h.total_laps))["driver"]:
            counts[category(int(hn.get(d, 0)))] += 1
    tot = sum(counts.values())
    require(tot > 0, "no historical classified drivers")
    base = float(np.mean([math.log(max(counts[c] / tot, 1e-12)) for c in cats]))
    require(abs(s["stop_count"]["baseline_log_score"] - base) <= EPS,
            f"baseline_log_score {s['stop_count']['baseline_log_score']} != {base:.6f} ({len(hist)} earlier dry races)")
    return f"log score {ls:.3f} vs baseline {base:.3f} over {len(cats)} classified drivers"


def c_score_sc_brier() -> str:
    _, s = main_score()
    _, f = main_forecast()
    _, _, neut = race_frames(REPLAY_SEASON, REPLAY_ROUND)
    notes = []
    for key, typ, p in (("sc", "SC", f["p_sc"]), ("vsc", "VSC", f["p_vsc"])):
        exact_keys(s[key], {"occurred", "p", "brier"}, f"score.{key}")
        occ = bool((neut["type"] == typ).any())
        require(s[key]["occurred"] is occ, f"{key}.occurred should be {occ}")
        require(is_num(s[key]["p"]) and abs(s[key]["p"] - p) <= EPS, f"{key}.p differs from the forecast")
        require(is_num(s[key]["brier"]) and abs(s[key]["brier"] - (p - occ) ** 2) <= EPS,
                f"{key}.brier != (p - occurred)^2")
        notes.append(f"{typ} {'yes' if occ else 'no'} brier {s[key]['brier']:.3f}")
    return ", ".join(notes)


def c_score_pit_windows() -> str:
    _, s = main_score()
    _, f = main_forecast()
    row = replay_race()
    laps, stops, _ = race_frames(REPLAY_SEASON, REPLAY_ROUND)
    cls = classified(laps, int(row["total_laps"]))
    top = cls[cls["position"].notna() & (cls["position"] <= 10)]
    blocks = {d["driver"]: d for d in f["drivers"]}
    inside = 0
    for d in top["driver"]:
        wins = (blocks.get(d) or f["reference_car"])["pit_windows"]
        dl = sorted(int(x) for x in stops.loc[stops["driver"] == d, "lap"])
        if len(dl) == len(wins) and all(w["p10"] <= lap <= w["p90"] for w, lap in zip(wins, dl)):
            inside += 1
    n = len(top)
    require(n > 0, "no top-10 finishers found")
    exact_keys(s["pit_windows"], {"n_drivers", "share_inside"}, "score.pit_windows")
    require(s["pit_windows"]["n_drivers"] == n, f"n_drivers {s['pit_windows']['n_drivers']} != {n}")
    require(is_num(s["pit_windows"]["share_inside"]) and abs(s["pit_windows"]["share_inside"] - inside / n) <= EPS,
            f"share_inside {s['pit_windows']['share_inside']} != {inside}/{n}")
    return f"{inside}/{n} top-10 finishers inside their windows"


def c_score_remaining() -> str:
    _, s = main_score()
    path = ROOT / "reports" / "lap_forecast_by_race.csv"
    require(path.is_file(), "reports/lap_forecast_by_race.csv missing; run `make eval`")
    df = pd().read_csv(path)
    m1 = df[(df["season"] == REPLAY_SEASON) & (df["round"] == REPLAY_ROUND) & (df["model"] == "M1")]
    exact_keys(s["remaining_time_error_s"], set(CUTOFF_KEYS), "score.remaining_time_error_s")
    for k in CUTOFF_KEYS:
        ref = m1.loc[np.isclose(m1["cutoff"], float(k)), "remaining_time_medae_s"]
        require(len(ref) == 1, f"no M1 row at cutoff {k} for the race in reports/")
        v = s["remaining_time_error_s"][k]
        require(is_num(v) and abs(v - float(ref.iloc[0])) <= EPS, f"cutoff {k}: {v} != reports value {float(ref.iloc[0]):.6f}")
    return "matches reports/lap_forecast_by_race.csv (M1) at 25/50/75%"


# ------------------------------------------------------------------ checks: workflows


def workflow(name: str) -> dict[str, Any]:
    path = WORKFLOWS / name
    require(path.is_file(), f".github/workflows/{name} missing")
    text = path.read_text()
    doc = yaml().safe_load(text)
    require(isinstance(doc, dict), f"{name} is not a YAML mapping")
    on = doc.get("on", doc.get(True))  # PyYAML reads the bare key `on` as True
    require(isinstance(on, dict), f"{name}: `on:` must be a mapping")
    return {"doc": doc, "on": on, "text": text}


def c_workflow_triggers() -> str:
    for name in SCHEDULE_WINDOWS:
        sched = workflow(name)["on"].get("schedule")
        require(isinstance(sched, list) and len(sched) > 0, f"{name} has no schedule")
    fc = workflow("forecast.yml")["on"].get("workflow_dispatch")
    require(isinstance(fc, dict) and {"season", "round", "dry_run"} <= set(fc.get("inputs") or {}),
            "forecast.yml needs workflow_dispatch inputs season, round, dry_run")
    sc = workflow("score.yml")["on"].get("workflow_dispatch")
    require(isinstance(sc, dict) and {"season", "round"} <= set(sc.get("inputs") or {}),
            "score.yml needs workflow_dispatch inputs season, round")
    for name, cmd in (("forecast.yml", "undercut forecast"), ("score.yml", "undercut score")):
        require(cmd in workflow(name)["text"], f"{name} does not run `{cmd}`")
    t = workflow("forecast.yml")["text"].lower()
    require("sha256" in t and "release" in t and "tag" in t,
            "forecast.yml must tag, create a release and put the SHA-256 in its notes")
    return "ingest/forecast/score scheduled; forecast and score dispatchable"


def c_workflow_hygiene() -> str:
    names = sorted(p.name for p in WORKFLOWS.glob("*.yml"))
    require(len(names) > 0, "no workflows")
    for name in names:
        text = (WORKFLOWS / name).read_text()
        for m in re.finditer(r"uses:\s*([^\s#]+)", text):
            ref = m.group(1)
            if ref.startswith("./"):
                continue
            require(re.search(r"@[0-9a-f]{40}$", ref) is not None, f"{name}: `{ref}` not pinned to a commit SHA")
        doc = yaml().safe_load(text)
        perms = [doc.get("permissions")] + [j.get("permissions") for j in (doc.get("jobs") or {}).values()]
        require(any(p is not None for p in perms), f"{name}: no permissions: block")
        writes = any((isinstance(p, dict) and p.get("contents") == "write") or p == "write-all" for p in perms)
        require(not writes or name in WRITE_ALLOWED, f"{name}: contents: write outside forecast/score/ingest")
    return f"{len(names)} workflows: actions SHA-pinned, explicit permissions"


def cron_field(spec: str, lo: int, hi: int) -> set[int]:
    out: set[int] = set()
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/")
            step = int(s)
        if part == "*":
            a, b = lo, hi
        elif "-" in part:
            a, b = (int(x) for x in part.split("-"))
        else:
            a = b = int(part)
            if step != 1:
                b = hi
        out.update(range(a, b + 1, step))
    return out


@dataclass
class Cron:
    """minute hour day-of-month month day-of-week, UTC (GitHub Actions semantics)."""

    minute: set[int]
    hour: set[int]
    dom: set[int]
    month: set[int]
    dow: set[int]
    dom_star: bool
    dow_star: bool

    @staticmethod
    def parse(expr: str) -> Cron:
        f = expr.split()
        require(len(f) == 5, f"cron {expr!r} must have 5 fields")
        dow = {d % 7 for d in cron_field(f[4], 0, 7)}
        return Cron(cron_field(f[0], 0, 59), cron_field(f[1], 0, 23), cron_field(f[2], 1, 31),
                    cron_field(f[3], 1, 12), dow, f[2] == "*", f[4] == "*")

    def day_ok(self, d: dt.date) -> bool:
        if d.month not in self.month:
            return False
        dom_ok = d.day in self.dom
        dow_ok = (d.isoweekday() % 7) in self.dow
        if self.dom_star or self.dow_star:
            return dom_ok and dow_ok
        return dom_ok or dow_ok

    def fires_in(self, a: dt.datetime, b: dt.datetime) -> bool:
        t = a.replace(second=0, microsecond=0)
        if t < a:
            t += dt.timedelta(minutes=1)
        while t <= b:
            if self.day_ok(t.date()) and t.hour in self.hour and t.minute in self.minute:
                return True
            t += dt.timedelta(minutes=1)
        return False

    def fires_per_year(self, year: int) -> int:
        d, n = dt.date(year, 1, 1), 0
        while d.year == year:
            if self.day_ok(d):
                n += len(self.hour) * len(self.minute)
            d += dt.timedelta(days=1)
        return n


def c_schedules_keyed() -> str:
    s = lake()["sessions"]
    races = s[s["session_type"] == "Race"]
    season = int(races["season"].max())
    races = races[(races["season"] == season) & races["start_utc"].notna()]
    require(len(races) > 0, f"no {season} races with start times")
    notes = []
    for name, (lo_h, hi_h) in SCHEDULE_WINDOWS.items():
        crons = [Cron.parse(str(e.get("cron", ""))) for e in workflow(name)["on"]["schedule"]]
        per_year = sum(c.fires_per_year(season) for c in crons)
        require(per_year <= 4 * len(races),
                f"{name} fires {per_year} times in {season}: blanket schedule, not keyed to races")
        missed = []
        for r in races.itertuples():
            start = race_start(r._asdict()).replace(tzinfo=None)
            a, b = start + dt.timedelta(hours=lo_h), start + dt.timedelta(hours=hi_h)
            if not any(c.fires_in(a, b) for c in crons):
                missed.append(f"R{r.round}")
        require(not missed, f"{name}: no run in [{lo_h:+.0f} h, {hi_h:+.0f} h] of race start for {season} {missed}")
        notes.append(f"{name} {per_year}/yr")
    return f"all {len(races)} {season} races covered: " + ", ".join(notes)


# ------------------------------------------------------------------ checks: append-only guard


def c_append_only() -> str:
    require(APPEND_ONLY_SCRIPT.is_file(), f"{APPEND_ONLY_SCRIPT.relative_to(ROOT)} missing")
    ci = (WORKFLOWS / "ci.yml").read_text() if (WORKFLOWS / "ci.yml").is_file() else ""
    require("forecast_append_only" in ci, "ci.yml does not run scripts/ci/forecast_append_only.py")
    repo = tmpdir() / "append-only-repo"
    repo.mkdir(parents=True, exist_ok=True)

    def git(*a: str) -> str:
        p = run(["git", "-c", "user.name=gate", "-c", "user.email=gate@example.invalid",
                 "-c", "commit.gpgsign=false", *a], 60, repo)
        require(p.returncode == 0, f"git {' '.join(a)}: {tail(p.stderr)}")
        return p.stdout.strip()

    def commit(msg: str) -> str:
        git("add", "-A")
        git("commit", "-q", "--allow-empty", "-m", msg)
        return git("rev-parse", "HEAD")

    def guard(base: str, head: str) -> int:
        return run([sys.executable, str(APPEND_ONLY_SCRIPT), "--base", base, "--head", head], 60, repo).returncode

    git("init", "-q")
    fdir = repo / "forecasts" / "2099"
    fdir.mkdir(parents=True)
    (fdir / "1-1.json").write_text('{"a": 1}\n')
    base = commit("base")
    (fdir / "2-2.json").write_text('{"b": 2}\n')
    (repo / "README.md").write_text("x\n")
    added = commit("add")
    require(guard(base, added) == 0, "guard rejected a PR that only adds a forecast file")
    (fdir / "1-1.json").write_text('{"a": 2}\n')
    edited = commit("edit")
    require(guard(added, edited) != 0, "guard accepted an edit to an existing forecast file")
    (fdir / "2-2.json").unlink()
    deleted = commit("delete")
    require(guard(edited, deleted) != 0, "guard accepted deleting a forecast file")
    git("mv", "forecasts/2099/1-1.json", "forecasts/2099/9-9.json")
    renamed = commit("rename")
    require(guard(deleted, renamed) != 0, "guard accepted renaming a forecast file")

    p = run(["uv", "run", "pytest", "-q", "-rA", "-k", "append_only", "-p", "no:cacheprovider"], 300)
    passed = re.findall(r"^PASSED \S*append_only\S*", p.stdout, re.M)
    require(p.returncode == 0 and len(passed) > 0, "need a passing pytest test named *append_only* proving the guard")
    return f"add ok; edit, delete, rename rejected; {len(passed)} pytest test(s) prove it"


def c_make(target: str) -> Callable[[], str]:
    def check() -> str:
        p = run(["make", target], 1200)
        require(p.returncode == 0, f"exit {p.returncode}: {tail(p.stdout + p.stderr)}")
        return "exit 0"

    return check


# ------------------------------------------------------------------ checks: online replay


def gh_json(args: list[str]) -> Any:
    require(shutil.which("gh") is not None, "gh CLI not installed")
    p = run(["gh", *args], 120)
    require(p.returncode == 0, f"gh {' '.join(args[:3])}: {tail(p.stderr)}")
    return json.loads(p.stdout or "null")


def replay_tag() -> str:
    return f"forecast-{REPLAY_SEASON}-{REPLAY_ROUND}"


def c_replay_runs() -> str:
    online()
    first: dict[str, str] = {}
    last: dict[str, str] = {}
    for wf in ("forecast.yml", "score.yml"):
        runs = gh_json(["run", "list", "--workflow", wf, "--event", "workflow_dispatch", "--status", "success",
                        "--limit", "50", "--json", "databaseId,createdAt"])
        require(bool(runs), f"no successful workflow_dispatch run of {wf}")
        first[wf] = min(r["createdAt"] for r in runs)
        last[wf] = max(r["createdAt"] for r in runs)
    require(last["score.yml"] >= first["forecast.yml"], "no score run after a forecast run")
    return f"forecast {first['forecast.yml']}, score {last['score.yml']}"


def c_replay_release() -> str:
    online()
    row = replay_race()
    tag = replay_tag()
    p = run(["git", "fetch", "-q", "--force", "origin", f"refs/tags/{tag}:refs/tags/{tag}"], 120)
    require(p.returncode == 0, f"tag {tag} not on origin: {tail(p.stderr)}")
    rel = rel_forecast(REPLAY_SEASON, REPLAY_ROUND, int(row["circuit_key"]))
    show = subprocess.run(["git", "show", f"{tag}:{rel}"], cwd=ROOT, capture_output=True, check=False)
    require(show.returncode == 0, f"{rel} not in the tagged commit")
    f = json.loads(show.stdout)
    check_forecast(f, int(row["total_laps"]), race_start(row))
    digest = hashlib.sha256(show.stdout).hexdigest()
    release = gh_json(["release", "view", tag, "--json", "body,tagName"])
    require(digest in (release.get("body") or ""), f"release {tag} notes lack the file's SHA-256 {digest[:12]}")
    _cache["replay_digest"] = digest
    return f"tag {tag}, release notes carry sha256 {digest[:12]}, file passes §9.2"


def c_replay_score() -> str:
    online()
    row = replay_race()
    digest = _cache.get("replay_digest")
    require(digest is not None, "release check did not pass")
    p = run(["git", "fetch", "-q", "origin"], 120)
    require(p.returncode == 0, f"git fetch origin: {tail(p.stderr)}")
    rel = rel_score(REPLAY_SEASON, REPLAY_ROUND, int(row["circuit_key"]))
    refs = run(["git", "for-each-ref", "--format=%(refname)", "refs/remotes/origin"]).stdout.split()
    for ref in refs:
        show = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=ROOT, capture_output=True, check=False)
        if show.returncode != 0:
            continue
        s = json.loads(show.stdout)
        exact_keys(s, SCORE_KEYS, f"{ref}:{rel}")
        require(s["forecast_sha256"] == digest, f"{ref}:{rel} scores a different forecast")
        require(s["dry_run"] is True, "replay score must say dry_run: true")
        return f"{rel} on {ref.removeprefix('refs/remotes/')} scores the released forecast"
    raise CheckFailed(f"{rel} not found on any origin branch")


# ------------------------------------------------------------------ main


def main() -> int:
    global OFFLINE
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="skip the online replay checks (CI)")
    OFFLINE = ap.parse_args().offline

    checks: list[tuple[str, str, Callable[[], str]]] = [
        ("3.01", "CLI: undercut forecast / score (§10.2)", c_cli_help),
        ("3.02", "replay forecast matches §9.2 exactly", c_forecast_schema),
        ("3.03", "forecast is deterministic", c_forecast_deterministic),
        ("3.04", "forecast uses only data from before the race (§9.1)", c_forecast_no_leak),
        ("3.05", "forecast never overwrites an existing file (§9.3)", c_no_overwrite),
        ("3.06", "score matches §9.4 exactly; hash and wear slopes", c_score_schema),
        ("3.07", "score: stop-count log score and baseline", c_score_stop_counts),
        ("3.08", "score: SC/VSC Brier", c_score_sc_brier),
        ("3.09", "score: pit-window share of top 10", c_score_pit_windows),
        ("3.10", "score: remaining-time error at 25/50/75%", c_score_remaining),
        ("3.11", "workflows: schedules and workflow_dispatch", c_workflow_triggers),
        ("3.12", "workflows: SHA-pinned, explicit permissions (§12)", c_workflow_hygiene),
        ("3.13", "schedules keyed to race times in sessions", c_schedules_keyed),
        ("3.14", "CI rejects edits to existing forecast files (§9.3)", c_append_only),
        ("3.15", "`make lint` passes", c_make("lint")),
        ("3.16", "`make test` passes", c_make("test")),
        ("3.17", "online: dispatch replay runs of forecast and score", c_replay_runs),
        ("3.18", "online: tag + release with SHA-256 for 2025 Abu Dhabi", c_replay_release),
        ("3.19", "online: score of the released replay forecast", c_replay_score),
    ]

    results: list[Result] = []
    try:
        for cid, title, fn in checks:
            try:
                results.append(Result(cid, title, "PASS", fn()))
            except CheckSkipped as e:
                results.append(Result(cid, title, "SKIP", str(e)))
            except CheckFailed as e:
                results.append(Result(cid, title, "FAIL", str(e)))
            except Exception as e:  # noqa: BLE001 - a crashing check is a failing check
                results.append(Result(cid, title, "FAIL", f"{type(e).__name__}: {e}"))
            r = results[-1]
            print(f"{r.status:<4} {r.cid} {r.title}" + (f" — {r.detail}" if r.detail else ""), flush=True)
    finally:
        if "tmp" in _cache:
            shutil.rmtree(_cache["tmp"], ignore_errors=True)

    n_fail = sum(r.status == "FAIL" for r in results)
    n_skip = sum(r.status == "SKIP" for r in results)
    n_pass = sum(r.status == "PASS" for r in results)
    if OFFLINE:
        ok = n_fail == 0
        print(f"GATE 3: {'OFFLINE PASS' if ok else 'FAIL'} ({n_pass}/{len(results)} checks passed, {n_skip} skipped)")
        return 0 if ok else 1
    passed = n_fail == 0 and n_skip == 0
    print(f"GATE 3: {'PASS' if passed else 'FAIL'} ({n_pass}/{len(results)} checks passed)")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
