"""Background jobs for the API: long pipelines (collect → clean → understand → evidence, backtests, the
research loop). The client polls GET /api/jobs/{id} or streams /events (SSE).

By default every job runs in its own Python process (`python -m basis run-job <id>`, at lower OS
priority), so embedding 100k reviews never blocks the API: pages stay fast while an analysis runs.
BASIS_JOB_MODE=thread keeps the old in-process worker (used by tests).

State lives in the `jobs` table (survives restarts, visible to every API worker and to the job process).
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import threading
import time
import traceback
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from sqlalchemy import select, update

from .. import db
from ..jsonutil import jsonable

log = logging.getLogger(__name__)

MAX_LOG = 400


class JobContext:
    """Handed to every job function: report progress and log lines."""

    def __init__(self, manager: "JobManager", job_id: str):
        self.manager, self.job_id = manager, job_id
        self._last_flush = 0.0

    def log(self, message: str) -> None:
        message = str(message).rstrip()
        if not message:
            return
        st = self.manager._live[self.job_id]
        st["n"] = st.get("n", 0) + 1
        st["log"].append({"i": st["n"], "t": round(time.time(), 2), "msg": message[:500]})
        st["message"] = message[:300]
        self._flush()

    def progress(self, fraction: float, message: str | None = None) -> None:
        st = self.manager._live[self.job_id]
        st["progress"] = max(st["progress"], min(1.0, float(fraction)))
        if message:
            self.log(message)
        else:
            self._flush()

    def _flush(self, force: bool = False) -> None:
        now = time.time()
        if not force and now - self._last_flush < 1.0:
            return
        self._last_flush = now
        st = self.manager._live[self.job_id]
        with db.connect() as conn:
            conn.execute(update(db.jobs).where(db.jobs.c.job_id == self.job_id).values(
                progress=st["progress"], message=st["message"], log=list(st["log"])[-100:]))


class JobManager:
    def __init__(self, workers: int = 1, mode: str | None = None):
        self.mode = (mode or os.environ.get("BASIS_JOB_MODE") or "process").lower()
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="basis-job")
        self._live: dict[str, dict[str, Any]] = {}
        self._meta: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def recover(self) -> int:
        """Jobs that were running when the server stopped can't resume: mark them failed."""
        with db.connect() as conn:
            res = conn.execute(update(db.jobs).where(db.jobs.c.status.in_(["queued", "running"])).values(
                status="failed", error="server restarted while the job was running", finished_at=db.utcnow()))
            return res.rowcount or 0

    def submit(self, kind: str, params: dict[str, Any], fn: Callable[[JobContext], Any], user_id: int | None = None,
               label: str | None = None) -> str:
        job_id = uuid.uuid4().hex[:12]
        with db.connect() as conn:
            conn.execute(db.jobs.insert().values(job_id=job_id, kind=kind, params=jsonable(params), status="queued",
                                                 progress=0.0, message="queued", log=[], created_at=db.utcnow()))
        self._meta[job_id] = {"user_id": user_id, "app_key": params.get("app_key"), "label": label or kind}
        if self.mode == "process" and kind in JOB_KINDS:
            self.pool.submit(self._run_process, job_id)
        else:
            self._live[job_id] = {"status": "queued", "progress": 0.0, "message": "queued",
                                  "log": deque(maxlen=MAX_LOG)}
            self.pool.submit(self._run_thread, job_id, fn)
        return job_id

    # ---- process mode: the heavy work happens in a child process; the API only watches the jobs table
    def _run_process(self, job_id: str) -> None:
        from ..config import get_settings
        s = get_settings()
        env = dict(os.environ, BASIS_DATABASE_URL=s.database_url or "", BASIS_DATA_DIR=str(s.data_dir),
                   BASIS_REPORTS_DIR=str(s.reports_dir), BASIS_RECIPE_FILE=str(s.recipe_file),
                   BASIS_RESEARCH_DIR=str(s.research_dir), BASIS_APPS_FILE=str(s.apps_file),
                   PYTHONIOENCODING="utf-8")
        kwargs: dict[str, Any] = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) | \
                getattr(subprocess, "CREATE_NO_WINDOW", 0)
        else:
            kwargs["preexec_fn"] = lambda: os.nice(5)
        from ..config import PROJECT_ROOT
        err_tail = ""
        try:
            proc = subprocess.run([sys.executable, "-m", "basis", "run-job", job_id], cwd=str(PROJECT_ROOT), env=env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                                  encoding="utf-8", errors="replace", **kwargs)
            err_tail = (proc.stderr or "")[-1500:]
            code = proc.returncode
        except Exception as exc:  # noqa: BLE001
            code, err_tail = -1, f"could not start the job process: {exc}"
        job = self.get(job_id) or {}
        if job.get("status") not in ("done", "failed"):
            with db.connect() as conn:
                conn.execute(update(db.jobs).where(db.jobs.c.job_id == job_id).values(
                    status="failed", message=f"job process exited with code {code}",
                    error=err_tail or f"exit code {code}", finished_at=db.utcnow()))
            job["status"] = "failed"
        meta = self._meta.get(job_id)
        if meta is not None and isinstance(job.get("result"), dict) and job["result"].get("app_key"):
            meta["app_key"] = job["result"]["app_key"]
        self._activity(job_id, job.get("status") == "done",
                       "" if job.get("status") == "done" else str(job.get("message") or "")[:200])

    def run_here(self, job_id: str) -> int:
        """Body of `python -m basis run-job`: run one queued job in this process."""
        with db.connect() as conn:
            row = conn.execute(select(db.jobs).where(db.jobs.c.job_id == job_id)).mappings().first()
        if not row:
            raise SystemExit(f"unknown job {job_id}")
        params = dict(row["params"] or {})
        self._live[job_id] = {"status": "queued", "progress": 0.0, "message": "queued", "log": deque(maxlen=MAX_LOG)}
        self._meta[job_id] = {"app_key": params.get("app_key"), "label": row["kind"]}
        self._run(job_id, JOB_KINDS[row["kind"]](params), log_activity=False)
        return 0 if self._live[job_id]["status"] == "done" else 1

    def _run_thread(self, job_id: str, fn: Callable[[JobContext], Any]) -> None:
        self._run(job_id, fn)

    def _activity(self, job_id: str, ok: bool, detail: str = "") -> None:
        from ..auth import log_activity
        m = self._meta.get(job_id, {})
        try:
            log_activity(m.get("user_id"), m.get("app_key"), "job_done" if ok else "job_failed",
                         f"{m.get('label', 'Job')} {'finished' if ok else 'failed'}{': ' + detail if detail else ''}",
                         {"job_id": job_id})
        except Exception:  # pragma: no cover - activity is best effort
            log.exception("could not log activity")

    def _run(self, job_id: str, fn: Callable[[JobContext], Any], log_activity: bool = True) -> None:
        ctx = JobContext(self, job_id)
        st = self._live[job_id]
        st["status"] = "running"
        with db.connect() as conn:
            conn.execute(update(db.jobs).where(db.jobs.c.job_id == job_id).values(status="running",
                                                                                  started_at=db.utcnow()))
        try:
            result = fn(ctx)
            if isinstance(result, dict) and self._meta.get(job_id, {}).get("app_key") and "app_key" not in result:
                result["app_key"] = self._meta[job_id]["app_key"]
            st.update(status="done", progress=1.0, message="done")
            ctx._flush(force=True)
            with db.connect() as conn:
                conn.execute(update(db.jobs).where(db.jobs.c.job_id == job_id).values(
                    status="done", progress=1.0, message="done", result=jsonable(result), finished_at=db.utcnow()))
            if log_activity:
                self._activity(job_id, True)
        except Exception as exc:  # noqa: BLE001 - every failure must be reported to the client
            log.exception("job %s failed", job_id)
            st.update(status="failed", message=str(exc)[:300])
            ctx.log(f"ERROR: {exc}")
            ctx._flush(force=True)
            with db.connect() as conn:
                conn.execute(update(db.jobs).where(db.jobs.c.job_id == job_id).values(
                    status="failed", error=f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-2000:]}",
                    message=str(exc)[:300], finished_at=db.utcnow()))
            if log_activity:
                self._activity(job_id, False, str(exc)[:200])

    def get(self, job_id: str) -> dict[str, Any] | None:
        with db.connect() as conn:
            row = conn.execute(select(db.jobs).where(db.jobs.c.job_id == job_id)).mappings().first()
        if not row:
            return None
        out = dict(row)
        live = self._live.get(job_id)
        if live and out["status"] in ("queued", "running"):
            out.update(status=live["status"], progress=live["progress"], message=live["message"], log=list(live["log"]))
        return jsonable(out)

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        with db.connect() as conn:
            rows = conn.execute(select(db.jobs.c.job_id, db.jobs.c.kind, db.jobs.c.status, db.jobs.c.progress,
                                       db.jobs.c.message, db.jobs.c.params, db.jobs.c.created_at, db.jobs.c.finished_at)
                                .order_by(db.jobs.c.created_at.desc()).limit(limit)).mappings().all()
        return jsonable([dict(r) for r in rows])

    def live_log(self, job_id: str, since: float = 0.0, job: dict | None = None) -> tuple[list[dict], float]:
        """Log lines after sequence number `since` (from memory for in-process jobs, else from the table)."""
        live = self._live.get(job_id)
        items = list(live["log"]) if live else list((job or self.get(job_id) or {}).get("log") or [])
        new = [x for x in items if float(x.get("i", x.get("t", 0))) > since]
        return new, (float(new[-1].get("i", new[-1].get("t", 0))) if new else since)

    def shutdown(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)


