"""Phase 9: root-cause analysis, release watch, prioritisation, strategy views."""
import numpy as np
import pandas as pd
import pytest

from basis.workbench import lexicon

from . import synth


@pytest.fixture(scope="module")
def analysed(tmp_path_factory):
    """Two analysed synthetic projects: refunds jump 4× with release 2.0.1 in 's'; 't' is a calm competitor."""
    from basis.evidence.engine import build_evidence
    from basis.understand.embed import TfidfEmbedder
    from basis.understand.pipeline import understand
    tmp = tmp_path_factory.mktemp("p9")
    synth.seed(tmp, app_key="s", weeks=24)
    synth.seed(tmp, app_key="t", weeks=24, seed_=3, fresh=False)
    for app in ("s", "t"):
        understand(app, embedder=TfidfEmbedder(dims=64), min_cluster_size=60, check_stability=False, llm="none")
        build_evidence(app, llm="none")
    from basis.workbench import context
    f, meta, _ = context.frame("s")
    refund = max(meta, key=lambda i: f[(f.issue_id == i) & f.text_norm.str.contains("refund")].shape[0])
    return {"refund": int(refund)}


# --------------------------------------------------------------------------- lexicon
def test_lexicon_tags_requests_and_causes():
    t = pd.Series(["refund not received after cancel", "otp not coming on login", "please add dark mode option",
                   "app crashes after the update because of a bug"])
    tags = lexicon.tag(t, "journey")
    assert tags.loc[0, "Refund and cancellation"] and tags.loc[1, "Account and login"]
    assert tags.loc[3, "App performance"]
    assert lexicon.is_request(t).tolist() == [False, False, True, False]
    assert lexicon.cause_spans("app crashes after the update because of a bug")[0].startswith("the update")


def test_distinctive_terms_prefer_specific_words():
    target = pd.Series(["refund not credited", "refund pending for days", "refund still pending"] * 10)
    background = pd.Series(["otp not received", "video buffering", "worst app ever"] * 30)
    terms = [t["term"] for t in lexicon.distinctive_terms(target, background, top=5)]
    assert terms[0].startswith("refund") and "worst" not in terms


# --------------------------------------------------------------------------- root cause
def test_root_cause_finds_the_release_and_the_journey_step(analysed):
    from basis.workbench import rootcause
    r = rootcause.analyse("s", analysed["refund"])
    bones = {b["name"]: [f["label"] for f in b["factors"]] for b in r["fishbone"]["bones"]}
    assert any("2.0.1" in x for x in bones["Release and platform"])
    assert "Refund and cancellation" in bones["Journey step"]
    assert all(f["q"] is None or f["q"] < 0.05 for b in r["fishbone"]["bones"] for f in b["factors"])
    w = {x["level"]: x for x in r["whys"]}
    assert w[1]["status"] == "confirmed"
    assert w[2]["status"] in ("confirmed", "weak") and "2.0.1" in w[2]["answer"]
    assert len(r["whys"]) == 5 and all(0 <= x["confidence"] <= 1 for x in r["whys"])
    # the competitor's matched problem didn't jump, so if a match exists the verdict points inward
    assert r["world"]["verdict"] in ("us", "unknown", "mixed")
    assert "2.0.1" in r["ticket"]["markdown"] and r["ticket"]["title"]


def test_root_cause_refuses_tiny_problems(analysed):
    from basis.workbench import context, rootcause
    f, meta, _ = context.frame("s")
    counts = f[f.is_complaint].issue_id.value_counts()
    small = [i for i in meta if counts.get(i, 0) < 30]
    if small:
        with pytest.raises(ValueError):
            rootcause.analyse("s", small[0])


# --------------------------------------------------------------------------- release watch
def test_sprt_alarm_and_clear():
    from basis.workbench.release_watch import _sprt
    rng = np.random.default_rng(0)
    bad = (rng.random(400) < 0.30).astype(int)          # true share 30% vs baseline 10%
    ok = (rng.random(2000) < 0.10).astype(int)
    assert _sprt(bad, 0.10, 0.05)[0] == "alarm"
    assert _sprt(ok, 0.10, 0.05)[0] == "cleared"


