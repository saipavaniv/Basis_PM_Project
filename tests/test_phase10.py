"""Password reset by email, crash responses and competitor overlap."""
from __future__ import annotations

import re

import pytest


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    from basis import config, db
    config.set_settings(config.Settings(data_dir=tmp_path, reports_dir=tmp_path / "reports"))
    db._engines.clear()
    from fastapi.testclient import TestClient
    from basis.api.app import create_app
    from basis import auth
    auth._reset_requests.clear()
    c = TestClient(create_app(), raise_server_exceptions=False)
    r = c.post("/api/auth/signup", json={"email": "owner@acme.io", "name": "Asha Rao", "password": "quiet orbit harbor 7"})
    assert r.status_code == 200, r.text
    return c


def _sent(monkeypatch):
    from basis import mailer
    box = []
    monkeypatch.setattr(mailer, "send", lambda to, subject, text, html=None, background=True: box.append((to, subject, text)))
    return box


def test_reset_flow(client, monkeypatch):
    box = _sent(monkeypatch)
    assert client.post("/api/auth/forgot", json={"email": "nobody@acme.io"}).json()["ok"] is True
    assert box == []                                           # unknown email: same answer, no mail
    assert client.post("/api/auth/forgot", json={"email": "Owner@Acme.io "}).status_code == 200
    to, subject, text = box[-1]
    assert to == "owner@acme.io" and "reset" in subject.lower()
    token = re.search(r"/reset#t=([\w-]+)", text).group(1)
    assert client.post("/api/auth/reset/check", json={"token": token}).json()["email"].endswith("@acme.io")
    assert client.post("/api/auth/reset", json={"token": token, "password": "password123"}).status_code == 400
    r = client.post("/api/auth/reset", json={"token": token, "password": "violet canyon ledger 42"})
    assert r.status_code == 200 and r.json()["token"]
    assert client.post("/api/auth/reset", json={"token": token, "password": "another fresh phrase 9"}).status_code == 403
    assert client.post("/api/auth/login", json={"email": "owner@acme.io", "password": "violet canyon ledger 42"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "owner@acme.io", "password": "quiet orbit harbor 7"}).status_code == 401


def test_old_link_dies_when_new_one_sent_and_rate_limit(client, monkeypatch):
    box = _sent(monkeypatch)
    client.post("/api/auth/forgot", json={"email": "owner@acme.io"})
    client.post("/api/auth/forgot", json={"email": "owner@acme.io"})
    first = re.search(r"#t=([\w-]+)", box[0][2]).group(1)
    second = re.search(r"#t=([\w-]+)", box[1][2]).group(1)
    assert client.post("/api/auth/reset/check", json={"token": first}).status_code == 403
    assert client.post("/api/auth/reset/check", json={"token": second}).status_code == 200
    for _ in range(5):
        client.post("/api/auth/forgot", json={"email": "owner@acme.io"})
    assert len(box) == 3                                       # 3 per hour per email


def test_reset_signs_out_other_sessions(client, monkeypatch):
    box = _sent(monkeypatch)
    old = client.post("/api/auth/login", json={"email": "owner@acme.io", "password": "quiet orbit harbor 7"}).json()["token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {old}"}).status_code == 200
    client.post("/api/auth/forgot", json={"email": "owner@acme.io"})
    token = re.search(r"#t=([\w-]+)", box[-1][2]).group(1)
    client.post("/api/auth/reset", json={"token": token, "password": "violet canyon ledger 42"})
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {old}"}).status_code in (401, 403)


