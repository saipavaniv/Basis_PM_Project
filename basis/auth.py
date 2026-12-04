"""Accounts, roles and invites for the workspace.

Local-first and dependency-free: passwords are hashed with scrypt (stdlib), sessions are HMAC-signed
bearer tokens. Roles:  owner (people + settings)  >  editor (run analyses, label, decide)  >  viewer (read).
The first account created becomes the owner; everyone else joins through an invite code.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select, update

from . import db
from .config import get_settings

ROLES = ("viewer", "editor", "owner")
TOKEN_TTL_S = 7 * 24 * 3600

# brute-force protection: 5 wrong passwords for one email (or 20 from one address) in 15 minutes → 15-minute lock
MAX_FAILS_PER_EMAIL, MAX_FAILS_PER_IP, FAIL_WINDOW_S = 5, 20, 15 * 60
_fails: dict[str, list[float]] = {}
_fails_lock = threading.Lock()

# the most common passwords people use (blocked outright)
COMMON_PASSWORDS = frozenset("""
password password1 password123 passw0rd 123456789 1234567890 12345678 qwertyuiop qwerty123 iloveyou
admin123 administrator welcome123 letmein123 abc123456 1q2w3e4r5t football123 monkey123 sunshine123
princess123 dragon123 baseball123 changeme123 trustno1 superman123 india@123 india123 basis123 password@123
""".split())
INVITE_TTL = timedelta(days=7)


class AuthError(PermissionError):
    pass


# --------------------------------------------------------------------------- passwords
def check_password_strength(password: str, email: str = "", name: str = "") -> None:
    p = password or ""
    if len(p) < 10:
        raise ValueError("Use at least 10 characters for your password.")
    if len(p) > 200:
        raise ValueError("Passwords can be at most 200 characters.")
    low = p.lower()
    if low in COMMON_PASSWORDS or len(set(p)) < 5:
        raise ValueError("That password is too easy to guess. Try a short phrase of a few unrelated words.")
    local = (email or "").split("@")[0].lower()
    if (local and len(local) >= 4 and local in low) or (name and len(name) >= 4 and name.lower() in low):
        raise ValueError("Don't use your name or email in your password.")


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_b64, dk_b64 = stored.split("$")
        dk = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt_b64), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(dk, base64.b64decode(dk_b64))
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------------------- tokens
def _secret() -> bytes:
    s = get_settings()
    if s.secret_key:
        return s.secret_key.encode()
    path = s.data_dir / ".secret_key"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="utf-8")
        try:
            os.chmod(path, 0o600)                    # owner-only (no effect on Windows; data/ is git-ignored)
        except OSError:
            pass
    return path.read_text(encoding="utf-8").strip().encode()


def _token_version(user_id: int) -> int:
    with db.connect() as conn:
        v = conn.execute(select(db.kv.c.value).where(db.kv.c.key == f"tokver:{user_id}")).scalar()
    return int(v or 0)


def revoke_sessions(user_id: int) -> None:
    """Sign a user out everywhere: every token issued before now stops working."""
    v = _token_version(user_id) + 1
    with db.connect() as conn:
        db.upsert(conn, db.kv, [{"key": f"tokver:{user_id}", "value": v}], ["key"])


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def issue_token(user_id: int) -> str:
    body = _b64(json.dumps({"u": user_id, "v": _token_version(user_id),
                            "exp": int(time.time()) + TOKEN_TTL_S}).encode())
    sig = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def read_token(token: str) -> int:
    try:
        body, sig = token.split(".")
    except ValueError as exc:
        raise AuthError("Malformed session token.") from exc
    good = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, good):
        raise AuthError("Invalid session. Sign in again.")
    data = json.loads(_unb64(body))
    if data["exp"] < time.time():
        raise AuthError("Session expired. Sign in again.")
    if int(data.get("v", 0)) != _token_version(int(data["u"])):
        raise AuthError("You were signed out. Sign in again.")
    return int(data["u"])


# --------------------------------------------------------------------------- users
def _public(row: Any) -> dict[str, Any]:
    r = dict(row._mapping if hasattr(row, "_mapping") else row)
    r.pop("password_hash", None)
    return r


def has_users() -> bool:
    with db.connect() as conn:
        return bool(conn.execute(select(func.count()).select_from(db.users)).scalar())


def signup(email: str, name: str, password: str, invite_code: str | None = None) -> dict[str, Any]:
    email = email.strip().lower()
    if "@" not in email or len(email) > 200:
        raise ValueError("Enter a valid email address.")
    if not name.strip():
        raise ValueError("Enter your name.")
    check_password_strength(password, email, name.strip())
    pw = hash_password(password)
    now = db.utcnow()
    with db.connect() as conn:
        first = not conn.execute(select(func.count()).select_from(db.users)).scalar()
        role = "owner"
        if not first:
            if not invite_code:
                raise AuthError("This workspace already has an owner. Ask them for an invite link.")
            inv = conn.execute(select(db.invites).where(db.invites.c.code == invite_code)).first()
            if inv is None or inv.used_by is not None:
                raise AuthError("This invite link is invalid or has already been used.")
            if db.as_utc(inv.expires_at) < now:
                raise AuthError("This invite link has expired. Ask for a new one.")
            role = inv.role
        if conn.execute(select(db.users.c.user_id).where(db.users.c.email == email)).first():
            raise ValueError("An account with this email already exists. Sign in instead.")
        uid = conn.execute(db.users.insert().values(email=email, name=name.strip()[:120], password_hash=pw, role=role,
                                                    created_at=now)).inserted_primary_key[0]
        if not first:
            conn.execute(update(db.invites).where(db.invites.c.code == invite_code).values(used_by=uid, used_at=now))
    log_activity(uid, None, "member", f"{name.strip()} joined the workspace as {role}")
    return {"token": issue_token(uid), "user": get_user(uid)}


_DUMMY_HASH: str | None = None


def _recent(key: str, now: float) -> list[float]:
    times = [t for t in _fails.get(key, []) if now - t < FAIL_WINDOW_S]
    _fails[key] = times
    return times


def login(email: str, password: str, ip: str = "?") -> dict[str, Any]:
    global _DUMMY_HASH
    email = (email or "").strip().lower()
    now = time.time()
    with _fails_lock:
        locked = (len(_recent("e:" + email, now)) >= MAX_FAILS_PER_EMAIL and email not in demo_emails()) or \
            len(_recent("i:" + ip, now)) >= MAX_FAILS_PER_IP
    if locked:
        raise LoginLocked("Too many wrong passwords. Wait 15 minutes and try again.")
    with db.connect() as conn:
        row = conn.execute(select(db.users).where(db.users.c.email == email)).first()
    if row is None:                         # same work either way, so timing doesn't reveal which emails exist
        _DUMMY_HASH = _DUMMY_HASH or hash_password(secrets.token_hex(8))
        verify_password(password, _DUMMY_HASH)
        ok = False
    else:
        ok = verify_password(password, row.password_hash)
    if not ok:
        with _fails_lock:
            _fails.setdefault("e:" + email, []).append(now)
            _fails.setdefault("i:" + ip, []).append(now)
        if row is not None:
            log_activity(row.user_id, None, "security", "Failed sign-in attempt")
        raise AuthError("Email or password is incorrect.")
    with _fails_lock:
        _fails.pop("e:" + email, None)
    return {"token": issue_token(row.user_id), "user": _public(row)}


class LoginLocked(AuthError):
    pass


def demo_emails() -> set[str]:
    """Shared read-only demo accounts (BASIS_DEMO_EMAILS): their password can't be changed or reset by visitors,
    and wrong guesses can't lock them."""
    return {e.strip().lower() for e in os.environ.get("BASIS_DEMO_EMAILS", "").split(",") if e.strip()}