def test_release_watch_flags_the_planted_regression_early(analysed):
    from basis.workbench import release_watch
    w = release_watch.watch("s")
    rel = next(r for r in w["history"] if r["version"] == "2.0.1")
    hit = [a for a in rel["alarms"] if a["issue_id"] == analysed["refund"]]
    assert hit and hit[0]["day"] <= 10                   # caught in the first days, not at month-end
    assert w["backtest"] and w["backtest"]["caught"] >= 1


# --------------------------------------------------------------------------- prioritise / fix plan
def test_prioritise_sizes_and_scores(analysed):
    from basis.workbench import prioritize
    p = prioritize.prioritise("s", rate_low=0.01, rate_high=0.02, weeks=4)
    r = next(x for x in p["rows"] if x["issue_id"] == analysed["refund"])
    assert r["affected"]["low"] < r["affected"]["mid"] < r["affected"]["high"]
    assert r["rice"] is None
    prioritize.set_efforts("s", {str(analysed["refund"]): 2})
    r2 = next(x for x in prioritize.prioritise("s")["rows"] if x["issue_id"] == analysed["refund"])
    assert r2["rice"] == pytest.approx(r2["reach_quarter"] * r2["impact"] * r2["confidence"] / 2)
    assert prioritize.to_csv("s").splitlines()[0].startswith("rank,problem")
    with pytest.raises(ValueError):
        prioritize.prioritise("s", rate_low=0.5, rate_high=0.1)


def test_fix_plan_needs_more_weeks_for_smaller_drops(analysed):
    from basis.workbench import prioritize
    a = prioritize.fix_plan("s", analysed["refund"], drop=0.5)
    b = prioritize.fix_plan("s", analysed["refund"], drop=0.1)
    assert a["weeks_needed"] and (b["weeks_needed"] is None or b["weeks_needed"] >= a["weeks_needed"])
    drops = [c["detectable_drop"] for c in a["curve"]]
    assert drops == sorted(drops, reverse=True)          # more weeks → smaller detectable drop


# --------------------------------------------------------------------------- strategy
def test_gap_and_requests(analysed):
    from basis.workbench import strategy
    g = strategy.gap("s", "t")
    steps = {r["step"]: r for r in g["steps"]}
    assert "Refund and cancellation" in steps
    assert all(r["verdict"] in ("their_strength", "they_lead", "you_lead", "your_strength", "mixed", "even")
               for r in g["steps"])
    with pytest.raises(ValueError):
        strategy.gap("s", "s")
    fr = strategy.feature_requests("s")
    assert fr["requests"] >= 0 and isinstance(fr["themes"], list)


def test_api_routes(analysed):
    from fastapi.testclient import TestClient
    from basis.api.app import create_app
    from basis.api.jobs import JobManager
    with TestClient(create_app(JobManager(mode="thread"))) as c:
        tok = c.post("/api/auth/signup", json={"email": "pm@x.io", "name": "PM", "password": "maple-river-lamp"}).json()["token"]
        c.headers["Authorization"] = f"Bearer {tok}"
        iid = analysed["refund"]
        rc = c.get(f"/api/projects/s/issues/{iid}/root-cause")
        assert rc.status_code == 200
        bl = rc.json()["bottom_line"]
        assert bl["headline"] and bl["points"] and bl["next"] and bl["confidence"] in ("High", "Medium", "Low")
        ch = c.get("/api/projects/s/churn?weeks=12&arpu=300")
        assert ch.status_code == 200 and "share" in ch.json()
        assert c.get(f"/api/projects/s/issues/{iid}/fix-plan?drop=0.3").json()["weeks_needed"]
        assert c.get("/api/projects/s/release-watch").status_code == 200
        assert c.get("/api/projects/s/prioritise").json()["rows"]
        assert c.put("/api/projects/s/prioritise/effort", json={str(iid): 3}).json()[str(iid)] == 3
        r = c.get("/api/projects/s/prioritise.csv")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
        assert c.get("/api/projects/s/strategy/gap?other=t").status_code == 200
        assert c.get("/api/projects/s/strategy/competitors").json()[0]["app_key"] == "t"
        assert c.get("/api/projects/s/strategy/requests").status_code == 200
