"""Phase 4: the statistics are correct on known inputs, and the engine finds the planted regression."""
import numpy as np
import pandas as pd
import pytest

from basis import db, llm
from basis.evidence import stats

from . import synth


# --------------------------------------------------------------------------- statistics
def test_wilson_matches_known_values():
    lo, hi = stats.wilson(10, 100)
    assert lo == pytest.approx(0.0552, abs=1e-3) and hi == pytest.approx(0.1744, abs=1e-3)
    assert stats.wilson(0, 0) == (0.0, 1.0)


def test_bh_fdr_matches_reference():
    p = [0.01, 0.04, 0.03, 0.005]
    q = stats.bh_fdr(p)
    assert np.allclose(q, [0.02, 0.04, 0.04, 0.02])


def test_binomial_trend_detects_growth_and_flat():
    rng = np.random.default_rng(0)
    n = np.full(12, 400)
    p = 0.05 * 1.15 ** np.arange(12)
    k = rng.binomial(n, p)
    tr = stats.binomial_trend(k, n)
    assert tr.p < 0.001 and 1.08 < tr.growth < 1.22 and tr.growth_lo > 1
    flat = stats.binomial_trend(rng.binomial(n, 0.1), n)
    assert flat.p > 0.01


def test_pelt_finds_the_single_change():
    rng = np.random.default_rng(1)
    n = np.full(30, 300)
    p = np.r_[np.full(18, 0.1), np.full(12, 0.3)]
    cps = stats.pelt_binomial(rng.binomial(n, p), n)
    assert len(cps) == 1 and abs(cps[0]["index"] - 18) <= 1 and cps[0]["direction"] == "up"
    assert cps[0]["p_value"] < 1e-6
    # pure noise → no change point
    assert stats.pelt_binomial(rng.binomial(n, 0.2), n) == []


def test_overdispersion_suppresses_false_change_points():
    rng = np.random.default_rng(2)
    n = np.full(40, 500)
    p = np.clip(0.2 + rng.normal(0, 0.04, 40), 0.01, 0.99)       # extra-binomial week-to-week noise
    k = rng.binomial(n, p)
    assert stats.dispersion(k, n) > 1.5
    assert len(stats.pelt_binomial(k, n)) <= 1


def test_mann_kendall_and_sen():
    x = np.arange(20) * 0.5 + np.random.default_rng(3).normal(0, 0.3, 20)
    mk = stats.mann_kendall(x)
    assert mk["p"] < 0.001 and mk["tau"] > 0.7
    s, lo, hi = stats.sens_slope(x)
    assert lo <= 0.5 <= hi and s == pytest.approx(0.5, abs=0.1)


def test_drag_bootstrap_is_sensible():
    issue = [80, 15, 5, 0, 0]          # issue reviewers rate ~1.25★
    rest = [100, 50, 100, 250, 500]    # everyone else ~3.9★
    d, lo, hi = stats.drag_bootstrap(issue, rest, B=500)
    expected = 100 / 1100 * ((100 + 100 + 300 + 1000 + 2500) / 1000 - 1.25)
    assert d == pytest.approx(expected, rel=1e-6) and lo < d < hi and lo > 0


def test_average_precision():
    assert stats.average_precision([1, 0, 1, 0], [0.9, 0.8, 0.7, 0.1]) == pytest.approx((1 + 2 / 3) / 2)


# --------------------------------------------------------------------------- engine end to end
_TRUTH: dict = {}


@pytest.fixture(scope="module")
def evidence(tmp_path_factory):
    from basis.evidence.engine import build_evidence
    from basis.understand.embed import TfidfEmbedder
    from basis.understand.pipeline import understand
    tmp = tmp_path_factory.mktemp("p4")
    _TRUTH.update(synth.seed(tmp))
    llm.register_callable(synth.fake_llm, "fake")
    try:
        understand("s", embedder=TfidfEmbedder(dims=64), min_cluster_size=80, check_stability=False)
        return build_evidence("s", llm="none")
    finally:
        llm._registered = None