def change_password(user_id: int, current: str, new: str) -> dict[str, Any]:
    with db.connect() as conn:
        row = conn.execute(select(db.users).where(db.users.c.user_id == user_id)).first()
    if row is not None and row.email in demo_emails():
        raise AuthError("This is the shared demo account, so its password can't be changed.")
    if row is None or not verify_password(current, row.password_hash):
        raise AuthError("Your current password is incorrect.")
    check_password_strength(new, row.email, row.name)
    with db.connect() as conn:
        conn.execute(update(db.users).where(db.users.c.user_id == user_id).values(password_hash=hash_password(new)))
    revoke_sessions(user_id)                 # every other device is signed out
    log_activity(user_id, None, "security", "Changed password; signed out other sessions")
    return {"token": issue_token(user_id), "user": get_user(user_id)}


# --------------------------------------------------------------------------- password reset by email
RESET_TTL_S = 30 * 60
MAX_RESETS_PER_EMAIL, MAX_RESETS_PER_IP, RESET_WINDOW_S = 3, 10, 3600
_reset_requests: dict[str, list[float]] = {}


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _mask(email: str) -> str:
    local, _, domain = email.partition("@")
    return (local[:2] + "•" * max(1, len(local) - 2)) + "@" + domain


def request_password_reset(email: str, ip: str = "?") -> None:
    """Email a one-time reset link. Always behaves the same, so it can't be used to find out who has an account.

    Only a hash of the link's token is stored; the link works once, for 30 minutes, only while it is the newest
    link for that account, and only until the password changes.
    """
    from . import mailer
    email = (email or "").strip().lower()
    now = time.time()
    with _fails_lock:
        by_email = [t for t in _reset_requests.get("e:" + email, []) if now - t < RESET_WINDOW_S]
        by_ip = [t for t in _reset_requests.get("i:" + ip, []) if now - t < RESET_WINDOW_S]
        if len(by_email) >= MAX_RESETS_PER_EMAIL or len(by_ip) >= MAX_RESETS_PER_IP:
            return                                   # silently ignored: same answer as a normal request
        _reset_requests["e:" + email] = by_email + [now]
        _reset_requests["i:" + ip] = by_ip + [now]
    with db.connect() as conn:
        row = conn.execute(select(db.users).where(db.users.c.email == email)).first()
    if row is None or row.email in demo_emails():
        return
    token = secrets.token_urlsafe(32)
    digest = _sha(token)
    with db.connect() as conn:
        db.upsert(conn, db.kv, [{"key": f"pwreset:{digest}",
                                 "value": {"u": row.user_id, "exp": int(now) + RESET_TTL_S,
                                           "pw": _sha(row.password_hash)[:16]}},
                                {"key": f"pwreset-latest:{row.user_id}", "value": digest}], ["key"])
    link = f"{get_settings().public_url}/reset#t={token}"
    text = (f"Hi {row.name},\n\nSomeone (hopefully you) asked to reset the password for your Basis account "
            f"({row.email}).\n\nSet a new password here (the link works once, for 30 minutes):\n{link}\n\n"
            "If you didn't ask for this, ignore this email. Your password stays the same.\n")
    html = mailer.layout("Reset your password",
                         f"<p>Hi {_html(row.name)},</p><p>Someone (hopefully you) asked to reset the password for "
                         f"your Basis account <b>{_html(row.email)}</b>.</p>",
                         ("Set a new password", link),
                         "The link works once, for 30 minutes. If you didn't ask for this, ignore this email: "
                         "your password stays the same.")
    mailer.send(row.email, "Reset your Basis password", text, html)
    log_activity(row.user_id, None, "security", "Password reset link requested")


