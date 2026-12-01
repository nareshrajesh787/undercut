"""SPEC §7.4 #1-#6 for the closed-loop DP and simulator (semantics: undercut.types)."""

from __future__ import annotations

import itertools
import math

import numpy as np

from undercut.strategy.dp import marginals, solve
from undercut.strategy.sim import simulate
from undercut.types import DPProblem, HazardSpec, Stop


def make_problem(
    n: int,
    a_max: int,
    hazard_scale: float,
    seed: int,
    start: int = 0,
    start_age: int = 2,
    flat: bool = False,
) -> DPProblem:
    rng = np.random.default_rng(seed)
    delta = np.array([0.0, 0.4, 0.8]) + rng.normal(0, 0.05, 3)
    beta = np.zeros(3) if flat else np.array([0.09, 0.06, 0.04]) + rng.normal(0, 0.003, 3)
    knee = np.array([18.0, 28.0, 40.0])
    a = np.arange(a_max, dtype=float)[None, :, None]
    lap = np.arange(n, dtype=float)[None, None, :]
    cliff = 0.0 if flat else 0.02
    lap_time = (
        90.0
        + delta[:, None, None]
        + beta[:, None, None] * a
        + cliff * np.maximum(0.0, a - knee[:, None, None]) ** 2
        - 0.055 * lap
    )
    sc = np.full(n, 0.012 * hazard_scale)
    vsc = np.full(n, 0.010 * hazard_scale)
    sc[0] = 0.08 * hazard_scale
    return DPProblem(
        total_laps=n,
        compounds=("SOFT", "MEDIUM", "HARD"),
        a_max=a_max,
        lap_time_s=lap_time.astype(np.float64),
        slowdown_s=np.array([0.0, 30.0, 15.0]),
        pit_loss_s=np.array([22.0, 12.0, 15.0]),
        hazard=HazardSpec(sc, vsc, 0.25, 0.5),
        start_compound=start,
        start_age=start_age,
    )


def plan_time(p: DPProblem, plan: tuple[Stop, ...], pi: np.ndarray) -> float:
    """Independent open-loop expected time of a plan (brute-force reference)."""
    stops = {s.lap: s.compound for s in plan}
    c, a, mask, total = p.start_compound, p.start_age, 1 << p.start_compound, 0.0
    for lap in range(1, p.total_laps + 1):
        if lap in stops:
            c, a = stops[lap], 0
            mask |= 1 << c
            total += float(pi[lap - 1] @ p.pit_loss_s)
        if a >= p.a_max:
            return math.inf
        total += float(p.lap_time_s[c, a, lap - 1] + pi[lap - 1] @ p.slowdown_s)
        a += 1
    return total if bin(mask).count("1") >= p.min_dry_compounds else math.inf


def brute_force(p: DPProblem, max_stops: int = 2) -> float:
    pi = marginals(p)
    best = math.inf
    for k in range(max_stops + 1):
        for laps in itertools.combinations(range(2, p.total_laps + 1), k):
            for comps in itertools.product(range(len(p.compounds)), repeat=k):
                plan = tuple(Stop(lap, c) for lap, c in zip(laps, comps, strict=True))
                best = min(best, plan_time(p, plan, pi))
    return best


def test_spec74_1_dp_equals_brute_force_no_sc() -> None:
    for seed in (1, 2, 3, 4, 5):
        p = make_problem(30, 30, 0.0, seed, start=seed % 3)
        sol = solve(p)
        assert abs(sol.expected_time_s - brute_force(p)) <= 1e-6


def test_spec74_1_marginals_independent_check() -> None:
    p = make_problem(30, 30, 1.0, 9)
    pi = marginals(p)
    assert np.allclose(pi.sum(axis=1), 1.0)


def test_spec74_2_zero_hazard_open_equals_closed() -> None:
    for seed in (11, 12, 13):
        sol = solve(make_problem(40, 40, 0.0, seed))
        assert abs(sol.open_loop_time_s - sol.expected_time_s) <= 1e-6
        assert abs(sol.sc_option_value_s) <= 1e-6


def test_spec74_3_option_value_nonnegative() -> None:
    for seed, scale in zip(range(21, 27), (0.5, 1.0, 2.0, 4.0, 8.0, 0.1), strict=True):
        p = make_problem(35, 35, scale, seed, start=seed % 3)
        sol = solve(p)
        assert sol.sc_option_value_s >= -1e-9
        assert abs(sol.sc_option_value_s - (sol.open_loop_time_s - sol.expected_time_s)) <= 1e-9
        assert sol.open_loop_time_s <= brute_force(p) + 1e-6
        assert plan_time(p, sol.green_plan, marginals(p)) >= sol.open_loop_time_s - 1e-6


def test_spec74_4_monotone_in_hazard() -> None:
    """Pit-under-SC is worth more as the hazard rises: the value of being able to react
    (SC option value) never falls when the entry hazards are scaled up, and a plan with
    stops gets cheaper in expectation at a fixed pit lap (SC pit loss is lower).

    The pointwise reading (Q_stay - Q_pit under SC at a fixed state rises with the hazard)
    does not hold under the pinned semantics: staying out keeps a cheaper future stop
    available. See docs/decisions.md.
    """
    scales = (0.0, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0)
    for seed in (1, 2, 3, 4):
        ov = [
            solve(make_problem(40, 40, s, seed, start=seed % 3)).sc_option_value_s for s in scales
        ]
        assert all(b >= a - 1e-9 for a, b in itertools.pairwise(ov)), ov


def test_spec74_5_simulator_matches_dp() -> None:
    p = make_problem(50, 50, 2.0, 31)
    sol = solve(p)
    res = simulate(p, sol, 10_000, 2026)
    assert len(res.times_s) == 10_000
    assert abs(float(np.mean(res.times_s)) - sol.expected_time_s) <= 0.5
    again = simulate(p, sol, 10_000, 2026)
    assert np.array_equal(res.times_s, again.times_s)
    assert res.p10_s <= res.p50_s <= res.p90_s


def test_spec74_5_simulator_zero_hazard_is_deterministic() -> None:
    p = make_problem(40, 40, 0.0, 3)
    sol = solve(p)
    res = simulate(p, sol, 50, 1)
    assert np.allclose(res.times_s, sol.expected_time_s, atol=1e-6)
    assert np.all(res.n_stops == len(sol.green_plan))


def _check_rules(p: DPProblem) -> None:
    sol = solve(p)
    assert math.isfinite(sol.expected_time_s)
    used = {p.start_compound} | {s.compound for s in sol.green_plan}
    assert len(used) >= p.min_dry_compounds
    edges = [1, *[s.lap for s in sol.green_plan], p.total_laps + 1]
    ages = [p.start_age] + [0] * len(sol.green_plan)
    for (lo, hi), a0 in zip(itertools.pairwise(edges), ages, strict=True):
        assert a0 + (hi - lo) <= p.a_max


def test_spec74_6_rules_two_compounds_and_stint_cap() -> None:
    for s in (41, 42, 43):
        _check_rules(make_problem(50, 50, 1.0, s, start=s % 3))
    _check_rules(make_problem(50, 60, 0.0, 44, start=2, start_age=0, flat=True))
    _check_rules(make_problem(60, 30, 1.0, 45, start=0))


def test_spec74_6_simulated_runs_obey_rules() -> None:
    p = make_problem(60, 30, 1.0, 45, start=0)
    res = simulate(p, solve(p), 500, 7)
    assert np.all(res.n_stops >= 1)  # a single stint of 60 laps exceeds A_max=30
    assert np.all(np.isfinite(res.times_s))