def _majority(ev):
    """issue id → planted topic of most of its members (titles from the fake LLM can be fooled by mixed issues)."""
    from collections import Counter
    with db.connect() as conn:
        rows = conn.execute(db.issue_assignments.select().where(db.issue_assignments.c.run_id == ev["run_id"])).fetchall()
    by: dict = {}
    for r in rows:
        if r.issue_id >= 0:
            by.setdefault(r.issue_id, Counter())[_TRUTH[r.review_id]] += 1
    return {str(i): c.most_common(1)[0][0] for i, c in by.items()}


def _of(ev, topic):
    maj = _majority(ev)
    return [v for k, v in ev["issues"].items() if maj.get(k) == topic]


def test_engine_finds_planted_regression(evidence):
    ev = evidence
    assert ev["summary"]["weeks"] >= 24
    refund = _of(ev, "refund")
    assert refund, "refund issue must exist"
    # a rise in the week of the release (week 18), coinciding with release 2.0.1
    cps = [c for r in refund for c in r["change_points"] if c["direction"] == "up"]
    assert cps and any("2.0.1" in c["releases_near"] for c in cps)
    assert any(abs(pd.Timestamp(c["week"]) - (synth.START_TS + pd.Timedelta(weeks=synth.RELEASE_WEEK))).days <= 7 for c in cps)
    # version 2.0.1 flagged as a regression for refunds (FDR-controlled)
    regs = [g for r in refund for g in r["versions"]["regressions"]]
    assert any(g["version"] == "2.0.1" and g["lift"] > 2 for g in regs)
    # money problems are judged more severe than buffering, and a refund issue is in the top 3
    buffering = _of(ev, "buffering")
    assert min(r["severity"] for r in refund) > max(b["severity"] for b in buffering)
    top3 = {str(i) for i in ev["ranking"][:3]}
    assert any(str(r["issue_id"]) in top3 for r in refund)
    # the last 8 weeks are flat → no false alarms today
    assert ev["summary"]["alerts"] == 0


def test_early_warning_fires_right_after_release(evidence):
    """Rewind to two weeks after v2.0.1 shipped: the refund surge must raise an FDR-controlled alert."""
    from basis.evidence.analysis import analyze
    from basis.evidence.data import load_frame
    frame, meta, _ = load_frame("s", evidence["run_id"])
    as_of = synth.START_TS + pd.Timedelta(weeks=synth.RELEASE_WEEK + 2)
    res = analyze(frame, meta, None, as_of, with_versions=False, with_impact=False)
    maj = _majority(evidence)
    fired = {str(a["issue_id"]) for a in res["alerts"]}
    assert fired and all(maj[i] == "refund" for i in fired)


def test_engine_claims(evidence):
    claims = [c for v in evidence["issues"].values() for c in v["claims"]]
    types = {c["type"] for c in claims}
    assert {"reach", "change_point", "version_regression"} <= types
    assert all(c["text"] and c["issue_id"] is not None for c in claims)
def test_engine_persists(evidence):
    with db.connect() as conn:
        n = conn.execute(db.issue_evidence.select().where(db.issue_evidence.c.evidence_id == evidence["evidence_id"])).fetchall()
    assert len(n) == len(evidence["issues"])
    from basis.evidence.engine import load_latest
    assert load_latest("s")["evidence_id"] == evidence["evidence_id"]


def test_pm_brief_rejects_invented_numbers(evidence):
    from basis.evidence.claims import pm_brief
    ev = dict(evidence)
    ev["issues"] = {int(k): v for k, v in evidence["issues"].items()}
    good = llm.register_callable(lambda p, s: '{"headline": "Fix refunds first", "bullets": ["refunds"], "watch": "x"}', "g")
    assert pm_brief(good, "S", ev)["grounded"] is True
    bad = llm.register_callable(lambda p, s: '{"headline": "Refunds up 987.6% this week", "bullets": [], "watch": ""}', "b")
    assert pm_brief(bad, "S", ev)["grounded"] is False
    llm._registered = None