def _html(s: str) -> str:
    import html as _h
    return _h.escape(s or "")


def _reset_lookup(token: str) -> tuple[str, dict[str, Any], Any]:
    bad = AuthError("This reset link is invalid or has expired. Ask for a new one.")
    if not token or len(token) > 200:
        raise bad
    digest = _sha(token)
    with db.connect() as conn:
        data = conn.execute(select(db.kv.c.value).where(db.kv.c.key == f"pwreset:{digest}")).scalar()
        if not data:
            raise bad
        latest = conn.execute(select(db.kv.c.value).where(db.kv.c.key == f"pwreset-latest:{data['u']}")).scalar()
        row = conn.execute(select(db.users).where(db.users.c.user_id == data["u"])).first()
    if row is None or data["exp"] < time.time() or latest != digest or _sha(row.password_hash)[:16] != data["pw"]:
        raise bad
    return digest, data, row


def reset_info(token: str) -> dict[str, Any]:
    _, _, row = _reset_lookup(token)
    return {"email": _mask(row.email)}


def reset_password(token: str, new: str) -> dict[str, Any]:
    from . import mailer
    digest, data, row = _reset_lookup(token)
    check_password_strength(new, row.email, row.name)
    with db.connect() as conn:
        conn.execute(update(db.users).where(db.users.c.user_id == row.user_id).values(password_hash=hash_password(new)))
        conn.execute(db.kv.delete().where(db.kv.c.key.in_([f"pwreset:{digest}", f"pwreset-latest:{row.user_id}"])))
    revoke_sessions(row.user_id)                       # anyone signed in with the old password is signed out
    with _fails_lock:
        _fails.pop("e:" + row.email, None)             # a locked-out user can sign in straight away
    log_activity(row.user_id, None, "security", "Reset password by email; signed out other sessions")
    mailer.send(row.email, "Your Basis password was changed",
                f"Hi {row.name},\n\nThe password for your Basis account was just reset. If this wasn't you, "
                "reset it again right away and tell your workspace owner.\n",
                mailer.layout("Your password was changed",
                              f"<p>Hi {_html(row.name)},</p><p>The password for your Basis account was just reset "
                              "and every other device was signed out.</p>",
                              footer="If this wasn't you, reset it again right away and tell your workspace owner."))
    return {"token": issue_token(row.user_id), "user": get_user(row.user_id)}


def get_user(user_id: int) -> dict[str, Any]:
    with db.connect() as conn:
        row = conn.execute(select(db.users).where(db.users.c.user_id == user_id)).first()
        if row is None:
            raise AuthError("Account no longer exists.")
        conn.execute(update(db.users).where(db.users.c.user_id == user_id).values(last_seen_at=db.utcnow()))
    return _public(row)


