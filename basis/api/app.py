"""Basis API (FastAPI).

    python -m basis serve        → http://127.0.0.1:8000/docs

Every endpoint needs a signed-in user (Bearer token). Viewers read; editors run analyses, label reviews,
test hypotheses and record decisions; owners also manage people. Numbers are always computed here — the
frontend only displays them.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from .. import __version__, auth
from ..config import get_settings
from ..workbench import challenge as chal
from ..workbench import compare as cmp
from ..workbench import context, decisions, hypotheses, inspect, projects
from ..workbench import forecast as fc
from ..workbench import reports as rep
from ..workbench import reviews as rv
from . import services
from .deps import current_user, editor, owner, project, rate_limit
from .jobs import JobManager, backtest_job, pipeline_job, project_backtest_job, research_job

log = logging.getLogger(__name__)


# --------------------------------------------------------------------------- request bodies
class SignupBody(BaseModel):
    email: str = Field(..., max_length=200)
    name: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=10, max_length=200)
    invite: str | None = Field(None, max_length=100)


class LoginBody(BaseModel):
    email: str = Field(..., max_length=200)
    password: str = Field(..., max_length=200)


class ForgotBody(BaseModel):
    email: str = Field(..., max_length=200)


class ResetCheckBody(BaseModel):
    token: str = Field(..., max_length=200)


class ResetBody(BaseModel):
    token: str = Field(..., max_length=200)
    password: str = Field(..., min_length=10, max_length=200)


class PasswordBody(BaseModel):
    current: str = Field(..., max_length=200)
    new: str = Field(..., min_length=10, max_length=200)


class PreviewBody(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    country: str = Field("in", min_length=2, max_length=2)
    lang: str = Field("en", min_length=2, max_length=5)


class CollectOptions(BaseModel):
    max_reviews: int = Field(20000, ge=500, le=150000)
    min_history_days: int = Field(120, ge=0, le=730)


class GitHubRepo(BaseModel):
    owner: str = Field(..., min_length=1, max_length=100)
    repo: str = Field(..., min_length=1, max_length=100)


class WebLink(BaseModel):
    url: str = Field(..., min_length=4, max_length=500)


class UploadBody(BaseModel):
    filename: str = Field("feedback.csv", max_length=200)
    content: str = Field(..., min_length=1, max_length=60_000_000)
    mapping: dict[str, str | None] | None = None


class ProjectBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    source: Literal["store", "github", "csv", "web"] = "store"
    github: GitHubRepo | None = None
    web: list[WebLink] | None = Field(None, max_length=10)
    upload: UploadBody | None = None
    key: str | None = Field(None, max_length=40)
    play_id: str | None = None
    apple_id: str | None = None
    country: str = "in"
    lang: str = "en"
    website: str | None = None
    icon: str | None = None
    category: str | None = None
    start: CollectOptions | None = None


class AskBody(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)


class AnalyzeBody(BaseModel):
    steps: list[Literal["collect", "clean", "understand", "evidence"]] | None = None
    max_reviews: int = Field(20000, ge=500, le=150000)
    min_history_days: int = Field(120, ge=0, le=730)
    llm: Literal["auto", "none"] = "auto"


class LabelBody(BaseModel):
    review_ids: list[str] = Field(..., min_length=1, max_length=500)
    action: Literal["confirm", "move", "reject"]
    target_issue_id: int | None = None
    target_custom_id: int | None = None
    note: str | None = Field(None, max_length=1000)


class NameBody(BaseModel):
    name: str = Field("", max_length=200)


class CustomIssueBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)


class HypothesisText(BaseModel):
    text: str = Field(..., min_length=8, max_length=600)


class HypothesisRun(BaseModel):
    text: str = Field(..., min_length=1, max_length=600)
    spec: dict[str, Any]
    parser: str = "rules"
    save: bool = True


class ChallengeBody(BaseModel):
    issue_id: int
    alternative: str = Field(..., min_length=3, max_length=300)
    alt_issue_id: int | None = None
    save: bool = True


class CompareBody(BaseModel):
    mode: Literal["versions", "periods", "languages", "apps"]
    a: Any
    b: Any
    scope: Literal["complaints", "all"] = "complaints"
    weeks: int = Field(12, ge=2, le=104)


class DecisionBody(BaseModel):
    issue_id: int | None = None
    issue_title: str | None = None
    decision: str = Field(..., min_length=3, max_length=4000)
    rationale: str | None = Field(None, max_length=4000)
    intervention: str | None = Field(None, max_length=4000)
    expected_outcome: str | None = Field(None, max_length=2000)
    expected_direction: Literal["down", "up", "none"] = "down"
    status: Literal["proposed", "in_progress", "shipped", "abandoned"] = "proposed"
    owner: str | None = Field(None, max_length=120)
    decided_at: str | None = None
    review_after: str | None = None


class DecisionPatch(BaseModel):
    decision: str | None = None
    rationale: str | None = None
    intervention: str | None = None
    expected_outcome: str | None = None
    expected_direction: Literal["down", "up", "none"] | None = None
    status: Literal["proposed", "in_progress", "shipped", "abandoned"] | None = None
    owner: str | None = None
    review_after: str | None = None


class NoteBody(BaseModel):
    kind: Literal["follow_up", "outcome"] = "follow_up"
    text: str = Field(..., min_length=1, max_length=4000)


class ReportSection(BaseModel):
    key: str
    title: str | None = None
    note: str | None = Field(None, max_length=4000)


class ReportBody(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    sections: list[ReportSection] = Field(..., min_length=1, max_length=20)


class ResearchBody(BaseModel):
    experiments: int = Field(10, ge=1, le=200)
    minutes: float | None = Field(None, gt=0, le=24 * 60)
    proposer: Literal["auto", "llm", "mutate", "optuna"] = "auto"
    fast_only: bool = True


class BacktestBody(BaseModel):
    split: Literal["dev", "holdout"] = "dev"
    apps: list[str] | None = None


# --------------------------------------------------------------------------- latency tracking
class Latency:
    """Rolling per-route latency (last 500 calls) → p50 / p95, exposed at /api/system/latency."""

    def __init__(self):
        self.data: dict[str, deque] = defaultdict(lambda: deque(maxlen=500))

    def add(self, route: str, ms: float) -> None:
        self.data[route].append(ms)

    def summary(self) -> list[dict[str, Any]]:
        import numpy as np
        out = []
        for r, d in self.data.items():
            a = np.array(d)
            out.append({"route": r, "calls": len(a), "p50_ms": round(float(np.percentile(a, 50)), 1),
                        "p95_ms": round(float(np.percentile(a, 95)), 1), "max_ms": round(float(a.max()), 1)})
        return sorted(out, key=lambda x: -x["p95_ms"])


def create_app(jobs: JobManager | None = None) -> FastAPI:
    manager = jobs or JobManager(workers=1)
    latency = Latency()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        n = manager.recover()
        if n:
            log.warning("marked %d interrupted job(s) as failed", n)
        yield
        manager.shutdown()

    import os
    docs = os.environ.get("BASIS_DOCS", "").lower() in ("1", "true", "yes")   # API docs are off unless asked for
    app = FastAPI(title="Basis API", version=__version__, lifespan=lifespan,
                  description="Evidence-backed product investigation from app-store reviews.",
                  docs_url="/docs" if docs else None, redoc_url=None, openapi_url="/openapi.json" if docs else None)
    origins = [o.strip() for o in get_settings().cors_origins.split(",") if o.strip()]
    public = get_settings().public_url
    if public and public not in origins:
        origins.append(public)                    # the address people open Basis at must be allowed to call it
    origin_regex = os.environ.get("BASIS_CORS_ORIGIN_REGEX") or None   # e.g. Vercel preview deployments

    class _CatchCrashes(BaseHTTPMiddleware):
        # Sits inside CORS, so a crash still reaches the browser as a readable 500 with CORS headers instead of
        # looking like "can't reach the API".
        async def dispatch(self, request: Request, call_next):
            try:
                return await call_next(request)
            except Exception:
                log.exception("unhandled error on %s %s", request.method, request.url.path)
                return JSONResponse(status_code=500, content={"detail": "Something went wrong on the server. "
                                                                        "Details are in the server log."})

    app.add_middleware(_CatchCrashes)
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_origin_regex=origin_regex, allow_credentials=False,
                       allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"], allow_headers=["*"],
                       expose_headers=["Server-Timing", "Content-Disposition"])
    app.add_middleware(GZipMiddleware, minimum_size=2048)
    app.state.jobs = manager

    upload_paths = ("/api/projects", "/api/projects/inspect-file")
    max_json, max_upload = 1_000_000, 64_000_000

    @app.middleware("http")
    async def security(request: Request, call_next):
        # 1) refuse oversized bodies before reading them (uploads get 64 MB, everything else 1 MB)
        cl = request.headers.get("content-length")
        if cl and cl.isdigit():
            path = request.url.path
            limit = max_upload if (path in upload_paths or path.endswith("/upload")) else max_json
            if int(cl) > limit:
                return JSONResponse(status_code=413, content={"detail": "Request too large."})
        response = await call_next(request)
        # 2) headers browsers use to block clickjacking, MIME sniffing and referrer leaks
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if request.url.path.startswith("/api"):
            h.setdefault("Cache-Control", "no-store")            # API responses hold private data
            h.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        return response

    @app.middleware("http")
    async def timing(request: Request, call_next):
        t0 = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - t0) * 1000
        route = request.scope.get("route")
        if route is not None and request.url.path.startswith("/api"):
            latency.add(f"{request.method} {route.path}", ms)
        response.headers["Server-Timing"] = f"app;dur={ms:.1f}"
        return response

    def _err(code: int):
        async def handler(_: Request, exc: Exception):
            return JSONResponse(status_code=code, content={"detail": str(exc).strip("'\"")})
        return handler

    async def _crash(request: Request, exc: Exception):
        # never send stack traces or internal messages to the browser; they go to the server log
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Something went wrong on the server. "
                                                                "Details are in the server log."})

    app.add_exception_handler(Exception, _crash)
    app.add_exception_handler(auth.LoginLocked, _err(429))

    app.add_exception_handler(context.NoAnalysis, _err(409))
    app.add_exception_handler(context.NotFound, _err(404))
    app.add_exception_handler(auth.AuthError, _err(403))
    app.add_exception_handler(ValueError, _err(400))

    api = APIRouter(prefix="/api")

    # ================================================================ system + auth
    @api.get("/health", tags=["system"])
    def health() -> dict[str, Any]:
        return services.health()

    @api.get("/system/latency", tags=["system"])
    def system_latency(user=Depends(current_user)) -> list[dict[str, Any]]:
        return latency.summary()

    def _client_ip(request: Request) -> str:
        # Through a Cloudflare Tunnel every request arrives from the local cloudflared process (127.0.0.1), so the
        # visitor's real address is in CF-Connecting-IP. Faking the header only makes a caller look *remote*
        # (never local), so trusting it can't grant anything.
        cf = request.headers.get("cf-connecting-ip")
        if cf:
            return cf.strip()[:64]
        return request.client.host if request.client else "?"

    def _is_local(ip: str) -> bool:
        return ip in ("127.0.0.1", "::1", "localhost", "testclient")

    @api.post("/auth/signup", tags=["auth"])
    def signup(body: SignupBody, request: Request) -> dict[str, Any]:
        # The first account becomes the owner. Creating it is only allowed from this computer, so a server that
        # was accidentally exposed on the network can't be claimed by someone else.
        if not auth.has_users() and not _is_local(_client_ip(request)) \
                and os.environ.get("BASIS_ALLOW_REMOTE_SETUP") != "1":
            raise HTTPException(status_code=403, detail="Create the owner account from the computer running Basis.")
        return auth.signup(body.email, body.name, body.password, body.invite)

    @api.post("/auth/login", tags=["auth"])
    def login(body: LoginBody, request: Request) -> dict[str, Any]:
        try:
            return auth.login(body.email, body.password, _client_ip(request))
        except auth.LoginLocked as exc:
            raise HTTPException(status_code=429, detail=str(exc), headers={"Retry-After": "900"}) from exc
        except auth.AuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @api.post("/auth/forgot", tags=["auth"])
    def forgot_password(body: ForgotBody, request: Request) -> dict[str, Any]:
        auth.request_password_reset(body.email, _client_ip(request))
        from .. import mailer
        # same answer whether or not the email has an account
        return {"ok": True, "email_configured": mailer.configured()}

    @api.post("/auth/reset/check", tags=["auth"])      # POST so the token never lands in access logs
    def reset_info(body: ResetCheckBody) -> dict[str, Any]:
        return auth.reset_info(body.token)

    @api.post("/auth/reset", tags=["auth"])
    def reset_password(body: ResetBody) -> dict[str, Any]:
        return auth.reset_password(body.token, body.password)

    @api.post("/auth/password", tags=["auth"])
    def change_password(body: PasswordBody, user=Depends(current_user)) -> dict[str, Any]:
        return auth.change_password(user["user_id"], body.current, body.new)

    @api.post("/auth/logout-all", tags=["auth"])
    def logout_all(user=Depends(current_user)) -> dict[str, bool]:
        if user["email"] in auth.demo_emails():
            raise HTTPException(status_code=403, detail="The shared demo account can't sign everyone out.")
        auth.revoke_sessions(user["user_id"])
        auth.log_activity(user["user_id"], None, "security", "Signed out of all devices")
        return {"ok": True}

    @api.get("/auth/me", tags=["auth"])
    def me(user=Depends(current_user)) -> dict[str, Any]:
        return {"user": user, "workspace": auth.workspace_name()}

    @api.get("/invites/{code}", tags=["auth"])
    def invite_info(code: str) -> dict[str, Any]:
        return auth.invite_info(code)

    # ================================================================ workspace
    @api.get("/workspace", tags=["workspace"])
    def workspace(user=Depends(current_user)) -> dict[str, Any]:
        return {"name": auth.workspace_name(), "members": auth.members(),
                "invites": auth.list_invites() if user["role"] == "owner" else []}

    @api.patch("/workspace", tags=["workspace"])
    def rename_workspace(name: str = Body(..., embed=True), user=Depends(owner)) -> dict[str, str]:
        return {"name": auth.set_workspace_name(user, name)}

    @api.post("/workspace/invites", tags=["workspace"])
    def create_invite(role: Literal["viewer", "editor"] = Body("editor", embed=True), user=Depends(owner)):
        return auth.create_invite(user, role)

    @api.delete("/workspace/invites/{code}", tags=["workspace"], status_code=204)
    def revoke_invite(code: str, user=Depends(owner)):
        auth.revoke_invite(user, code)
        return Response(status_code=204)

    @api.patch("/workspace/members/{user_id}", tags=["workspace"])
    def set_role(user_id: int, role: Literal["viewer", "editor", "owner"] = Body(..., embed=True), user=Depends(owner)):
        return auth.set_role(user, user_id, role)

    @api.delete("/workspace/members/{user_id}", tags=["workspace"], status_code=204)
    def remove_member(user_id: int, user=Depends(owner)):
        auth.remove_member(user, user_id)
        return Response(status_code=204)

    @api.get("/activity", tags=["workspace"])
    def activity(app_key: str | None = None, limit: int = Query(40, ge=1, le=200), user=Depends(current_user)):
        return auth.recent_activity(limit, app_key)

    @api.get("/search", tags=["workspace"])
    def global_search(q: str = Query(..., min_length=1, max_length=100), user=Depends(current_user)):
        return projects.search(q)

    # ================================================================ projects
    @api.get("/projects", tags=["projects"])
    def list_projects(user=Depends(current_user)) -> list[dict[str, Any]]:
        return projects.list_projects()

    @api.post("/projects/web-preview", tags=["projects"])
    def web_preview(body: WebLink, user=Depends(editor), _rl=Depends(rate_limit(20))) -> dict[str, Any]:
        from ..collect import web
        from ..jsonutil import jsonable
        try:
            return jsonable(web.preview(body.url))
        except web.WebError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.post("/projects/{app_key}/sources", tags=["projects"])
    def add_source(body: WebLink, app_key: str = Depends(project), user=Depends(editor),
                   _rl=Depends(rate_limit(20))) -> dict[str, Any]:
        return projects.add_web_source(app_key, body.url, user["user_id"])

    @api.delete("/projects/{app_key}/sources", tags=["projects"])
    def remove_source(url: str, app_key: str = Depends(project), user=Depends(editor)) -> dict[str, Any]:
        return projects.remove_web_source(app_key, url, user["user_id"])

    @api.post("/projects/preview", tags=["projects"])
    def preview(body: PreviewBody, user=Depends(editor), _rl=Depends(rate_limit(30))) -> dict[str, Any]:
        return projects.preview(body.query, body.country, body.lang)

    @api.post("/projects", tags=["projects"], status_code=201)
    def create_project(body: ProjectBody, user=Depends(editor)) -> dict[str, Any]:
        out = projects.create(body.model_dump(exclude={"start"}), user["user_id"])
        if body.start:
            params = {"app_key": out["app_key"], **body.start.model_dump()}
            out["job_id"] = manager.submit("analyze", params, pipeline_job(params), user["user_id"],
                                           f"Analysis of {body.name}")
        return out

    @api.post("/projects/inspect-file", tags=["projects"])
    def inspect_file(body: UploadBody, user=Depends(editor)) -> dict[str, Any]:
        from ..collect.sources import inspect_table
        return inspect_table(body.content, body.filename)

    @api.post("/projects/{app_key}/upload", tags=["projects"], status_code=201)
    def upload_more(body: UploadBody, app_key: str = Depends(project), user=Depends(editor)) -> dict[str, Any]:
        return projects.add_upload(app_key, body.model_dump(), user["user_id"])

    @api.get("/projects/{app_key}", tags=["projects"])
    def get_project(app_key: str = Depends(project), user=Depends(current_user)):
        return {**projects.project(app_key), "detail": services.app_detail(app_key)}

    @api.post("/projects/{app_key}/analyze", tags=["projects"], status_code=202)
    def analyze(body: AnalyzeBody, app_key: str = Depends(project), user=Depends(editor)) -> dict[str, str]:
        params = {"app_key": app_key, **body.model_dump()}
        return {"job_id": manager.submit("analyze", params, pipeline_job(params), user["user_id"],
                                         f"Analysis of {app_key}")}

    @api.post("/projects/{app_key}/ask", tags=["investigate"])
    def ask(body: AskBody, app_key: str = Depends(project), user=Depends(rate_limit(20))) -> dict[str, Any]:
        """A plain-language question answered from this project's evidence. The model may only use numbers
        that appear in the evidence; if it uses any other number the answer is replaced by the evidence itself."""
        return services.ask(app_key, body.question)

    @api.get("/projects/{app_key}/overview", tags=["projects"])
    def overview(app_key: str = Depends(project), user=Depends(current_user)):
        return services.overview(app_key)

    # ---------------------------------------------------------------- reviews
    @api.get("/projects/{app_key}/reviews", tags=["reviews"])
    def reviews(app_key: str = Depends(project), q: str | None = Query(None, max_length=200),
                rating: list[int] | None = Query(None), lang: list[str] | None = Query(None),
                store: Literal["play", "apple"] | None = None, version: str | None = None, issue_id: int | None = None,
                quality: Literal["all", "kept", "low_info", "spam", "duplicate"] = "all", since: str | None = None,
                until: str | None = None, missing: Literal["version"] | None = None,
                sort: Literal["recent", "oldest", "helpful", "rating_low", "rating_high"] = "recent",
                limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), user=Depends(current_user)):
        return rv.explore(app_key, q=q, rating=rating, lang=lang, store=store, version=version, issue_id=issue_id,
                          quality=quality, since=since, until=until, missing=missing, sort=sort, limit=limit,
                          offset=offset)

    @api.get("/projects/{app_key}/reviews/facets", tags=["reviews"])
    def review_facets(app_key: str = Depends(project), user=Depends(current_user)):
        return rv.facets(app_key)

    @api.get("/projects/{app_key}/search", tags=["reviews"])
    def semantic_search(_rl=Depends(rate_limit(60)), app_key: str = Depends(project),
                        q: str = Query(..., min_length=2, max_length=200),
                        k: int = Query(25, ge=1, le=100), user=Depends(current_user)):
        return services.search(app_key, q, k)

    # ---------------------------------------------------------------- issues + inspector
    @api.get("/projects/{app_key}/issues", tags=["issues"])
    def issues(app_key: str = Depends(project), sort: Literal["priority", "share", "growth", "drag", "severity"] = "priority",
               tier: Literal["P0", "P1", "P2", "P3"] | None = None, q: str | None = Query(None, max_length=100),
               user=Depends(current_user)):
        return services.list_issues(app_key, sort, tier, q)

    @api.get("/projects/{app_key}/issues/{issue_id}", tags=["issues"])
    def inspect_issue(issue_id: int, app_key: str = Depends(project), user=Depends(current_user)):
        return inspect.inspect(app_key, issue_id)

    @api.get("/projects/{app_key}/issues/{issue_id}/reviews", tags=["issues"])
    def inspect_reviews(issue_id: int, app_key: str = Depends(project), limit: int = Query(30, ge=1, le=200),
                        offset: int = Query(0, ge=0), sort: Literal["typical", "atypical", "recent", "helpful"] = "typical",
                        rating: int | None = Query(None, ge=1, le=5), lang: str | None = None,
                        version: str | None = None, q: str | None = Query(None, max_length=100),
                        user=Depends(current_user)):
        return inspect.issue_reviews(app_key, issue_id, limit=limit, offset=offset, sort=sort, rating=rating,
                                     lang=lang, version=version, q=q)

    @api.post("/projects/{app_key}/issues/{issue_id}/labels", tags=["issues"])
    def label(issue_id: int, body: LabelBody, app_key: str = Depends(project), user=Depends(editor)):
        out = inspect.add_labels(app_key, issue_id, body.review_ids, body.action, user["user_id"],
                                 body.target_issue_id, body.target_custom_id, body.note)
        auth.log_activity(user["user_id"], app_key, "label",
                          f"{body.action.capitalize()}ed {out['saved']} review(s) in issue #{issue_id}")
        return out

    @api.delete("/projects/{app_key}/labels/{review_id}", tags=["issues"])
    def undo_label(review_id: str, app_key: str = Depends(project), user=Depends(editor)):
        return {"removed": inspect.undo_label(app_key, review_id)}

    @api.put("/projects/{app_key}/issues/{issue_id}/name", tags=["issues"])
    def rename_issue(issue_id: int, body: NameBody, app_key: str = Depends(project), user=Depends(editor)):
        return inspect.rename(app_key, issue_id, body.name, user["user_id"])

    @api.get("/projects/{app_key}/quality", tags=["issues"])
    def quality(app_key: str = Depends(project), user=Depends(current_user)):
        return inspect.label_quality(app_key)

    @api.get("/projects/{app_key}/custom-issues", tags=["issues"])
    def custom_issues(app_key: str = Depends(project), user=Depends(current_user)):
        return inspect.custom_issues(app_key)

    @api.post("/projects/{app_key}/custom-issues", tags=["issues"], status_code=201)
    def create_custom(body: CustomIssueBody, app_key: str = Depends(project), user=Depends(editor)):
        return inspect.create_custom_issue(app_key, body.name, body.description, user["user_id"])

    @api.get("/projects/{app_key}/custom-issues/{cid}/reviews", tags=["issues"])
    def custom_reviews(cid: int, app_key: str = Depends(project), user=Depends(current_user)):
        return inspect.custom_issue_reviews(app_key, cid)

    @api.get("/projects/{app_key}/versions", tags=["issues"])
    def versions(app_key: str = Depends(project), user=Depends(current_user)):
        return services.versions(app_key)

    # ---------------------------------------------------------------- hypotheses + challenges
    @api.post("/projects/{app_key}/hypotheses/parse", tags=["investigate"])
    def parse_hypothesis(body: HypothesisText, app_key: str = Depends(project), user=Depends(rate_limit(30))):
        return hypotheses.parse(app_key, body.text)

    @api.post("/projects/{app_key}/hypotheses/describe", tags=["investigate"])
    def describe_hypothesis(spec: dict[str, Any] = Body(...), app_key: str = Depends(project), user=Depends(current_user)):
        return {"question": hypotheses.describe(app_key, hypotheses.validate_spec(spec))}

    @api.post("/projects/{app_key}/hypotheses/run", tags=["investigate"])
    def run_hypothesis(body: HypothesisRun, app_key: str = Depends(project), user=Depends(rate_limit(30))):
        res = hypotheses.run(app_key, body.spec)
        if body.save and user["role"] != "viewer":
            res["id"] = hypotheses.save(app_key, body.text, res["spec"], res, body.parser, user["user_id"])
            auth.log_activity(user["user_id"], app_key, "hypothesis",
                              f"Tested “{body.text[:120]}” → {res['verdict'].replace('_', ' ')}", {"id": res["id"]})
        return res

    @api.get("/projects/{app_key}/hypotheses", tags=["investigate"])
    def list_hypotheses(app_key: str = Depends(project), user=Depends(current_user)):
        return hypotheses.history(app_key)

    @api.get("/projects/{app_key}/hypotheses/{hid}", tags=["investigate"])
    def get_hypothesis(hid: int, app_key: str = Depends(project), user=Depends(current_user)):
        return hypotheses.get(app_key, hid)

    @api.post("/projects/{app_key}/challenges", tags=["investigate"])
    def run_challenge(body: ChallengeBody, app_key: str = Depends(project), user=Depends(rate_limit(30))):
        res = chal.challenge(app_key, body.issue_id, body.alternative, body.alt_issue_id)
        if body.save and user["role"] != "viewer":
            res["id"] = chal.save(app_key, body.issue_id, body.alternative, res, user["user_id"])
            auth.log_activity(user["user_id"], app_key, "challenge",
                              f"Challenged #{body.issue_id} with “{body.alternative[:80]}” → {res['verdict'].replace('_', ' ')}")
        return res

    @api.get("/projects/{app_key}/challenges", tags=["investigate"])
    def list_challenges(app_key: str = Depends(project), issue_id: int | None = None, user=Depends(current_user)):
        return chal.history(app_key, issue_id)

    # ---------------------------------------------------------------- compare + forecast
    @api.get("/projects/{app_key}/compare/options", tags=["investigate"])
    def compare_options(app_key: str = Depends(project), user=Depends(current_user)):
        return cmp.options(app_key)

    @api.post("/projects/{app_key}/compare", tags=["investigate"])
    def compare(body: CompareBody, app_key: str = Depends(project), user=Depends(current_user)):
        if body.mode == "apps":
            return cmp.compare_apps(app_key, str(body.b), body.weeks, body.scope)
        return cmp.compare_within(app_key, body.mode, body.a, body.b, body.scope)

    @api.get("/projects/{app_key}/forecast", tags=["investigate"])
    def forecast(app_key: str = Depends(project), user=Depends(current_user)):
        return fc.forecast(app_key)

    # ---------------------------------------------------------------- root cause, releases, priorities, strategy
    @api.get("/projects/{app_key}/issues/{issue_id}/root-cause", tags=["investigate"])
    def root_cause(issue_id: int, app_key: str = Depends(project), user=Depends(rate_limit(30))):
        from ..workbench import rootcause
        return rootcause.analyse(app_key, issue_id)

    @api.get("/projects/{app_key}/issues/{issue_id}/fix-plan", tags=["decisions"])
    def fix_plan(issue_id: int, app_key: str = Depends(project), drop: float = Query(0.2, ge=0.02, le=0.95),
                 power: float = Query(0.8, ge=0.5, le=0.99), user=Depends(current_user)):
        from ..workbench import prioritize
        return prioritize.fix_plan(app_key, issue_id, drop=drop, power=power)

    @api.get("/projects/{app_key}/churn", tags=["strategy"])
    def churn_radar(app_key: str = Depends(project), weeks: int = Query(12, ge=4, le=52),
                    arpu: float | None = Query(None, ge=0, le=1_000_000), user=Depends(rate_limit(30))):
        from ..workbench import churn
        return churn.radar(app_key, weeks=weeks, arpu=arpu)

    @api.get("/projects/{app_key}/release-watch", tags=["investigate"])
    def release_watch(app_key: str = Depends(project), user=Depends(current_user)):
        from ..workbench import release_watch as rw
        return rw.watch(app_key)

    @api.get("/projects/{app_key}/prioritise", tags=["decisions"])
    def prioritise(app_key: str = Depends(project), rate_low: float | None = Query(None, gt=0, lt=1),
                   rate_high: float | None = Query(None, gt=0, lt=1), weeks: int | None = Query(None, ge=1, le=26),
                   user=Depends(current_user)):
        from ..workbench import prioritize
        return prioritize.prioritise(app_key, rate_low, rate_high, weeks)

    @api.put("/projects/{app_key}/prioritise/effort", tags=["decisions"])
    def set_effort(body: dict[str, float | None], app_key: str = Depends(project), user=Depends(editor)):
        from ..workbench import prioritize
        if len(body) > 500:
            raise HTTPException(status_code=400, detail="Too many problems in one request.")
        return prioritize.set_efforts(app_key, body)

    @api.get("/projects/{app_key}/prioritise.csv", tags=["decisions"])
    def prioritise_csv(app_key: str = Depends(project), rate_low: float | None = Query(None, gt=0, lt=1),
                       rate_high: float | None = Query(None, gt=0, lt=1), weeks: int | None = Query(None, ge=1, le=26),
                       user=Depends(current_user)):
        from fastapi.responses import Response as _R
        from ..workbench import prioritize
        text = prioritize.to_csv(app_key, rate_low=rate_low, rate_high=rate_high, weeks=weeks)
        return _R(content=text, media_type="text/csv",
                  headers={"Content-Disposition": f'attachment; filename="{app_key}-priorities.csv"'})

    @api.get("/projects/{app_key}/strategy/gap", tags=["investigate"])
    def strategy_gap(app_key: str = Depends(project), other: str = Query(..., min_length=1, max_length=80),
                     user=Depends(rate_limit(30))):
        from ..workbench import strategy
        project(other)
        return strategy.gap(app_key, other)

    @api.get("/projects/{app_key}/strategy/competitors", tags=["investigate"])
    def strategy_competitors(app_key: str = Depends(project), user=Depends(current_user)):
        from ..workbench import strategy
        return strategy.competitors(app_key)

    @api.get("/projects/{app_key}/strategy/requests", tags=["investigate"])
    def strategy_requests(app_key: str = Depends(project), user=Depends(current_user)):
        from ..workbench import strategy
        return strategy.feature_requests(app_key)

    # ---------------------------------------------------------------- decisions
    @api.get("/projects/{app_key}/decisions", tags=["decisions"])
    def ledger(app_key: str = Depends(project), user=Depends(current_user)):
        return decisions.ledger(app_key)

    @api.post("/projects/{app_key}/decisions", tags=["decisions"], status_code=201)
    def create_decision(body: DecisionBody, app_key: str = Depends(project), user=Depends(editor)):
        d = decisions.create(app_key, body.model_dump(), user["user_id"])
        auth.log_activity(user["user_id"], app_key, "decision", f"Recorded decision: {body.decision[:120]}", {"id": d["id"]})
        return d

    @api.get("/projects/{app_key}/decisions/{did}", tags=["decisions"])
    def get_decision(did: int, app_key: str = Depends(project), user=Depends(current_user)):
        return decisions.get(app_key, did)

    @api.patch("/projects/{app_key}/decisions/{did}", tags=["decisions"])
    def patch_decision(did: int, body: DecisionPatch, app_key: str = Depends(project), user=Depends(editor)):
        return decisions.update_decision(app_key, did, body.model_dump(exclude_none=True), user["user_id"])

    @api.post("/projects/{app_key}/decisions/{did}/notes", tags=["decisions"])
    def add_note(did: int, body: NoteBody, app_key: str = Depends(project), user=Depends(editor)):
        return decisions.add_note(app_key, did, body.kind, body.text, user["user_id"])

    @api.post("/projects/{app_key}/decisions/{did}/check", tags=["decisions"])
    def check_decision(did: int, weeks: int = Query(8, ge=2, le=26), app_key: str = Depends(project),
                       user=Depends(editor)):
        return decisions.check_outcome(app_key, did, weeks, user["user_id"])

    # ---------------------------------------------------------------- reports
    @api.get("/projects/{app_key}/reports/sections", tags=["reports"])
    def report_sections(app_key: str = Depends(project), user=Depends(current_user)):
        return {"sections": [{"key": k, "title": t} for k, (t, _) in rep.SECTIONS.items()],
                "default": rep.DEFAULT_SECTIONS}

    @api.get("/projects/{app_key}/reports", tags=["reports"])
    def saved_reports(app_key: str = Depends(project), user=Depends(current_user)):
        return rep.saved(app_key)

    @api.post("/projects/{app_key}/reports", tags=["reports"], status_code=201)
    def save_report(body: ReportBody, rid: int | None = Query(None), app_key: str = Depends(project),
                    user=Depends(editor)):
        return rep.save(app_key, body.title, [s.model_dump() for s in body.sections], user["user_id"], rid)

    @api.delete("/projects/{app_key}/reports/{rid}", tags=["reports"], status_code=204)
    def delete_report(rid: int, app_key: str = Depends(project), user=Depends(editor)):
        rep.delete(app_key, rid)
        return Response(status_code=204)

    @api.post("/projects/{app_key}/reports/preview", tags=["reports"])
    def preview_report(body: ReportBody, app_key: str = Depends(project), user=Depends(current_user)):
        return rep.build(app_key, [s.model_dump() for s in body.sections], body.title)

    @api.post("/projects/{app_key}/reports/pdf", tags=["reports"])
    def report_pdf(body: ReportBody, app_key: str = Depends(project), user=Depends(current_user)):
        built = rep.build(app_key, [s.model_dump() for s in body.sections], body.title)
        name = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in body.title)[:60] or "report"
        return Response(rep.pdf(built), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})

    # ================================================================ lab
    @api.get("/lab/backtest/{split}", tags=["lab"])
    def backtest(split: Literal["dev", "holdout"], user=Depends(current_user)) -> dict[str, Any]:
        from ..backtest.runner import load_latest
        from ..backtest.score import classic_metrics
        res = load_latest(split)
        if not res:
            raise services.NotFound(f"No {split} backtest yet.")
        return {**{k: v for k, v in res.items() if k != "folds"},
                "metrics": classic_metrics(res["folds"]),
                "folds": [{k: v for k, v in f.items() if k != "rows"} for f in res["folds"]]}

    @api.get("/projects/{app_key}/backtest", tags=["lab"])
    def project_backtest(app_key: str = Depends(project), user=Depends(current_user)) -> dict[str, Any]:
        from ..backtest.runner import load_for_project
        from ..backtest.score import classic_metrics
        res = load_for_project(app_key)
        if not res:
            raise services.NotFound("No backtest covers this project yet.")
        folds = [f for f in res.get("folds", []) if f.get("app") == app_key]
        return {**{k: v for k, v in res.items() if k != "folds"},
                "metrics": classic_metrics(folds) if folds else None,
                "folds": [{k: v for k, v in f.items() if k != "rows"} for f in folds]}

    @api.post("/projects/{app_key}/backtest", tags=["lab"], status_code=202)
    def start_project_backtest(app_key: str = Depends(project), user=Depends(editor)) -> dict[str, str]:
        params = {"app_key": app_key}
        return {"job_id": manager.submit("project_backtest", params, project_backtest_job(params),
                                         user["user_id"], f"Backtest of {app_key}")}

    @api.get("/lab/research", tags=["lab"])
    def research(user=Depends(current_user)) -> dict[str, Any]:
        return services.research_state()

    @api.get("/lab/recipe", tags=["lab"])
    def recipe(user=Depends(current_user)) -> dict[str, Any]:
        return services.recipe_space()

    @api.post("/lab/backtest", tags=["lab"], status_code=202)
    def start_backtest(body: BacktestBody, user=Depends(editor)) -> dict[str, str]:
        return {"job_id": manager.submit("backtest", body.model_dump(), backtest_job(body.model_dump()),
                                         user["user_id"], f"Backtest ({body.split})")}

    @api.post("/lab/research", tags=["lab"], status_code=202)
    def start_research(body: ResearchBody, user=Depends(editor)) -> dict[str, str]:
        return {"job_id": manager.submit("research", body.model_dump(), research_job(body.model_dump()),
                                         user["user_id"], f"Research loop ({body.experiments} experiments)")}

    # ================================================================ jobs
    @api.get("/jobs", tags=["jobs"])
    def list_jobs(limit: int = Query(30, ge=1, le=200), user=Depends(current_user)) -> list[dict[str, Any]]:
        return manager.list(limit)

    @api.get("/jobs/{job_id}", tags=["jobs"])
    def get_job(job_id: str, user=Depends(current_user)) -> dict[str, Any]:
        job = manager.get(job_id)
        if not job:
            raise services.NotFound(f"Unknown job {job_id}")
        return job

    @api.get("/jobs/{job_id}/events", tags=["jobs"])
    async def job_events(job_id: str, user=Depends(current_user)):
        """Server-Sent Events: `progress` events with new log lines, then one `end` event."""
        if not manager.get(job_id):
            raise services.NotFound(f"Unknown job {job_id}")

        async def stream():
            seen = 0.0
            while True:
                job = await asyncio.to_thread(manager.get, job_id)
                lines, seen = manager.live_log(job_id, seen, job)
                payload = {"status": job["status"], "progress": job["progress"], "message": job["message"], "lines": lines}
                yield f"event: progress\ndata: {json.dumps(payload, default=str)}\n\n"
                if job["status"] in ("done", "failed"):
                    end = {"status": job["status"], "result": job.get("result"), "error": job.get("error")}
                    yield f"event: end\ndata: {json.dumps(end, default=str)}\n\n"
                    return
                await asyncio.sleep(1.0)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    app.include_router(api)

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, Any]:
        return {"name": "Basis API", "version": __version__, "docs": "/docs", "health": "/api/health"}

    return app


app = create_app()
