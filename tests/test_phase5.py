"""Phase 5: walk-forward backtest on the synthetic app with a known future."""
import numpy as np
import pandas as pd
import pytest

from basis import db
from basis.backtest import harness, score
from basis.backtest.forecast import Forecaster
from basis.evidence.data import Panel
from basis.understand.embed import TfidfEmbedder

from . import synth


def test_cutoffs_never_use_incomplete_week():
    created = pd.Series(pd.date_range("2026-01-05", "2026-07-01", freq="D", tz="UTC"))
    cuts = harness.cutoffs(created)
    assert len(cuts) == 3
    last_week = pd.Timestamp("2026-06-29", tz="UTC")              # Monday of the week containing 1 July
    assert cuts[0][1] == last_week and all((e - c).days == 28 for c, e in cuts)


def test_center_fitted_on_train_matches_phase3():
    from basis.understand.cluster import center_by_language
    rng = np.random.default_rng(0)
    v = rng.normal(size=(200, 8)).astype(np.float32)
    langs = np.array(["en"] * 150 + ["hi"] * 50)
    a = center_by_language(v, langs)
    b = harness.apply_center(v, langs, harness.fit_center(v, langs))
    assert np.allclose(a, b, atol=1e-5)


def _panel(shares, n=200, weeks=30, seed=0):
    rng = np.random.default_rng(seed)
    counts = {i: rng.binomial(n, s(np.arange(weeks))).astype(float) for i, s in shares.items()}
    tot = np.full(weeks, float(n))
    return Panel(pd.date_range("2026-01-05", periods=weeks, freq="7D", tz="UTC"), tot * 2, tot, np.full(weeks, 3.0),
                 counts, {i: np.full(weeks, 2.0) for i in shares})


def test_forecaster_beats_naive_on_trending_series_and_is_calibrated():
    from basis import recipe as recipes
    shares = {0: lambda t: 0.05 + 0.006 * t, 1: lambda t: 0.30 - 0.004 * t, 2: lambda t: np.full_like(t, 0.15, float),
              3: lambda t: 0.02 + 0.003 * t, 4: lambda t: np.full_like(t, 0.08, float)}
    cfg = recipes.validate({})["forecast"]
    errs = {"model": 0.0, "naive": 0.0}
    hits = n = 0
    for seed in range(6):
        full = _panel(shares, n=1500, seed=seed, weeks=34)
        hist = full.head(30)
        out = Forecaster({**cfg, "model": "glm", "shrink_to_naive": 0.0}, 4).fit_predict(hist, list(shares), {}, 0.8)
        for i, f in out.items():
            y = full.counts[i][30:34].sum() / full.complaints[30:34].sum()
            errs["model"] += abs(f["pred"] - y)
            errs["naive"] += abs(f["naive"] - y)
            hits += f["lo"] <= y <= f["hi"]
            n += 1
    assert errs["model"] < errs["naive"]
    assert 0.6 <= hits / n <= 1.0


@pytest.fixture(scope="module")
def backtest(tmp_path_factory):
    from basis.backtest.runner import run_backtest
    tmp = tmp_path_factory.mktemp("p5")
    synth.seed(tmp)
    return run_backtest(apps=["s"], embedder=TfidfEmbedder(dims=64),
                        recipe={"understand": {"min_cluster_size_factor": 2.5}})


def test_backtest_runs_three_folds_without_leakage(backtest):
    bt = backtest
    assert len(bt["folds"]) == 3
    assert bt["skipped"] == {}
    for f in bt["folds"]:
        assert pd.Timestamp(f["end"]) - pd.Timestamp(f["cutoff"]) == pd.Timedelta(weeks=4)
        assert f["coverage_future"] > 0.5
    assert 0 <= bt["pus"] <= 100 and bt["ci"][0] <= bt["pus"] <= bt["ci"][1] + 1e-9
    parts = bt["components"]["parts"]
    assert set(parts) == {"coverage", "forecast", "rising", "priority", "calibration"}


def test_backtest_catches_the_planted_surge(backtest):
    """The fold whose future contains the v2.0.1 release must contain 'rising' refund issues."""
    fold = next(f for f in backtest["folds"] if pd.Timestamp(f["cutoff"]) <= synth.START_TS + pd.Timedelta(weeks=18)
                < pd.Timestamp(f["end"]))
    assert fold["rising"] >= 1


def test_backtest_persisted_and_paired_comparison(backtest):
    with db.connect() as conn:
        assert conn.execute(db.backtest_runs.select()).fetchall()
    same = score.paired(backtest["folds"], backtest["folds"], B=50)
    assert same["delta"] == 0 and same["p_improve"] == 0.0