def require_role(user: dict[str, Any], role: str) -> None:
    if ROLES.index(user["role"]) < ROLES.index(role):
        raise AuthError(f"This needs the {role} role; you are {user['role']}.")


def members() -> list[dict[str, Any]]:
    with db.connect() as conn:
        rows = conn.execute(select(db.users).order_by(db.users.c.created_at)).all()
    return [_public(r) for r in rows]


def set_role(actor: dict[str, Any], user_id: int, role: str) -> dict[str, Any]:
    require_role(actor, "owner")
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    with db.connect() as conn:
        owners = conn.execute(select(func.count()).where(db.users.c.role == "owner")).scalar()
        target = conn.execute(select(db.users).where(db.users.c.user_id == user_id)).first()
        if target is None:
            raise ValueError("No such member.")
        if target.role == "owner" and role != "owner" and owners <= 1:
            raise ValueError("The workspace needs at least one owner.")
        conn.execute(update(db.users).where(db.users.c.user_id == user_id).values(role=role))
    revoke_sessions(user_id)                 # new role applies immediately, from a fresh sign-in
    return get_user(user_id)


def remove_member(actor: dict[str, Any], user_id: int) -> None:
    require_role(actor, "owner")
    if user_id == actor["user_id"]:
        raise ValueError("You can't remove yourself.")
    with db.connect() as conn:
        conn.execute(db.users.delete().where(db.users.c.user_id == user_id))
    revoke_sessions(user_id)


def create_invite(actor: dict[str, Any], role: str = "editor") -> dict[str, Any]:
    require_role(actor, "owner")
    if role not in ("viewer", "editor"):
        raise ValueError("Invites can be for viewer or editor.")
    code = secrets.token_urlsafe(12)
    now = db.utcnow()
    with db.connect() as conn:
        conn.execute(db.invites.insert().values(code=code, role=role, created_by=actor["user_id"], created_at=now,
                                                expires_at=now + INVITE_TTL))
    return {"code": code, "role": role, "expires_at": (now + INVITE_TTL).isoformat()}


def list_invites() -> list[dict[str, Any]]:
    with db.connect() as conn:
        rows = conn.execute(select(db.invites).where(db.invites.c.used_by.is_(None))
                            .where(db.invites.c.expires_at > db.utcnow()).order_by(db.invites.c.created_at.desc())).all()
    return [dict(r._mapping) for r in rows]


def invite_info(code: str) -> dict[str, Any]:
    with db.connect() as conn:
        inv = conn.execute(select(db.invites).where(db.invites.c.code == code)).first()
    if inv is None or inv.used_by is not None or db.as_utc(inv.expires_at) < db.utcnow():
        raise AuthError("This invite link is invalid, used or expired.")
    return {"role": inv.role, "workspace": workspace_name(), "expires_at": inv.expires_at}


def revoke_invite(actor: dict[str, Any], code: str) -> None:
    require_role(actor, "owner")
    with db.connect() as conn:
        conn.execute(db.invites.delete().where(db.invites.c.code == code))


# --------------------------------------------------------------------------- workspace settings + activity
def workspace_name() -> str:
    with db.connect() as conn:
        row = conn.execute(select(db.kv.c.value).where(db.kv.c.key == "workspace_name")).first()
        if row:
            return row.value
        owner = conn.execute(select(db.users.c.name).where(db.users.c.role == "owner")
                             .order_by(db.users.c.created_at)).first()
    return f"{owner.name.split()[0]}'s workspace" if owner else "Workspace"


def set_workspace_name(actor: dict[str, Any], name: str) -> str:
    require_role(actor, "owner")
    name = name.strip()[:80]
    if not name:
        raise ValueError("Workspace name can't be empty.")
    with db.connect() as conn:
        db.upsert(conn, db.kv, [{"key": "workspace_name", "value": name}], ["key"])
    return name


def log_activity(user_id: int | None, app_key: str | None, kind: str, message: str, ref: dict | None = None) -> None:
    with db.connect() as conn:
        conn.execute(db.activity.insert().values(created_at=db.utcnow(), user_id=user_id, app_key=app_key, kind=kind,
                                                 message=message[:500], ref=ref))


def recent_activity(limit: int = 40, app_key: str | None = None) -> list[dict[str, Any]]:
    a, u = db.activity.c, db.users.c
    q = (select(a.id, a.created_at, a.user_id, a.app_key, a.kind, a.message, a.ref, u.name.label("user_name"))
         .select_from(db.activity.outerjoin(db.users, u.user_id == a.user_id)).order_by(a.id.desc()).limit(limit))
    if app_key:
        q = q.where(a.app_key == app_key)
    with db.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(q)]
