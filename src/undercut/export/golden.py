"""Golden cases for Python <-> TypeScript parity (SPEC §7.4 #7).

Regenerate with ``uv run undercut export golden`` whenever the DP or the conjugate update
changes (CLAUDE.md #8). File formats are fixed by ``scripts/gates/phase4.py``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from undercut.forecast.build import dump_json
from undercut.strategy.dp import solve
from undercut.types import DPProblem, DPSolution, HazardSpec

N_DP = 50
N_ZERO_HAZARD = 12
N_CONJ = 12
SEED = 2026
# Outputs of BLAS calls differ in the last digits between machines; 9 decimals hides that and
# stays well inside the parity tolerances (1e-6 for the DP, 1e-8 for the conjugate update).
ROUND_DECIMALS = 9


def rounded(x: Any) -> Any:
    return np.round(x, ROUND_DECIMALS).tolist()


def policy_string(policy: Any) -> str:
    flat = np.asarray(policy).ravel(order="C")
    return "".join("-" if v < 0 else str(int(v)) for v in flat)


def random_problem(rng: np.random.Generator, *, zero_hazard: bool) -> DPProblem:
    n = int(rng.integers(8, 21))
    a_max = int(rng.integers(max(4, n // 3), n + 1))
    delta = np.array([0.0, 0.4, 0.8]) + rng.normal(0, 0.1, 3)
    beta = np.array([0.12, 0.08, 0.05]) + rng.normal(0, 0.02, 3)
    knee = np.array([6.0, 10.0, 14.0]) + rng.integers(-2, 3, 3)
    a = np.arange(a_max, dtype=float)[None, :, None]
    lap = np.arange(n, dtype=float)[None, None, :]
    lap_time = (
        90.0
        + delta[:, None, None]
        + beta[:, None, None] * a
        + 0.03 * np.maximum(0.0, a - knee[:, None, None]) ** 2
        - 0.05 * lap
    )
    if zero_hazard:
        sc, vsc = np.zeros(n), np.zeros(n)
    else:
        sc = rng.uniform(0.005, 0.06, n)
        vsc = rng.uniform(0.0, 0.04, n) if rng.random() < 0.7 else np.zeros(n)
        sc[0] = rng.uniform(0.02, 0.12)
    hazard = HazardSpec(sc, vsc, float(rng.uniform(0.2, 0.5)), float(rng.uniform(0.4, 0.8)))
    return DPProblem(
        total_laps=n,
        compounds=("SOFT", "MEDIUM", "HARD"),
        a_max=a_max,
        lap_time_s=np.round(lap_time, 6),
        slowdown_s=np.array([0.0, float(rng.uniform(20, 40)), float(rng.uniform(8, 18))]),
        pit_loss_s=np.array(
            [float(rng.uniform(18, 25)), float(rng.uniform(8, 14)), float(rng.uniform(10, 16))]
        ),
        hazard=hazard,
        start_compound=int(rng.integers(0, 3)),
        start_age=int(rng.integers(0, 3)),
    )


def problem_json(p: DPProblem) -> dict[str, Any]:
    return {
        "total_laps": p.total_laps,
        "compounds": list(p.compounds),
        "a_max": p.a_max,
        "lap_time_s": p.lap_time_s.tolist(),
        "slowdown_s": p.slowdown_s.tolist(),
        "pit_loss_s": p.pit_loss_s.tolist(),
        "hazard": {
            "sc_entry": p.hazard.sc_entry.tolist(),
            "vsc_entry": p.hazard.vsc_entry.tolist(),
            "sc_exit": p.hazard.sc_exit,
            "vsc_exit": p.hazard.vsc_exit,
        },
        "start_compound": p.start_compound,
        "start_age": p.start_age,
        "min_dry_compounds": p.min_dry_compounds,
    }


def solution_json(case_id: str, p: DPProblem, sol: DPSolution) -> dict[str, Any]:
    return {
        "id": case_id,
        "problem": problem_json(p),
        "expected_time_s": rounded(sol.expected_time_s),
        "open_loop_time_s": rounded(sol.open_loop_time_s),
        "sc_option_value_s": rounded(sol.sc_option_value_s),
        "green_plan": [[s.lap, s.compound] for s in sol.green_plan],
        "policy": policy_string(sol.policy),
    }


def dp_cases() -> list[dict[str, Any]]:
    rng = np.random.default_rng(SEED)
    out = []
    for i in range(N_DP):
        p = random_problem(rng, zero_hazard=i < N_ZERO_HAZARD)
        out.append(solution_json(f"dp-{i:02d}", p, solve(p)))
    return out


def conjugate_update(
    prior_mean: np.ndarray,
    prior_cov: np.ndarray,
    sigma_s: float,
    batches: list[tuple[np.ndarray, np.ndarray]],
) -> tuple[np.ndarray, np.ndarray]:
    """Exact Gaussian update in precision form, batch after batch (as in models.core)."""
    prec = np.linalg.inv(prior_cov)
    eta = prec @ prior_mean
    for x, y in batches:
        prec = prec + x.T @ x / sigma_s**2
        eta = eta + x.T @ y / sigma_s**2
    cov = np.linalg.inv(prec)
    return cov @ eta, cov


def conjugate_cases() -> list[dict[str, Any]]:
    rng = np.random.default_rng(SEED + 1)
    out = []
    for i in range(N_CONJ):
        k = int(rng.integers(2, 8))
        mean = rng.normal(0, 1, k)
        a = rng.normal(0, 0.5, (k, k))
        cov = np.round(a @ a.T + np.eye(k) * 0.5, ROUND_DECIMALS)
        sigma = float(rng.uniform(0.3, 1.2))
        batches = []
        for _ in range(int(rng.integers(1, 4))):
            n = int(rng.integers(3, 20))
            x = np.round(rng.normal(0, 1, (n, k)), 6)
            y = np.round(x @ rng.normal(0, 1, k) + rng.normal(0, sigma, n), 6)
            batches.append((x, y))
        pm, pc = conjugate_update(mean, cov, sigma, batches)
        out.append(
            {
                "id": f"conj-{i:02d}",
                "prior_mean": mean.tolist(),
                "prior_cov": cov.tolist(),
                "sigma_s": sigma,
                "batches": [{"x": x.tolist(), "y": y.tolist()} for x, y in batches],
                "posterior_mean": rounded(pm),
                "posterior_cov": rounded(pc),
            }
        )
    return out


def write(out_root: Path) -> list[Path]:
    d = out_root / "tests" / "golden"
    d.mkdir(parents=True, exist_ok=True)
    paths = [d / "dp_cases.json", d / "conjugate_cases.json"]
    paths[0].write_text(dump_json({"cases": dp_cases()}))
    paths[1].write_text(dump_json({"cases": conjugate_cases()}))
    return paths
