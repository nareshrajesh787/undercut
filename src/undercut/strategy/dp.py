"""Closed-loop stochastic pit-stop DP (SPEC §7.1). Semantics are pinned in ``undercut.types``."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from undercut.types import (
    STAY,
    DPProblem,
    DPSolution,
    FloatArray,
    HazardSpec,
    Int8Array,
    Stop,
    TrackState,
)

MAX_FAMILY_STOPS = 3
BoolArray = npt.NDArray[np.bool_]
IntArray = npt.NDArray[np.intp]


def transition_matrix(hazard: HazardSpec, j: int) -> FloatArray:
    """Track-state transition from lap ``j`` to ``j + 1`` (1-indexed ``j``; uses entry[j])."""
    sc = float(hazard.sc_entry[j])
    vsc = float(hazard.vsc_entry[j])
    return np.array(
        [
            [max(0.0, 1.0 - sc - vsc), sc, vsc],
            [hazard.sc_exit, 1.0 - hazard.sc_exit, 0.0],
            [hazard.vsc_exit, 0.0, 1.0 - hazard.vsc_exit],
        ],
        dtype=np.float64,
    )


def initial_distribution(hazard: HazardSpec) -> FloatArray:
    sc, vsc = float(hazard.sc_entry[0]), float(hazard.vsc_entry[0])
    return np.array([max(0.0, 1.0 - sc - vsc), sc, vsc], dtype=np.float64)


def marginals(problem: DPProblem) -> FloatArray:
    """Marginal track-state distribution per lap, shape ``(N, 3)``."""
    n = problem.total_laps
    pi = np.zeros((n, 3))
    pi[0] = initial_distribution(problem.hazard)
    for j in range(1, n):
        pi[j] = pi[j - 1] @ transition_matrix(problem.hazard, j)
    return pi


def _expect(v_next: FloatArray, p: FloatArray) -> FloatArray:
    """``out[..., s] = sum_s' P[s, s'] v_next[..., s']`` skipping zero-probability terms
    (so ``0 * inf`` never produces NaN)."""
    out = np.zeros_like(v_next)
    for s in range(3):
        for s2 in range(3):
            if p[s, s2] > 0.0:
                out[..., s] += p[s, s2] * v_next[..., s2]
    return out


def _open_loop(
    problem: DPProblem,
    *,
    lt: FloatArray,
    term_ok: BoolArray,
    newmask: IntArray,
    pit_c: FloatArray,
    slow_c: FloatArray,
    n_stops: int | None,
) -> FloatArray:
    """Best open-loop time-to-go from lap 1, per (layer, c, a, m).

    ``n_stops=None``: unlimited stops, a single layer. Otherwise layer ``r`` holds the best
    plan with exactly ``r`` stops.
    """
    n, a_max = problem.total_laps, problem.a_max
    c_n = len(problem.compounds)
    layers = 1 if n_stops is None else n_stops + 1
    w = np.full((layers, c_n, a_max + 1, term_ok.shape[0]), np.inf)
    w[0] = np.where(term_ok, 0.0, np.inf)[None, None, :]  # only r == 0 may end the race
    ks = np.arange(c_n)[:, None]
    for i in range(n - 1, -1, -1):
        stay = np.full_like(w, np.inf)
        stay[:, :, :a_max, :] = lt[None, :, :, i, None] + slow_c[i] + w[:, :, 1:, :]
        if i >= 1:
            base = pit_c[i] + slow_c[i] + lt[:, 0, i]  # (C,)
            if n_stops is None:
                pit = (base[:, None] + w[0][ks, 1, newmask]).min(axis=0)  # (M,)
                w = np.minimum(stay, pit[None, None, None, :])
            else:
                pit_r = np.full_like(w, np.inf)
                for r in range(1, layers):
                    pit = (base[:, None] + w[r - 1][ks, 1, newmask]).min(axis=0)
                    pit_r[r] = pit[None, None, :]
                w = np.minimum(stay, pit_r)
        else:
            w = stay
    return w


def solve(problem: DPProblem) -> DPSolution:
    n, a_max = problem.total_laps, problem.a_max
    c_n = len(problem.compounds)
    m_n = 1 << c_n
    lt = np.asarray(problem.lap_time_s, dtype=np.float64)
    slow = np.asarray(problem.slowdown_s, dtype=np.float64)
    pit_loss = np.asarray(problem.pit_loss_s, dtype=np.float64)
    masks = np.arange(m_n)
    popcount = np.array([bin(int(m)).count("1") for m in masks])
    term_ok: BoolArray = popcount >= problem.min_dry_compounds
    newmask: IntArray = masks[None, :] | (1 << np.arange(c_n))[:, None]  # (C, M)
    ks = np.arange(c_n)[:, None]

    value = np.empty((n + 1, c_n, a_max + 1, m_n, 3))
    value[n] = np.where(term_ok, 0.0, np.inf)[None, None, :, None]
    policy: Int8Array = np.full((n, c_n, a_max + 1, m_n, 3), STAY, dtype=np.int8)

    for i in range(n - 1, -1, -1):
        if i == n - 1:
            g = value[n]
        else:
            g = _expect(value[i + 1], transition_matrix(problem.hazard, i + 1))
        stay = np.full((c_n, a_max + 1, m_n, 3), np.inf)
        stay[:, :a_max] = lt[:, :, i, None, None] + slow + g[:, 1:]
        if i >= 1:
            pk = pit_loss + slow + lt[:, 0, i, None, None] + g[ks, 1, newmask]  # (C, M, 3)
            best = pk.min(axis=0)
            arg = pk.argmin(axis=0).astype(np.int8)
            pit_better = best[None, None] < stay
            value[i] = np.minimum(stay, best[None, None])
            policy[i] = np.where(pit_better, arg[None, None], np.int8(STAY))
        else:
            value[i] = stay

    pi = marginals(problem)
    sc, ac = problem.start_compound, problem.start_age
    m0 = 1 << sc
    expected = float(pi[0] @ value[0, sc, ac, m0, :])

    green_plan, rc, rm = _green_rollout(problem, policy)
    sc_react = np.zeros((n, a_max + 1), dtype=bool)
    vsc_react = np.zeros((n, a_max + 1), dtype=bool)
    for i in range(1, n):
        sc_react[i] = policy[i, rc[i], :, rm[i], TrackState.SC] != STAY
        vsc_react[i] = policy[i, rc[i], :, rm[i], TrackState.VSC] != STAY

    pit_c = pi @ pit_loss
    slow_c = pi @ slow

    def open_loop_layers(n_stops: int | None) -> FloatArray:
        return _open_loop(
            problem,
            lt=lt,
            term_ok=term_ok,
            newmask=newmask,
            pit_c=pit_c,
            slow_c=slow_c,
            n_stops=n_stops,
        )

    open_loop = float(open_loop_layers(None)[0, sc, ac, m0])
    w_fam = open_loop_layers(MAX_FAMILY_STOPS)
    family = {r: float(w_fam[r, sc, ac, m0]) for r in range(1, MAX_FAMILY_STOPS + 1)}

    return DPSolution(
        expected_time_s=expected,
        value_s=value,
        policy=policy,
        green_plan=green_plan,
        open_loop_time_s=open_loop,
        sc_option_value_s=open_loop - expected if np.isfinite(open_loop) else float("inf"),
        stop_family_s=family,
        sc_reaction=sc_react,
        vsc_reaction=vsc_react,
    )


def _green_rollout(
    problem: DPProblem, policy: Int8Array
) -> tuple[tuple[Stop, ...], list[int], list[int]]:
    """Follow the policy with no neutralization. Returns the plan and, per lap index, the
    (compound, mask) held at the start of the lap before acting."""
    c, a, m = problem.start_compound, problem.start_age, 1 << problem.start_compound
    stops: list[Stop] = []
    cs: list[int] = []
    ms: list[int] = []
    for i in range(problem.total_laps):
        cs.append(c)
        ms.append(m)
        act = int(policy[i, c, min(a, problem.a_max), m, TrackState.GREEN])
        if act != STAY:
            stops.append(Stop(i + 1, act))
            c, a, m = act, 0, m | (1 << act)
        a += 1
    return tuple(stops), cs, ms
