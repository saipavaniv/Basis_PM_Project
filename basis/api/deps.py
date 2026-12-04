"""Shared API dependencies: who is calling, and are they allowed to?"""
from __future__ import annotations

from typing import Any

import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select

from .. import auth, db


def current_user(authorization: str | None = Header(None)) -> dict[str, Any]:
    """Bearer token from the Authorization header only. (Tokens in URLs end up in logs and browser history,
    so they are not accepted.)"""
    raw = None
    if authorization and authorization.lower().startswith("bearer "):
        raw = authorization[7:].strip()
    if not raw:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    try:
        return auth.get_user(auth.read_token(raw))
    except auth.AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


def editor(user: dict = Depends(current_user)) -> dict[str, Any]:
    if auth.ROLES.index(user["role"]) < auth.ROLES.index("editor"):
        raise HTTPException(status_code=403, detail="Viewers can't change anything. Ask the owner for editor access.")
    return user


def owner(user: dict = Depends(current_user)) -> dict[str, Any]:
    if user["role"] != "owner":
        raise HTTPException(status_code=403, detail="Only the workspace owner can do this.")
    return user


_hits: dict[str, deque] = defaultdict(deque)
_hits_lock = threading.Lock()


def rate_limit(per_minute: int):
    """Per-user limit for expensive endpoints (LLM calls, statistical tests), so one tab or a script can't
    exhaust the AI quota or the CPU."""
    def dep(user: dict = Depends(current_user)) -> dict[str, Any]:
        now = time.monotonic()
        key = f"{user['user_id']}:{per_minute}"
        with _hits_lock:
            q = _hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= per_minute:
                raise HTTPException(status_code=429, detail="Too many requests. Wait a minute and try again.",
                                    headers={"Retry-After": "60"})
            q.append(now)
        return user
    return dep


def project(app_key: str) -> str:
    if not app_key or len(app_key) > 80 or not all(c.isalnum() or c in "_-." for c in app_key):
        raise HTTPException(status_code=404, detail="No such project.")
    with db.connect() as conn:
        if not conn.execute(select(db.apps.c.app_key).where(db.apps.c.app_key == app_key)).first():
            raise HTTPException(status_code=404, detail=f"No project '{app_key}'.")
    return app_key
