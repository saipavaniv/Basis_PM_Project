"""Phase 7: the API — auth & roles, projects, evidence inspector, investigation tools, reports, jobs."""
import pytest
from fastapi.testclient import TestClient

from basis import llm
from basis.understand.embed import TfidfEmbedder

from . import synth


@pytest.fixture(scope="module")
def api(tmp_path_factory):
    from basis.api.app import create_app
    from basis.evidence.engine import build_evidence
    from basis.understand.pipeline import understand
    from basis.workbench import context
    tmp = tmp_path_factory.mktemp("p7")
    synth.seed(tmp)
    llm.register_callable(synth.fake_llm, "fake")
    understand("s", embedder=TfidfEmbedder(dims=64), min_cluster_size=80, check_stability=False)
    llm._registered = None
    build_evidence("s", llm="none")
    context.clear_cache()
    from basis.api.jobs import JobManager
    with TestClient(create_app(JobManager(mode="thread"))) as c:
        tok = c.post("/api/auth/signup", json={"email": "owner@x.io", "name": "Ada Owner", "password": "maple-river-lamp"}).json()
        c.headers["Authorization"] = f"Bearer {tok['token']}"
        yield c


def test_auth_roles_and_invites(api):
    assert api.get("/api/health").json()["needs_setup"] is False
    me = api.get("/api/auth/me").json()
    assert me["user"]["role"] == "owner" and "password_hash" not in me["user"]
    # second signup without invite is refused; with invite gets the invite's role
    r = api.post("/api/auth/signup", json={"email": "v@x.io", "name": "Vi", "password": "maple-river-lamp"})
    assert r.status_code == 403
    code = api.post("/api/workspace/invites", json={"role": "viewer"}).json()["code"]
    assert api.get(f"/api/invites/{code}").json()["role"] == "viewer"
    v = api.post("/api/auth/signup", json={"email": "v@x.io", "name": "Vi", "password": "maple-river-lamp", "invite": code}).json()
    hv = {"Authorization": f"Bearer {v['token']}"}
    assert api.get("/api/projects", headers=hv).status_code == 200                       # viewers read
    assert api.post("/api/projects/s/custom-issues", json={"name": "x"}, headers=hv).status_code == 403
    assert api.post("/api/auth/signup", json={"email": "z@x.io", "name": "Z", "password": "maple-river-lamp",
                                             "invite": code}).status_code == 403          # invite is single-use
    assert api.post("/api/auth/login", json={"email": "owner@x.io", "password": "wrong-pass"}).status_code == 401
    assert api.get("/api/projects", headers={"Authorization": "Bearer forged.token"}).status_code == 401
    assert api.get("/api/projects", headers={"Authorization": ""}).status_code == 401


def test_security_hardening(api):
    from basis import auth
    # weak passwords are refused
    code = api.post("/api/workspace/invites", json={"role": "editor"}).json()["code"]
    for weak in ("password123", "aaaaaaaaaaaa", "eve.smith-2026"):
        r = api.post("/api/auth/signup", json={"email": "eve.smith@x.io", "name": "Eve", "password": weak, "invite": code})
        assert r.status_code in (400, 422), weak
    # tokens in the URL are not accepted; responses carry security headers; no stack traces leak
    tok = api.headers["Authorization"][7:]
    assert api.get(f"/api/projects?token={tok}", headers={"Authorization": ""}).status_code == 401
    r = api.get("/api/health")
    assert r.headers["X-Frame-Options"] == "DENY" and r.headers["Cache-Control"] == "no-store"
    assert api.get("/docs").status_code == 404 and api.get("/openapi.json").status_code == 404
    # oversized bodies are refused before they are read
    assert api.post("/api/auth/login", content=b"x" * 10, headers={"content-length": "5000000",
                                                                  "content-type": "application/json"}).status_code == 413
    # brute force: the 6th wrong password in a row is locked out, even if correct
    auth._fails.clear()
    for _ in range(5):
        assert api.post("/api/auth/login", json={"email": "owner@x.io", "password": "nope-nope-nope"}).status_code == 401
    assert api.post("/api/auth/login", json={"email": "owner@x.io", "password": "maple-river-lamp"}).status_code == 429
    auth._fails.clear()
    # sign out everywhere: the old token stops working, a new sign-in works
    other = api.post("/api/auth/login", json={"email": "owner@x.io", "password": "maple-river-lamp"}).json()["token"]
    assert api.post("/api/auth/logout-all", headers={"Authorization": f"Bearer {other}"}).json()["ok"]
    assert api.get("/api/projects", headers={"Authorization": f"Bearer {other}"}).status_code == 401
    fresh = api.post("/api/auth/login", json={"email": "owner@x.io", "password": "maple-river-lamp"}).json()["token"]
    api.headers["Authorization"] = f"Bearer {fresh}"
    assert api.get("/api/projects").status_code == 200