def test_outbox_without_smtp(tmp_path, monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    from basis import config, mailer
    config.set_settings(config.Settings(data_dir=tmp_path, reports_dir=tmp_path / "reports"))
    mailer.send("a@b.c", "Hello", "body text", "<p>hi</p>", background=False)
    files = list((config.get_settings().data_dir / "outbox").glob("*.eml"))
    assert files and b"body text" in files[0].read_bytes()


def test_crash_keeps_cors_headers(client):
    from basis.api.app import create_app
    from fastapi.testclient import TestClient
    app = create_app()

    @app.get("/api/_boom")
    def boom():
        raise RuntimeError("kaboom")
    r = TestClient(app, raise_server_exceptions=False).get("/api/_boom", headers={"Origin": "http://127.0.0.1:3100"})
    assert r.status_code == 500 and r.headers.get("access-control-allow-origin") == "http://127.0.0.1:3100"
    assert "kaboom" not in r.text


def test_leave_intent_phrases():
    import pandas as pd
    from basis.workbench import churn
    rx = churn._brand_regex({"zomato": "Zomato", "blinkit": "Blinkit"})
    yes = ["Uninstalled. Worst support ever", "I cancelled my subscription today, too expensive",
           "never ordering from this app again", "switching to zomato, at least they refund",
           "time to switch to other upi apps", "bas ab app chhod diya", "deleted my account after this",
           "First and last time using this app", "good bye to your services"]
    no = ["I uninstalled and reinstalled but it still crashes", "can't uninstall this app from my phone",
          "installed and uninstalled 5 times, still white screen", "I tried uninstalling, cleared cache, nothing",
          "app ne kaam karna chhod diya", "I nearly cancelled my subscription but the new season is great",
          "order was cancelled by the restaurant", "zomato delivered late", "ticket not book very poor app again",
          "uninstalled it and again installed but it doesn't open"]
    got = churn.leave_intent(pd.Series(yes + no), rx).tolist()
    assert got[:len(yes)] == [True] * len(yes), [t for t, g in zip(yes, got) if not g]
    assert got[len(yes):] == [False] * len(no), [t for t, g in zip(no, got[len(yes):]) if g]


def test_tunnel_visitors_are_remote_and_demo_account_is_protected(client, monkeypatch):
    # a request through Cloudflare carries CF-Connecting-IP: it must not count as "this computer"
    from basis import auth
    from basis.cli import main
    monkeypatch.setenv("BASIS_DEMO_EMAILS", "demo@basis.app")
    assert main(["demo-user", "--email", "demo@basis.app", "--password", "open sesame river 9"]) in (0, None)
    s = client.post("/api/auth/login", json={"email": "demo@basis.app", "password": "open sesame river 9"}).json()
    assert s["user"]["role"] == "viewer"
    h = {"Authorization": f"Bearer {s['token']}"}
    assert client.post("/api/auth/password", headers=h, json={"current": "open sesame river 9", "new": "hijacked phrase 77"}).status_code == 403
    assert client.post("/api/auth/logout-all", headers=h).status_code == 403
    for _ in range(8):                                 # wrong guesses can't lock the shared account
        client.post("/api/auth/login", json={"email": "demo@basis.app", "password": "nope"},
                    headers={"CF-Connecting-IP": f"203.0.113.{_}"})
    assert client.post("/api/auth/login", json={"email": "demo@basis.app", "password": "open sesame river 9"},
                       headers={"CF-Connecting-IP": "198.51.100.7"}).status_code == 200
    # owner signup is refused for tunnelled (remote) requests even on a fresh install
    monkeypatch.setattr(auth, "has_users", lambda: False)
    r = client.post("/api/auth/signup", headers={"CF-Connecting-IP": "203.0.113.50"},
                    json={"email": "x@evil.io", "name": "X", "password": "some long phrase 42"})
    assert r.status_code == 403


def test_public_url_is_allowed_by_cors(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from basis import config, db
    from basis.api.app import create_app
    config.set_settings(config.Settings(data_dir=tmp_path, reports_dir=tmp_path / "r", public_url="https://basis-sai.vercel.app"))
    db._engines.clear()
    c = TestClient(create_app())
    r = c.options("/api/health", headers={"Origin": "https://basis-sai.vercel.app", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") == "https://basis-sai.vercel.app"
    r = c.options("/api/health", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") is None