# --------------------------------------------------------------------------- job bodies
def pipeline_job(params: dict[str, Any]) -> Callable[[JobContext], Any]:
    """link or app_key → (add) → collect → clean → understand → evidence."""
    def run(ctx: JobContext) -> dict[str, Any]:
        steps = params.get("steps") or ["collect", "clean", "understand", "evidence"]
        out: dict[str, Any] = {}
        key = params.get("app_key")
        if params.get("link"):
            from ..collect.collector import add_from_link
            ctx.progress(0.01, f"Resolving {params['link']} …")
            added = add_from_link(params["link"], key=key, country=params.get("country", "in"),
                                  lang=params.get("lang", "en"))
            key = added["app_key"]
            self_meta = ctx.manager._meta.get(ctx.job_id)
            if self_meta is not None:
                self_meta["app_key"] = key
            out["added"] = {k: added.get(k) for k in ("app_key", "name", "play_id", "apple_id")}
            ctx.log(f"Found '{added.get('name')}' → key '{key}' (Play {added.get('play_id')}, App Store {added.get('apple_id')})")
        if not key:
            raise ValueError("Give either 'link' or 'app_key'.")
        out["app_key"] = key
        weights = {"collect": 0.55, "clean": 0.10, "understand": 0.25, "evidence": 0.10}
        done = 0.02
        for step in steps:
            ctx.progress(done, f"▶ {step}")
            if step == "collect":
                from ..collect.collector import collect
                cap = int(params.get("max_reviews") or 20000)
                seg_start, seg = done, weights["collect"]

                def collect_progress(msg: str, _start=seg_start, _seg=seg, _cap=cap) -> None:
                    # "[app] play: 41250 reviews stored, oldest …" → move the bar within the collect step
                    m = re.search(r"(?:play|github): (\d+) (?:reviews|issues) stored", msg)
                    if m:
                        ctx.progress(_start + _seg * min(0.97, int(m.group(1)) / _cap), msg)
                    else:
                        ctx.log(msg)

                # In the app, "reviews to collect" is a hard cap: busy apps reach it before the history target,
                # which keeps a first analysis to minutes instead of collecting 150k reviews.
                res = collect([key], max_reviews=cap, min_history_days=params.get("min_history_days") or 90,
                              hard_cap=cap, progress=collect_progress)
                out["collect"] = [{"store": r.store, "status": r.status, "fetched": r.fetched, "new": r.inserted}
                                  for r in res]
            elif step == "clean":
                from ..clean.pipeline import clean
                out["clean"] = clean([key], progress=ctx.log)
            elif step == "understand":
                from ..understand.pipeline import understand
                ctx.log("Grouping complaints into problems (embedding + clustering; several minutes for large apps)…")
                res = understand(key, llm=params.get("llm", "auto"))
                out["understand"] = {"run_id": res["run_id"], "metrics": res["metrics"]}
                ctx.log(f"{res['metrics']['issues']} issues, coverage {res['metrics']['coverage']:.0%}")
            elif step == "evidence":
                from ..evidence.engine import build_evidence
                res = build_evidence(key, llm=params.get("llm", "auto"))
                out["evidence"] = {"evidence_id": res["evidence_id"], "summary": res["summary"]}
                ctx.log(f"{res['summary']['alerts']} alerts, {res['summary']['claims']} evidence claims")
            else:
                raise ValueError(f"unknown step '{step}'")
            done += weights.get(step, 0.1)
            ctx.progress(done, f"✓ {step}")
        return out
    return run