def test_projects_overview_and_reviews(api):
    ps = api.get("/api/projects").json()
    s = next(p for p in ps if p["app_key"] == "s")
    assert s["status"] == "analysed" and s["issues"] > 0
    ov = api.get("/api/projects/s/overview").json()
    assert len(ov["weeks"]) == len(ov["series"]["total"]) and ov["top_issues"]
    page = api.get("/api/projects/s/reviews", params={"rating": [1], "limit": 5}).json()
    assert page["total"] > 0 and all(x["rating"] == 1 for x in page["items"])
    assert all("original_text" in x and "missing" in x for x in page["items"])
    fa = api.get("/api/projects/s/reviews/facets").json()
    assert fa["funnel"]["collected"] >= fa["funnel"]["kept"] >= fa["funnel"]["complaints"]
    assert api.get("/api/projects/nope/overview").status_code == 404


def test_inspector_labels_and_quality(api):
    issues = api.get("/api/projects/s/issues").json()
    a, b = issues[0]["issue_id"], issues[1]["issue_id"]
    d = api.get(f"/api/projects/s/issues/{a}").json()
    assert d["claims"] and d["denominators"]["issue_reviews"] > 0 and d["limitations"]
    page = api.get(f"/api/projects/s/issues/{a}/reviews", params={"limit": 6}).json()
    ids = [x["review_id"] for x in page["items"]]
    api.post(f"/api/projects/s/issues/{a}/labels", json={"review_ids": ids[:4], "action": "confirm"})
    r = api.post(f"/api/projects/s/issues/{a}/labels", json={"review_ids": ids[4:6], "action": "move", "target_issue_id": b})
    assert r.json()["quality"]["inspected"] == 6 and r.json()["quality"]["precision"] == pytest.approx(4 / 6)
    moved = api.get(f"/api/projects/s/issues/{b}/reviews", params={"limit": 200}).json()
    assert {x["review_id"] for x in moved["items"] if x["moved_in"]} == set(ids[4:6])
    left = api.get(f"/api/projects/s/issues/{a}/reviews", params={"limit": 200}).json()
    assert not set(ids[4:6]) & {x["review_id"] for x in left["items"]}
    ci = api.post("/api/projects/s/custom-issues", json={"name": "Coupon codes"}).json()
    api.post(f"/api/projects/s/issues/{a}/labels", json={"review_ids": ids[:1], "action": "move", "target_custom_id": ci["id"]})
    assert api.get(f"/api/projects/s/custom-issues/{ci['id']}/reviews").json()[0]["review_id"] == ids[0]
    assert api.put(f"/api/projects/s/issues/{a}/name", json={"name": "Refunds never arrive"}).status_code == 200
    assert api.get(f"/api/projects/s/issues/{a}").json()["title"] == "Refunds never arrive"
    q = api.get("/api/projects/s/quality").json()
    assert q["overall"]["inspected"] >= 6


def _refund_issue(api):
    return api.post("/api/projects/s/hypotheses/parse", json={"text": "Refund problems increased after the latest update"}).json()


def test_hypothesis_parse_and_run_change(api):
    p = _refund_issue(api)
    spec = p["spec"]
    assert spec["kind"] == "change" and spec["direction"] == "up"
    assert spec["population"]["versions"] == "latest" and spec["comparison"]["versions"] == "previous"
    assert p["candidates"] and spec["issue_ids"]
    res = api.post("/api/projects/s/hypotheses/run", json={"text": p["text"], "spec": spec}).json()
    # the synthetic app's refund share jumps with v2.0.1, so a refund issue must test as higher
    assert res["verdict"] in ("supported", "partially_supported"), res["headline"]
    assert res["test"]["p_value"] < 0.05 and res["supporting"] and res["limitations"]
    assert any(h["id"] == res["id"] for h in api.get("/api/projects/s/hypotheses").json())
    # reproducible: same spec, same numbers
    again = api.post("/api/projects/s/hypotheses/run", json={"text": p["text"], "spec": spec, "save": False}).json()
    assert again["stats"] == res["stats"]


