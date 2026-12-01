"""SPEC §7.4 #8: property-based tests for state transitions and rule feasibility."""

from __future__ import annotations

import math

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from undercut.strategy.dp import marginals, solve, transition_matrix
from undercut.types import STAY, DPProblem, HazardSpec


@st.composite
def problems(draw: st.DrawFn) -> DPProblem:
    n = draw(st.integers(4, 12))
    c_n = draw(st.integers(2, 3))
    a_max = draw(st.integers(2, 14))
    seed = draw(st.integers(0, 10_000))
    rng = np.random.default_rng(seed)
    lap_time = 90.0 + rng.uniform(0, 1.5, (c_n, 1, 1)) + rng.uniform(0, 0.3, (c_n, a_max, 1))
    lap_time = np.broadcast_to(lap_time, (c_n, a_max, n)).copy() + rng.normal(
        0, 0.05, (c_n, a_max, n)
    )
    sc = rng.uniform(0, 0.3, n)
    vsc = rng.uniform(0, 0.3, n)
    hz = HazardSpec(sc, vsc, draw(st.floats(0.05, 1.0)), draw(st.floats(0.05, 1.0)))
    return DPProblem(
        total_laps=n,
        compounds=("A", "B", "C")[:c_n],
        a_max=a_max,
        lap_time_s=lap_time,
        slowdown_s=np.array([0.0, rng.uniform(5, 40), rng.uniform(2, 20)]),
        pit_loss_s=rng.uniform(8, 25, 3),
        hazard=hz,
        start_compound=draw(st.integers(0, c_n - 1)),
        start_age=draw(st.integers(0, max(0, a_max - 1))),
    )


@settings(max_examples=40, deadline=None)
@given(problems())
def test_spec74_8_transitions_are_stochastic(p: DPProblem) -> None:
    for j in range(1, p.total_laps):
        t = transition_matrix(p.hazard, j)
        assert np.all(t >= 0) and np.allclose(t.sum(axis=1), 1.0)
        assert t[1, 2] == 0.0 and t[2, 1] == 0.0  # no SC <-> VSC
    pi = marginals(p)
    assert np.allclose(pi.sum(axis=1), 1.0) and np.all(pi >= -1e-12)


@settings(max_examples=40, deadline=None)
@given(problems())
def test_spec74_8_rule_feasibility_and_policy_structure(p: DPProblem) -> None:
    sol = solve(p)
    n, c_n = p.total_laps, len(p.compounds)
    # terminal: finite only when enough compounds were used
    for m in range(1 << c_n):
        ok = bin(m).count("1") >= p.min_dry_compounds
        assert math.isfinite(float(sol.value_s[n, 0, 0, m, 0])) == ok
    # never pit on lap 1; policy only names real compounds
    assert np.all(sol.policy[0] == STAY)
    assert sol.policy.max() < c_n
    # no stay-out decision from a tyre that has no laps left
    finite = np.isfinite(sol.value_s[:n, :, p.a_max])
    assert np.all(sol.policy[1:, :, p.a_max][finite[1:]] != STAY)
    assert sol.sc_option_value_s >= -1e-9
    if math.isfinite(sol.expected_time_s):
        used = {p.start_compound} | {s.compound for s in sol.green_plan}
        assert len(used) >= p.min_dry_compounds
        edges = [1, *[s.lap for s in sol.green_plan], n + 1]
        ages = [p.start_age] + [0] * len(sol.green_plan)
        for lo, hi, a0 in zip(edges, edges[1:], ages, strict=False):
            assert a0 + hi - lo <= p.a_max
        assert all(s.lap >= 2 for s in sol.green_plan)


@settings(max_examples=25, deadline=None)
@given(problems())
def test_spec74_8_bellman_holds(p: DPProblem) -> None:
    sol = solve(p)
    n, c_n, a_max = p.total_laps, len(p.compounds), p.a_max
    v = sol.value_s
    for i in range(n):
        for s in range(3):
            if i + 1 < n:
                pr = transition_matrix(p.hazard, i + 1)[s]

                def fut(c: int, a: int, m: int, pr: np.ndarray = pr, i: int = i) -> float:
                    return float(sum(pr[k] * v[i + 1, c, a, m, k] for k in range(3) if pr[k] > 0))
            else:

                def fut(c: int, a: int, m: int, i: int = i) -> float:
                    return float(v[n, c, a, m, 0])

            c, a, m = 0, min(1, a_max), 1
            qs = [math.inf]
            if a < a_max:
                qs = [p.lap_time_s[c, a, i] + p.slowdown_s[s] + fut(c, a + 1, m)]
            if i >= 1:
                qs += [
                    p.pit_loss_s[s]
                    + p.lap_time_s[k, 0, i]
                    + p.slowdown_s[s]
                    + fut(k, 1, m | 1 << k)
                    for k in range(c_n)
                ]
            q, val = min(qs), float(v[i, c, a, m, s])
            assert (math.isinf(q) and math.isinf(val)) or abs(q - val) <= 1e-9
