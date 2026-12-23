"""`make eval`: run the backtest and write reports/ (SPEC §8).

I/O lives here. Every number in reports/summary.md and reports/era_shift.md is read back
from a CSV written by this module (CLAUDE.md #1).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from undercut.eval import hazard as hazard_eval
from undercut.eval.backtest import (
    ModelsAPI,
    PriorMode,
    PriorsCache,
    forecast_race,
    load_lake,
    load_models_api,
    race_laps,
    target_laps,
    total_laps,
)
from undercut.eval.gallery import build_gallery, write_gallery_md
from undercut.eval.metrics import (
    conformal_scale,
    covered,
    covered_scaled,
    join_targets,
    score_laps,
    standardized_abs_residuals,
    tuples_of,
)
from undercut.types import CUTOFFS, LAP_MODELS, FloatArray, Lake, RaceKey, cutoff_lap

LOG = logging.getLogger(__name__)
EVAL_SEASONS = (2024, 2025, 2026)
ERA_SETTINGS: dict[str, tuple[PriorMode, str]] = {
    "a": ("pre2026", "priors from 2022-2025 only"),
    "b": ("default", "priors updated race by race through 2026"),
    "c": ("none", "in-race updating only (vague shared priors)"),
}
LAP_COLUMNS = (
    "season",
    "round",
    "circuit_key",
    "cutoff",
    "model",
    "n_laps",
    "lap_rmse_s",
    "remaining_time_medae_s",
    "crps_s",
    "covered_50",
    "covered_80",
    "coverage_80_raw",
)
# Last digits of solves and matrix products change with the BLAS (on macOS, with the OS), by up
# to 8e-8 s on M1 remaining time, so 6 decimals was not byte-stable. Not fewer than 5: gate 2
# compares M0 with rtol 1e-5. The first pass makes exact ties round the same way every time.
SNAP_DECIMALS = 9
ROUND_DECIMALS = 5


def eval_races(lake: Lake, seasons: Sequence[int] = EVAL_SEASONS) -> list[RaceKey]:
    """Dry races of ``seasons`` in chronological order (join key: circuit_key)."""
    s = lake["sessions"]
    sel = s[(s["session_type"] == "Race") & (~s["is_wet"]) & s["season"].isin(list(seasons))]
    sel = sel.sort_values(["season", "round"])
    return [RaceKey(int(r.season), int(r.round), int(r.circuit_key)) for r in tuples_of(sel)]


def _score_one(
    lake: Lake,
    race: RaceKey,
    cutoff: float,
    model: str,
    *,
    pools: dict[tuple[str, float], list[FloatArray]],
    priors_cache: PriorsCache,
    api: ModelsAPI | None,
    prior_mode: PriorMode = "default",
    calibrate: bool = True,
) -> dict[str, Any]:
    laps = race_laps(lake, race)
    last = cutoff_lap(total_laps(lake, race), cutoff)
    fc = forecast_race(
        lake, race, cutoff, model, prior_mode=prior_mode, priors_cache=priors_cache, models_api=api
    )
    joined = join_targets(fc, target_laps(laps, last))
    sc = score_laps(joined)
    row: dict[str, Any] = {
        "season": race.season,
        "round": race.round,
        "circuit_key": race.circuit_key,
        "cutoff": cutoff,
        "model": model,
        "n_laps": sc.n_laps,
        "lap_rmse_s": sc.lap_rmse_s,
        "remaining_time_medae_s": sc.remaining_time_medae_s,
        "crps_s": sc.crps_s,
        "covered_50": math.nan,
        "covered_80": math.nan,
        "coverage_80_raw": math.nan,
    }
    if model != "M0" and sc.n_laps == 0:
        row["covered_50"] = 0
        row["covered_80"] = 0
    if model != "M0" and calibrate and sc.n_laps > 0:
        key = (model, cutoff)
        pool = pools.setdefault(key, [])
        # Split-conformal scale from earlier races only (SPEC §6.1 Calibration).
        history = np.concatenate(pool) if pool else np.empty(0)
        s50, s80 = conformal_scale(history, 0.5), conformal_scale(history, 0.8)
        row["coverage_80_raw"] = covered(joined, "lo80_s", "hi80_s") / sc.n_laps
        if s50 is None or s80 is None:  # first race: no calibration data, keep raw intervals
            row["covered_50"] = covered(joined, "lo50_s", "hi50_s")
            row["covered_80"] = covered(joined, "lo80_s", "hi80_s")
        else:
            row["covered_50"] = covered_scaled(joined, s50)
            row["covered_80"] = covered_scaled(joined, s80)
        pool.append(standardized_abs_residuals(joined))  # visible to later races only
    return row


def run_lap_backtest(
    lake: Lake,
    models: Sequence[str] = LAP_MODELS,
    api: ModelsAPI | None = None,
    seasons: Sequence[int] = EVAL_SEASONS,
) -> pd.DataFrame:
    races = eval_races(lake, seasons)
    if any(m != "M0" for m in models) and api is None:
        api = load_models_api()
    pools: dict[tuple[str, float], list[FloatArray]] = {}
    cache: PriorsCache = {}
    rows: list[dict[str, Any]] = []
    for race in races:
        LOG.info("backtest %s", race)
        for cutoff in CUTOFFS:
            for model in models:
                rows.append(
                    _score_one(lake, race, cutoff, model, pools=pools, priors_cache=cache, api=api)
                )
    return pd.DataFrame(rows, columns=list(LAP_COLUMNS))


def run_era_shift(
    lake: Lake, lap_table: pd.DataFrame, api: ModelsAPI | None = None
) -> pd.DataFrame:
    """Median 2026 error per setting a/b/c and cutoff, with M1 (SPEC §8.4)."""
    api = api or load_models_api()
    races = eval_races(lake, (2026,))
    cache: PriorsCache = {}
    per_race: list[dict[str, Any]] = []
    for setting, (mode, _) in ERA_SETTINGS.items():
        for race in races:
            for cutoff in CUTOFFS:
                if setting == "b":
                    sel = lap_table[
                        (lap_table["season"] == race.season)
                        & (lap_table["round"] == race.round)
                        & (lap_table["model"] == "M1")
                        & (lap_table["cutoff"] == cutoff)
                    ]
                    r: dict[Any, Any] = sel.iloc[0].to_dict()
                else:
                    r = _score_one(
                        lake,
                        race,
                        cutoff,
                        "M1",
                        pools={},
                        priors_cache=cache,
                        api=api,
                        prior_mode=mode,
                        calibrate=False,
                    )
                per_race.append({"setting": setting, **r})
    df = pd.DataFrame(per_race)
    df = df[df["n_laps"] > 0]
    agg = (
        df.groupby(["setting", "cutoff"])
        .agg(
            lap_rmse_s=("lap_rmse_s", "median"),
            remaining_time_medae_s=("remaining_time_medae_s", "median"),
            n_races=("round", "nunique"),
        )
        .reset_index()
    )
    return agg


def run_hazard(lake: Lake) -> pd.DataFrame:
    s = lake["sessions"]
    sel = s[(s["session_type"] == "Race") & (s["season"] == 2026)].sort_values("round")
    api = hazard_eval.load_hazard_api()
    rows: list[dict[str, Any]] = []
    for r in tuples_of(sel):
        rows.extend(
            hazard_eval.evaluate_race(
                lake, RaceKey(int(r.season), int(r.round), int(r.circuit_key)), api
            )
        )
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------ summaries


def summarize_laps(lap_table: pd.DataFrame) -> pd.DataFrame:
    """Median-over-races metrics and pooled coverage per model and cutoff."""
    out = []
    for (model, cutoff), grp in lap_table.groupby(["model", "cutoff"]):
        g = grp.loc[grp["n_laps"] > 0]
        n = float(g["n_laps"].sum())
        has_cov = g["covered_80"].notna().all() and len(g) > 0
        out.append(
            {
                "model": model,
                "cutoff": cutoff,
                "n_races": len(g),
                "n_target_laps": int(n),
                "median_lap_rmse_s": g["lap_rmse_s"].median(),
                "median_remaining_time_medae_s": g["remaining_time_medae_s"].median(),
                "median_crps_s": g["crps_s"].median(),
                "pooled_coverage_50": g["covered_50"].sum() / n if has_cov else math.nan,
                "pooled_coverage_80": g["covered_80"].sum() / n if has_cov else math.nan,
                "pooled_coverage_80_raw": (g["coverage_80_raw"] * g["n_laps"]).sum() / n
                if has_cov
                else math.nan,
            }
        )
    return pd.DataFrame(out)


def summarize_hazard(hz: pd.DataFrame) -> pd.DataFrame:
    out = []
    for model, g in hz[hz["season"] == 2026].groupby("model"):
        n = float(g["n_laps"].sum())
        out.append(
            {
                "model": model,
                "n_races": g["round"].nunique(),
                "pooled_log_loss": (g["log_loss"] * g["n_laps"]).sum() / n,
                "pooled_brier": (g["brier"] * g["n_laps"]).sum() / n,
            }
        )
    return pd.DataFrame(out)


def _get(summary: pd.DataFrame, model: str, cutoff: float, col: str) -> float:
    sel = summary[(summary["model"] == model) & (summary["cutoff"].round(4) == cutoff)]
    return float(sel[col].iloc[0])


def acceptance_table(lap_sum: pd.DataFrame, haz_sum: pd.DataFrame) -> pd.DataFrame:
    """SPEC §8.3 targets: measured value against its bound(s), `met` computed here."""
    rows: list[dict[str, Any]] = []

    def add(
        check: str,
        measured: float,
        lower: float,
        upper: float,
        met: bool,
        *,
        reference: float = math.nan,
    ) -> None:
        rows.append(
            {
                "check": check,
                "measured": measured,
                "lower": lower,
                "upper": upper,
                "reference": reference,
                "met": int(met),
            }
        )

    for c in (0.5, 0.75):
        m1 = _get(lap_sum, "M1", c, "median_lap_rmse_s")
        m0b = _get(lap_sum, "M0b", c, "median_lap_rmse_s")
        add(f"M1 median lap RMSE below M0b at cutoff {c}", m1, math.nan, m0b, m1 < m0b)
    rem = _get(lap_sum, "M1", 0.5, "median_remaining_time_medae_s")
    add(
        "M1 median remaining-time error at cutoff 0.5 within limit (s)",
        rem,
        math.nan,
        10.0,
        rem <= 10.0,
    )
    m1_sel = lap_sum[lap_sum["model"] == "M1"]
    cov = float(
        (m1_sel["pooled_coverage_80"] * m1_sel["n_target_laps"]).sum()
        / m1_sel["n_target_laps"].sum()
    )
    add("M1 pooled 80 interval coverage within band", cov, 0.75, 0.85, 0.75 <= cov <= 0.85)
    if not haz_sum.empty:
        m3 = float(haz_sum.loc[haz_sum["model"] == "M3", "pooled_log_loss"].iloc[0])
        k = float(haz_sum.loc[haz_sum["model"] == "constant", "pooled_log_loss"].iloc[0])
        add("M3 pooled 2026 hazard log-loss below constant rate", m3, math.nan, k, m3 < k)
    for metric, col, ref in (
        ("lap RMSE (s)", "median_lap_rmse_s", 1.58),
        ("remaining-time error (s)", "median_remaining_time_medae_s", 29.6),
    ):
        v = _get(lap_sum, "M0", 0.5, col)
        lo, hi = ref * 0.95, ref * 1.05
        add(
            f"M0 at cutoff 0.5 {metric} reproduces feasibility baseline {ref}",
            v,
            lo,
            hi,
            lo <= v <= hi,
            reference=ref,
        )
    return pd.DataFrame(rows)


def _fmt(v: Any) -> str:
    return "n/a" if pd.isna(v) else f"{float(v):.3f}"


def write_summary(
    path: Path, lap_sum: pd.DataFrame, acc: pd.DataFrame, haz_sum: pd.DataFrame
) -> None:
    lines = [
        "# Evaluation summary",
        "",
        "Generated by `make eval`. Every number below is read from `reports/summary_lap.csv`,",
        "`reports/summary_acceptance.csv`, `reports/summary_hazard.csv` (SPEC §8).",
        "Median over races of per-race metrics; coverage pooled over target laps.",
        "",
        "## Lap forecast by model and cutoff",
        "",
        "| model | cutoff | races | lap RMSE (s) | remaining-time error (s) | CRPS (s) "
        "| 80% coverage |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in tuples_of(lap_sum.sort_values(["model", "cutoff"])):
        lines.append(
            f"| {r.model} | {r.cutoff} | {r.n_races} | {_fmt(r.median_lap_rmse_s)} | "
            f"{_fmt(r.median_remaining_time_medae_s)} | {_fmt(r.median_crps_s)} | "
            f"{_fmt(r.pooled_coverage_80)} |"
        )
    lines += ["", "## M1 interval coverage before and after conformal recalibration", ""]
    for r in tuples_of(lap_sum[lap_sum["model"] == "M1"].sort_values("cutoff")):
        lines.append(
            f"- cutoff {r.cutoff}: 80 raw {_fmt(r.pooled_coverage_80_raw)}, "
            f"final {_fmt(r.pooled_coverage_80)}; 50 final {_fmt(r.pooled_coverage_50)}"
        )
    lines += ["", "## Acceptance targets (SPEC §8.3)", ""]
    for r in tuples_of(acc):
        bound = []
        if not pd.isna(r.lower):
            bound.append(f"lower {_fmt(r.lower)}")
        if not pd.isna(r.upper):
            bound.append(f"upper {_fmt(r.upper)}")
        verdict = "met" if r.met else "NOT met"
        lines.append(f"- {r.check}: measured {_fmt(r.measured)} ({', '.join(bound)}): {verdict}")
    if not haz_sum.empty:
        lines += ["", "## Hazard on 2026 (pooled over SC and VSC)", ""]
        for r in tuples_of(haz_sum):
            lines.append(
                f"- {r.model}: log-loss {_fmt(r.pooled_log_loss)}, Brier {_fmt(r.pooled_brier)} "
                f"over {r.n_races} races"
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_era_shift(md_path: Path, png_path: Path, era: pd.DataFrame) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
    for ax, col, label in (
        (axes[0], "lap_rmse_s", "median lap RMSE (s)"),
        (axes[1], "remaining_time_medae_s", "median remaining-time error (s)"),
    ):
        for setting, (_, desc) in ERA_SETTINGS.items():
            g = era[era["setting"] == setting].sort_values("cutoff")
            ax.plot(g["cutoff"], g[col], marker="o", label=f"({setting}) {desc}")
        ax.set_xlabel("race-distance cutoff")
        ax.set_ylabel(label)
        ax.set_xticks(list(CUTOFFS))
        ax.grid(alpha=0.3)
    axes[0].legend(fontsize=7)
    fig.suptitle("M1 error on 2026 races by prior setting")
    fig.tight_layout()
    fig.savefig(png_path, dpi=130)
    plt.close(fig)

    lines = [
        "# Era-shift study (SPEC §8.4)",
        "",
        "M1 forecast error on dry 2026 races under three settings: (a) priors from 2022-2025 only;",
        "(b) priors updated race by race through 2026; (c) in-race updating only (vague shared",
        "priors). Median over races per cutoff. Source: `era_shift.csv`; plot: `era_shift.png`.",
        "",
        "![era shift](era_shift.png)",
        "",
        "| setting | cutoff | races | lap RMSE (s) | remaining-time error (s) |",
        "|---|---|---|---|---|",
    ]
    for r in tuples_of(era.sort_values(["setting", "cutoff"])):
        lines.append(
            f"| {r.setting} | {r.cutoff} | {r.n_races} | {_fmt(r.lap_rmse_s)} | "
            f"{_fmt(r.remaining_time_medae_s)} |"
        )
    lines += ["", "## Reading the table", ""]
    for c in CUTOFFS:
        vals = {
            s: float(
                era[(era["setting"] == s) & (era["cutoff"].round(4) == c)]["lap_rmse_s"].iloc[0]
            )
            for s in ERA_SETTINGS
        }
        best = min(vals, key=lambda k: vals[k])
        lines.append(f"- cutoff {c}: lowest lap RMSE is setting ({best}) at {_fmt(vals[best])} s.")
    lines.append("")
    lines.append(
        "How many laps of in-race data recover from the regulation change is read off where "
        "setting (c) meets setting (b); see the table."
    )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_csv(df: pd.DataFrame, path: Path) -> None:
    df.round(SNAP_DECIMALS).round(ROUND_DECIMALS).to_csv(path, index=False)


def run(root: Path, reports_dir: Path | None = None, models: Sequence[str] = LAP_MODELS) -> None:
    """Write every file `make eval` owns into ``reports_dir`` (default ``root/reports``)."""
    out = reports_dir or root / "reports"
    out.mkdir(parents=True, exist_ok=True)
    lake = load_lake(root / "data" / "lake")
    lap_table = run_lap_backtest(lake, models)
    _write_csv(lap_table, out / "lap_forecast_by_race.csv")
    if set(models) != set(LAP_MODELS):
        LOG.warning("partial model set %s: skipping hazard, era shift and summary", models)
        return
    gal = build_gallery(lake, lap_table)
    _write_csv(gal, out / "error_gallery.csv")
    write_gallery_md(pd.read_csv(out / "error_gallery.csv"), out / "error_gallery.md")
    hz = run_hazard(lake)
    _write_csv(hz, out / "hazard_2026.csv")
    era = run_era_shift(lake, lap_table)
    _write_csv(era, out / "era_shift.csv")
    write_era_shift(out / "era_shift.md", out / "era_shift.png", pd.read_csv(out / "era_shift.csv"))
    lap_sum, haz_sum = summarize_laps(lap_table), summarize_hazard(hz)
    acc = acceptance_table(lap_sum, haz_sum)
    _write_csv(lap_sum, out / "summary_lap.csv")
    _write_csv(haz_sum, out / "summary_hazard.csv")
    _write_csv(acc, out / "summary_acceptance.csv")
    write_summary(
        out / "summary.md",
        pd.read_csv(out / "summary_lap.csv"),
        pd.read_csv(out / "summary_acceptance.csv"),
        pd.read_csv(out / "summary_hazard.csv"),
    )