def test_hypothesis_primary_and_rating_and_validation(api):
    p = api.post("/api/projects/s/hypotheses/parse",
                 json={"text": "Video buffering is the main reason for negative reviews"}).json()
    assert p["spec"]["kind"] == "primary_driver" and p["spec"]["population"]["rating_max"] == 2
    res = api.post("/api/projects/s/hypotheses/run", json={"text": p["text"], "spec": p["spec"]}).json()
    assert res["verdict"] in ("supported", "partially_supported", "not_supported", "inconclusive")
    assert res["breakdown"] and sum(1 for b in res["breakdown"] if b["is_target"]) >= 1
    p2 = api.post("/api/projects/s/hypotheses/parse", json={"text": "OTP failures lead to lower ratings"}).json()
    assert p2["spec"]["kind"] == "rating_impact"
    bad = api.post("/api/projects/s/hypotheses/run", json={"text": "x", "spec": {"kind": "change", "issue_ids": [0]}})
    assert bad.status_code == 400


def test_challenge_compare_forecast(api):
    issues = api.get("/api/projects/s/issues").json()
    ch = api.post("/api/projects/s/challenges", json={"issue_id": issues[0]["issue_id"],
                                                     "alternative": "network connectivity"}).json()
    assert ch["verdict"] in ("holds", "partly_explained", "alternative_more_likely", "inconclusive")
    assert ch["checks"][0]["fraction"][1] > 0
    opts = api.get("/api/projects/s/compare/options").json()
    vs = [v["version"] for v in opts["versions"]]
    assert "2.0.1" in vs and "1.9.0" in vs
    cmp = api.post("/api/projects/s/compare", json={"mode": "versions", "a": "1.9.0", "b": "2.0.1"}).json()
    assert cmp["rows"] and cmp["a"]["reviews"] > 0 and any(r["status"] == "higher_in_b" for r in cmp["rows"])
    assert api.post("/api/projects/s/compare", json={"mode": "versions", "a": "9.9", "b": "2.0.1"}).status_code == 400
    f = api.get("/api/projects/s/forecast").json()
    assert f["rows"] and all(r["lo"] <= r["pred"] <= r["hi"] for r in f["rows"])


def test_decisions_and_outcome_check(api):
    iid = api.get("/api/projects/s/issues").json()[0]["issue_id"]
    d = api.post("/api/projects/s/decisions", json={"issue_id": iid, "decision": "Roll back the refund flow change",
                                                    "decided_at": "2026-07-06", "expected_direction": "down"}).json()
    assert d["evidence"]["claims"] and d["issue_signature"]["keywords"]
    d2 = api.patch(f"/api/projects/s/decisions/{d['id']}", json={"status": "shipped"}).json()
    assert d2["status"] == "shipped" and any("Status changed" in n["text"] for n in d2["notes"])
    chk = api.post(f"/api/projects/s/decisions/{d['id']}/check").json()
    assert chk["status"] in ("as_expected", "opposite", "no_clear_change", "too_early")
    assert "not proof" in chk["text"] or chk["status"] == "too_early"
    assert len(api.get("/api/projects/s/decisions").json()) == 1


def test_reports_preview_pdf_and_saved(api):
    secs = api.get("/api/projects/s/reports/sections").json()
    body = {"title": "Synth report", "sections": [{"key": s["key"], "note": "checked"} for s in secs["sections"]]}
    pv = api.post("/api/projects/s/reports/preview", json=body).json()
    assert [s["key"] for s in pv["sections"]] == [s["key"] for s in secs["sections"]]
    pdf = api.post("/api/projects/s/reports/pdf", json=body)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and len(pdf.content) > 3000
    saved = api.post("/api/projects/s/reports", json=body).json()
    assert api.get("/api/projects/s/reports").json()[0]["id"] == saved["id"]
    assert api.post("/api/projects/s/reports/preview",
                    json={"title": "x", "sections": [{"key": "nonsense"}]}).status_code == 400


def test_jobs_activity_search_latency(api):
    r = api.post("/api/projects/s/analyze", json={"steps": ["evidence"], "llm": "none"})
    assert r.status_code == 202
    jid = r.json()["job_id"]
    events = []
    with api.stream("GET", f"/api/jobs/{jid}/events") as s:
        for line in s.iter_lines():
            if line.startswith("event:"):
                events.append(line.split(":", 1)[1].strip())
            if events and events[-1] == "end":
                break
    job = api.get(f"/api/jobs/{jid}").json()
    assert job["status"] == "done", job.get("error")
    assert any(a["kind"] == "job_done" for a in api.get("/api/activity").json())
    res = api.get("/api/search", params={"q": "refund"}).json()
    assert res["issues"] or res["hypotheses"]
    assert api.get("/api/system/latency").json()