def backtest_job(params: dict[str, Any]) -> Callable[[JobContext], Any]:
    def run(ctx: JobContext) -> dict[str, Any]:
        from ..backtest.runner import run_backtest
        res = run_backtest(params.get("apps"), params.get("split", "dev"), progress=ctx.log)
        return {k: res.get(k) for k in ("backtest_id", "pus", "ci", "components", "per_app", "skipped", "seconds")}
    return run


def research_job(params: dict[str, Any]) -> Callable[[JobContext], Any]:
    def run(ctx: JobContext) -> dict[str, Any]:
        from ..research import loop
        n = int(params.get("experiments", 10))
        rows = loop.run(experiments=n, minutes=params.get("minutes"), proposer=params.get("proposer", "auto"),
                        fast_only=bool(params.get("fast_only", True)), progress=ctx.log)
        best = loop.best_experiment()
        return {"experiments": len(rows), "kept": sum(r["status"] == "keep" for r in rows),
                "best": {"exp_id": best["exp_id"], "pus": best["pus"]} if best else None}
    return run


def project_backtest_job(params: dict[str, Any]) -> Callable[[JobContext], Any]:
    """Backtest one project on its own (does not touch the workspace dev/holdout results)."""
    def run(ctx: JobContext) -> dict[str, Any]:
        from ..backtest.runner import run_backtest
        key = params["app_key"]
        res = run_backtest([key], "project", progress=ctx.log, tag_latest=False, latest_name=f"latest_app_{key}")
        if not res.get("folds"):
            ctx.log(f"No past window could be scored: {res.get('skipped', {}).get(key, 'not enough history')}")
        return {"app_key": key, "backtest_id": res.get("backtest_id"), "pus": res.get("pus"),
                "skipped": res.get("skipped"), "seconds": res.get("seconds")}
    return run


JOB_KINDS: dict[str, Callable[[dict[str, Any]], Callable[[JobContext], Any]]] = {
    "analyze": pipeline_job, "backtest": backtest_job, "research": research_job,
    "project_backtest": project_backtest_job,
}
