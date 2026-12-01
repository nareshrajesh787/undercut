"""M0 / M0b / M1 (SPEC §6.1-§6.2) and the leakage guards (CLAUDE.md #2). Written first."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
from models_synth import TOTAL_LAPS, make_lake

from undercut.models.priors import build_priors
from undercut.models.registry import get_lap_model
from undercut.types import FORECAST_COLUMNS, cutoff_lap, training_laps


def split(lake, key, cutoff=0.5):
    laps = lake["laps"]
    race = laps[(laps["season"] == key.season) & (laps["round"] == key.round)]
    last = cutoff_lap(TOTAL_LAPS, cutoff)
    return training_laps(race, last), race[(race["lap"] > last) & race["is_clean"]]


def _order(df):
    return df["season"] * 100 + df["round"]


def test_forecast_columns_and_shape():
    lake, keys = make_lake()
    target = keys[-1]
    train, future = split(lake, target)
    priors = build_priors(lake, target)
    for name in ("M0", "M0b", "M1"):
        out = get_lap_model(name).fit(train, priors).predict(future)
        assert list(out.columns[: len(FORECAST_COLUMNS)]) == list(FORECAST_COLUMNS)
        assert len(out) == len(future)
        assert out["mean_s"].notna().all()
        assert (out["lo80_s"] <= out["lo50_s"]).all()
        assert (out["hi50_s"] <= out["hi80_s"]).all()


def test_m0_is_driver_mean_of_clean_training_laps():
    lake, keys = make_lake()
    train, future = split(lake, keys[-1])
    out = get_lap_model("M0").fit(train, None).predict(future)
    expect = train[train["is_clean"]].groupby("driver")["lap_time_s"].mean()
    got = out.assign(driver=future["driver"].to_numpy()).groupby("driver")["mean_s"].first()
    assert np.allclose(got.to_numpy(), expect.loc[got.index].to_numpy())


def test_m1_fits_synthetic_truth():
    lake, keys = make_lake()
    train, future = split(lake, keys[-1])
    out = get_lap_model("M1").fit(train, build_priors(lake, keys[-1])).predict(future)
    rmse = float(
        np.sqrt(np.mean((out["mean_s"].to_numpy() - future["lap_time_s"].to_numpy()) ** 2))
    )
    assert rmse < 0.5
    assert (out["sd_s"] > 0).all()


def test_leakage_conjugate_update_equals_batch_fit():
    """Sequential exact updates equal the batch fit (SPEC §6.1)."""
    lake, keys = make_lake()
    target = keys[-1]
    train, future = split(lake, target, 0.75)
    priors = build_priors(lake, target)
    fixed = {"mu0_s": 90.0, "ref_temp_c": 30.0, "sigma_s": 0.4}
    model = get_lap_model("M1", conformal=False, **fixed)
    clean = train[train["is_clean"]]
    first, second = clean[clean["lap"] <= 15], clean[clean["lap"] > 15]
    batch = model.fit(clean, priors)
    seq = model.fit(first, priors).update(second)
    a, b = batch.predict(future), seq.predict(future)
    assert np.allclose(a["mean_s"], b["mean_s"], atol=1e-8)
    assert np.allclose(a["sd_s"], b["sd_s"], atol=1e-8)
    seq3 = (
        model.fit(clean[clean["lap"] <= 10], priors)
        .update(clean[(clean["lap"] > 10) & (clean["lap"] <= 20)])
        .update(clean[clean["lap"] > 20])
    )
    assert np.allclose(a["mean_s"], seq3.predict(future)["mean_s"], atol=1e-8)


def test_update_handles_new_driver():
    lake, keys = make_lake()
    train, future = split(lake, keys[-1])
    clean = train[train["is_clean"]]
    model = get_lap_model("M1", conformal=False, mu0_s=90.0, ref_temp_c=30.0, sigma_s=0.4)
    priors = build_priors(lake, keys[-1])
    partial = model.fit(clean[clean["driver"] != "FFF"], priors)
    fff = future[future["driver"] == "FFF"]
    assert partial.predict(fff)["mean_s"].isna().all()
    full = partial.update(clean[clean["driver"] == "FFF"])
    assert full.predict(fff)["mean_s"].notna().all()


def test_leakage_priors_ignore_target_and_later_races():
    lake, keys = make_lake(extra_rounds=2)
    target = keys[5]
    base = build_priors(lake, target)
    assert target not in base.source_races
    assert all((k.season, k.round) < (target.season, target.round) for k in base.source_races)
    laps = lake["laps"].copy()
    hit = _order(laps) >= target.season * 100 + target.round
    laps.loc[hit, "lap_time_s"] += 7.0 * laps.loc[hit, "tyre_age"]
    other = build_priors({**lake, "laps": laps}, target)
    assert other.names == base.names
    assert np.array_equal(other.mean, base.mean)
    assert np.array_equal(other.cov, base.cov)
    assert other.sigma_s == base.sigma_s
    assert other.source_races == base.source_races


def test_leakage_priors_use_earlier_races():
    lake, keys = make_lake(extra_rounds=2)
    target = keys[5]
    base = build_priors(lake, target)
    laps = lake["laps"].copy()
    earlier = _order(laps) < target.season * 100 + target.round
    laps.loc[earlier, "lap_time_s"] += 0.3 * laps.loc[earlier, "tyre_age"]
    moved = build_priors({**lake, "laps": laps}, target)
    assert not np.allclose(moved.mean, base.mean)


def test_leakage_m1_forecast_ignores_future_laps_of_target_and_later_races():
    lake, keys = make_lake(extra_rounds=2)
    target = keys[4]
    last = cutoff_lap(TOTAL_LAPS, 0.5)

    def forecast(lk):
        lp = lk["laps"]
        race = lp[(lp["season"] == target.season) & (lp["round"] == target.round)]
        fut = race[(race["lap"] > last) & race["is_clean"]]
        priors = build_priors(lk, target)
        return get_lap_model("M1").fit(training_laps(race, last), priors).predict(fut)

    base = forecast(lake)
    pert = lake["laps"].copy()
    in_race = (pert["season"] == target.season) & (pert["round"] == target.round)
    later = _order(pert) > target.season * 100 + target.round
    pert.loc[in_race & (pert["lap"] > last), "lap_time_s"] += 30.0
    pert.loc[later, "lap_time_s"] += 5.0
    out = forecast({**lake, "laps": pert})
    for c in FORECAST_COLUMNS[2:]:
        assert np.allclose(base[c], out[c], atol=1e-9, equal_nan=True)


def test_leakage_calibration_uses_earlier_races_only():
    lake, keys = make_lake(extra_rounds=2)
    target = keys[5]
    base = build_priors(lake, target)
    laps = lake["laps"].copy()
    hit = _order(laps) >= target.season * 100 + target.round
    laps.loc[hit, "lap_time_s"] += np.random.default_rng(0).normal(0, 5, int(hit.sum()))
    other = build_priors({**lake, "laps": laps}, target)
    assert dict(other.calibration) == dict(base.calibration)  # type: ignore[attr-defined]


def test_m0b_uses_prior_shared_terms():
    lake, keys = make_lake()
    train, future = split(lake, keys[-1])
    priors = build_priors(lake, keys[-1])
    out = get_lap_model("M0b").fit(train, priors).predict(future)
    assert out["mean_s"].notna().all()
    bump = np.array([0, 0, 0.02, 0.02, 0.02, 0, 0.0])
    out2 = get_lap_model("M0b").fit(train, replace(priors, mean=priors.mean + bump)).predict(future)
    assert not np.allclose(out["mean_s"], out2["mean_s"])


def test_conformal_changes_only_widths():
    lake, keys = make_lake()
    train, future = split(lake, keys[-1])
    priors = build_priors(lake, keys[-1])
    raw = get_lap_model("M1", conformal=False).fit(train, priors).predict(future)
    cal = get_lap_model("M1", conformal=True).fit(train, priors).predict(future)
    assert np.allclose(raw["mean_s"], cal["mean_s"])
    assert (cal["sd_s"] > 0).all()
    assert "lo80_raw_s" in cal.columns


@pytest.mark.parametrize("bad", ["M9", ""])
def test_registry_rejects_unknown(bad):
    with pytest.raises(KeyError):
        get_lap_model(bad)
