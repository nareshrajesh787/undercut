"""Committed outputs must not depend on BLAS rounding noise (SPEC §12).

numpy on macOS uses Apple's Accelerate, which changes with the OS, so the last digits of
solves and matrix products are not stable. The writers have to absorb that.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from undercut.eval.run import _write_csv
from undercut.export import golden
from undercut.forecast import score


def _csv(value: float, path: Path) -> str:
    _write_csv(pd.DataFrame({"remaining_time_medae_s": [value]}), path)
    return path.read_text()


def test_eval_csv_absorbs_backend_noise(tmp_path: Path) -> None:
    # 2024 R17 M1 at cutoff 0.25; backends differ by up to 8e-8 s on M1 remaining time.
    low, high = 54.07126447013354, 54.07126447013354 + 8e-8
    assert _csv(low, tmp_path / "a.csv") == _csv(high, tmp_path / "b.csv")


def test_eval_csv_rounds_ties_the_same_way(tmp_path: Path) -> None:
    tie = 12.000125
    assert _csv(tie - 3e-13, tmp_path / "a.csv") == _csv(tie + 3e-13, tmp_path / "b.csv")


def test_score_remaining_time_equals_reports(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Gate 3.10 compares the score job with reports/ to 1e-6, so both must round alike.
    raw = 11.812362223535679
    monkeypatch.setattr(score, "race_row", lambda *a: {"total_laps": 58})
    for name in ("race_key", "race_laps", "forecast_race", "target_laps", "join_targets"):
        monkeypatch.setattr(score, name, lambda *a: None)
    monkeypatch.setattr(score, "score_laps", lambda *a: SimpleNamespace(remaining_time_medae_s=raw))
    reported = float(_csv(raw, tmp_path / "a.csv").split()[1])
    errors = score.remaining_time_errors(None, 2025, 24)  # type: ignore[arg-type]
    assert list(errors.values()) == [reported] * len(errors)


def test_golden_cases_absorb_backend_noise(monkeypatch: pytest.MonkeyPatch) -> None:
    before = golden.dp_cases(), golden.conjugate_cases()
    solve, update = golden.solve, golden.conjugate_update

    def noisy_solve(p):  # type: ignore[no-untyped-def]
        sol = solve(p)
        return dataclasses.replace(
            sol,
            expected_time_s=sol.expected_time_s + 3e-13,
            open_loop_time_s=sol.open_loop_time_s + 3e-13,
            sc_option_value_s=sol.sc_option_value_s + 3e-13,
        )

    def noisy_update(*args):  # type: ignore[no-untyped-def]
        mean, cov = update(*args)
        return mean + 2e-15, cov + 2e-15

    monkeypatch.setattr(golden, "solve", noisy_solve)
    monkeypatch.setattr(golden, "conjugate_update", noisy_update)
    assert (golden.dp_cases(), golden.conjugate_cases()) == before


def test_golden_prior_cov_is_rounded() -> None:
    # prior_cov comes from a matrix product, so it is BLAS-dependent too.
    for case in golden.conjugate_cases():
        cov = np.asarray(case["prior_cov"])
        assert np.array_equal(cov, np.round(cov, golden.ROUND_DECIMALS))
