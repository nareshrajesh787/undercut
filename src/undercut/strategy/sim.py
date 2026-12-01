"""Monte Carlo simulator for a closed-loop policy (SPEC §7.2)."""

from __future__ import annotations

import numpy as np

from undercut.strategy.dp import initial_distribution, transition_matrix
from undercut.types import STAY, DPProblem, DPSolution, SimResult


def simulate(problem: DPProblem, solution: DPSolution, n_scenarios: int, seed: int) -> SimResult:
    """Run the DP policy on ``n_scenarios`` sampled track-state paths (seeded)."""
    rng = np.random.default_rng(seed)
    h = problem.hazard
    c = np.full(n_scenarios, problem.start_compound, dtype=np.int64)
    a = np.full(n_scenarios, problem.start_age, dtype=np.int64)
    m = np.full(n_scenarios, 1 << problem.start_compound, dtype=np.int64)
    total = np.zeros(n_scenarios)
    stops = np.zeros(n_scenarios, dtype=np.int64)
    s = np.zeros(n_scenarios, dtype=np.int64)
    for i in range(problem.total_laps):
        # Stratified uniforms within each group of scenarios that share the previous track
        # state: every draw is still Uniform(0, 1) given that state, but transition counts
        # are balanced, which cuts the variance of the mean time.
        u = np.empty(n_scenarios)
        for g in range(3):
            idx = np.flatnonzero(s == g)
            k = len(idx)
            u[idx] = (rng.permutation(k) + rng.random(k)) / max(k, 1)
        if i == 0:
            cum0 = np.cumsum(initial_distribution(h))
            s = (u[:, None] >= cum0[None, :]).sum(axis=1).clip(0, 2).astype(np.int64)
        else:
            cum = np.cumsum(transition_matrix(h, i), axis=1)
            s = (u[:, None] >= cum[s]).sum(axis=1).clip(0, 2).astype(np.int64)
        act = solution.policy[i, c, np.minimum(a, problem.a_max), m, s].astype(np.int64)
        pit = act != STAY
        total += np.where(pit, problem.pit_loss_s[s], 0.0)
        stops += pit
        c = np.where(pit, act, c)
        m = np.where(pit, m | (1 << np.maximum(act, 0)), m)
        a = np.where(pit, 0, a)
        total += problem.lap_time_s[c, np.minimum(a, problem.a_max - 1), i] + problem.slowdown_s[s]
        a = a + 1
    p10, p50, p90 = (float(x) for x in np.percentile(total, [10, 50, 90]))
    return SimResult(times_s=total, n_stops=stops, p10_s=p10, p50_s=p50, p90_s=p90)
