"""Phase 4 entry point:  python -m basis evidence --app netflix

Loads the latest understanding run, computes the evidence (analysis.analyze), writes claims, optionally
a grounded PM brief, and persists everything (database + data/outputs/<app>/evidence_latest.json —
the file the API and frontend read).
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select

from .. import db
from .. import recipe as recipes
from ..config import get_settings
from ..jsonutil import jsonable as _jsonable
from ..llm import get_llm
from .analysis import analyze
from .claims import issue_claims, pm_brief
from .data import load_frame

log = logging.getLogger(__name__)


def build_evidence(app_key: str, run_id: str | None = None, recipe: dict | None = None, llm: str = "auto",
                   as_of: str | None = None, persist: bool = True) -> dict[str, Any]:
    t0 = time.time()
    recipe = recipes.validate(recipe) if recipe is not None else recipes.load()
    frame, meta, run_id = load_frame(app_key, run_id)
    if not meta:
        raise ValueError(f"Understanding run {run_id} has no issues.")
    ts = pd.Timestamp(as_of, tz="UTC") if as_of else None
    res = analyze(frame, meta, recipe, ts)
    for i, iss in res["issues"].items():
        m = meta[i]
        iss.update({"symptom": m.get("symptom"), "problem": m.get("problem"), "user_need": m.get("user_need"),
                    "keywords": m.get("keywords"), "coherence": m.get("coherence"),
                    "representative_ids": m.get("representative_ids"), "root_cause_id": m.get("root_cause_id"),
                    "size": m.get("size")})
        iss["claims"] = issue_claims(iss)

    with db.connect() as conn:
        app_row = conn.execute(select(db.apps.c.name).where(db.apps.c.app_key == app_key)).first()
        rc = conn.execute(select(db.root_causes).where(db.root_causes.c.run_id == run_id)).mappings().all()
    app_name = app_row.name if app_row else app_key
    res["root_causes"] = [dict(r) for r in rc]
    res["brief"] = pm_brief(get_llm(llm), app_name, res)
    res["summary"] = summarize(res)
    res.update({"app": app_key, "app_name": app_name, "run_id": run_id, "seconds": round(time.time() - t0, 1)})
    res = _jsonable(res)

    evidence_id = f"{run_id}-ev{db.utcnow():%Y%m%d%H%M%S}-{uuid.uuid4().hex[:4]}"
    res["evidence_id"] = evidence_id
    if persist:
        _persist(res, evidence_id)
        out_dir = get_settings().outputs_dir / app_key
        out_dir.mkdir(parents=True, exist_ok=True)
        text = json.dumps(res, indent=1, ensure_ascii=False)
        (out_dir / f"evidence_{evidence_id}.json").write_text(text, encoding="utf-8")
        (out_dir / "evidence_latest.json").write_text(text, encoding="utf-8")
        res["json_path"] = str(out_dir / "evidence_latest.json")
    return res


def summarize(res: dict[str, Any]) -> dict[str, Any]:
    issues = res.get("issues", {})
    tiers: dict[str, int] = {}
    for v in issues.values():
        tiers[v["tier"]] = tiers.get(v["tier"], 0) + 1
    vers = res.get("versions", {})
    return {
        "issues": len(issues), "tiers": tiers, "alerts": len(res.get("alerts", [])),
        "weeks": len(res.get("weeks", [])),
        "rising": sum(1 for v in issues.values() if v["trend"]["p"] < 0.05 and v["trend"]["growth"] > 1),
        "falling": sum(1 for v in issues.values() if v["trend"]["p"] < 0.05 and v["trend"]["growth"] < 1),
        "with_change_points": sum(1 for v in issues.values() if v["change_points"]),
        "version_tests": vers.get("tests", 0), "version_regressions": len(vers.get("regressions", [])),
        "version_fixes": len(vers.get("fixes", [])), "releases": len(vers.get("timeline", [])),
        "claims": sum(len(v.get("claims", [])) for v in issues.values()),
        "top": [{"issue_id": i, "title": issues[i]["title"], "priority": issues[i]["priority"]["score"],
                 "tier": issues[i]["tier"]} for i in res.get("ranking", [])[:5]],
    }


def _persist(res: dict[str, Any], evidence_id: str) -> None:
    with db.connect() as conn:
        conn.execute(db.evidence_runs.insert().values(
            evidence_id=evidence_id, app_key=res["app"], run_id=res["run_id"], created_at=db.utcnow(),
            as_of=pd.Timestamp(res["as_of"]).to_pydatetime(), recipe_hash=res["recipe_hash"],
            summary=res["summary"], status="ok"))
        db.upsert(conn, db.issue_evidence, [{
            "evidence_id": evidence_id, "issue_id": int(i), "app_key": res["app"], "title": v["title"],
            "priority": v["priority"]["score"], "tier": v["tier"], "share_recent": v["share_recent"],
            "trend": v["trend"], "change_points": v["change_points"], "versions": v["versions"],
            "impact": {"drag": v["impact"], "sensitivity": v["sensitivity"]}, "alert": v["alert"],
            "claims": v["claims"], "series": v["series"],
        } for i, v in res["issues"].items()], ["evidence_id", "issue_id"])


def load_latest(app_key: str) -> dict[str, Any] | None:
    path = get_settings().outputs_dir / app_key / "evidence_latest.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
