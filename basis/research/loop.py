"""Phase 6: the self-improving loop (Karpathy-style autoresearch for product understanding).

    python -m basis research init                   # measure the current recipe = experiment #0
    python -m basis research run --experiments 30   # propose → backtest → keep/discard, repeat
    python -m basis research try --set k=v --desc   # one hand-made (or coding-agent) experiment
    python -m basis research final                  # the hold-out exam: baseline vs best
    python -m basis research status

Every experiment is one walk-forward backtest on the dev apps. A candidate is kept only if it beats the
current best ON THE SAME FOLDS by ≥ min_delta PUS with paired-bootstrap P(better) ≥ min_p, and passes the
sanity gates. Kept recipes become config/recipe.yaml, so `understand` and `evidence` improve with them.
Everything lands in research/results.tsv (the lab notebook) and research/recipes/exp_XXXX.yaml.
"""
from __future__ import annotations

import json
import logging
import time
import traceback
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import func, select

from .. import db
from .. import recipe as recipes
from ..config import get_settings
from ..backtest.runner import run_backtest
from ..backtest.score import paired
from .proposers import Proposer, make_proposer

log = logging.getLogger(__name__)

MIN_DELTA = 0.25        # PUS points
MIN_P = 0.80            # paired-bootstrap probability that the candidate is better
TIE_DELTA = -0.05       # "unchanged" band for the simplicity rule

TSV_HEADER = "exp_id\tparent\tpus\tci_low\tci_high\tdelta\tp_improve\tstatus\tseconds\tproposer\tdescription\n"


def _dir() -> Path:
    d = get_settings().research_dir
    (d / "recipes").mkdir(parents=True, exist_ok=True)
    return d


def complexity(recipe: dict) -> float:
    """Simplicity criterion: fewer features and simpler models are preferred when scores tie."""
    f = recipe["forecast"]
    model_cost = {"naive": 0, "ewma": 1, "glm": 2, "hgb": 4, "ensemble": 5}[f["model"]]
    return len(f["features"]) * (1 if f["model"] in ("hgb", "ensemble") else 0) + model_cost


def history() -> list[dict[str, Any]]:
    with db.connect() as conn:
        rows = conn.execute(select(db.research_experiments).order_by(db.research_experiments.c.exp_id)).mappings().all()
    return [dict(r) for r in rows]


def best_experiment() -> dict[str, Any] | None:
    kept = [h for h in history() if h["status"] in ("baseline", "keep")]
    return kept[-1] if kept else None


def _folds_of(exp: dict[str, Any]) -> list[dict]:
    p = get_settings().outputs_dir / "backtest" / f"{exp['backtest_id']}.json"
    if not p.exists():
        raise FileNotFoundError(f"Backtest file for experiment #{exp['exp_id']} is missing ({p}). Re-run `research init`.")
    return json.loads(p.read_text(encoding="utf-8"))["folds"]


def _record(row: dict[str, Any]) -> dict[str, Any]:
    with db.connect() as conn:
        nxt = conn.execute(select(func.coalesce(func.max(db.research_experiments.c.exp_id), -1))).scalar() + 1
        row = {**row, "exp_id": int(nxt), "created_at": db.utcnow()}
        conn.execute(db.research_experiments.insert().values(**row))
    d = _dir()
    tsv = d / "results.tsv"
    if not tsv.exists():
        tsv.write_text(TSV_HEADER, encoding="utf-8")

    def f(x):
        return "" if x is None else (f"{x:.3f}" if isinstance(x, float) else str(x))
    with tsv.open("a", encoding="utf-8") as fh:
        fh.write("\t".join(f(row.get(k)) for k in ("exp_id", "parent_id", "pus", "ci_low", "ci_high", "delta",
                                                   "p_improve", "status", "seconds", "proposer"))
                 + "\t" + (row.get("description") or "").replace("\t", " ").replace("\n", " ") + "\n")
    _mlflow(row)
    recipes.save(row["recipe"], d / "recipes" / f"exp_{row['exp_id']:04d}.yaml",
                 header=f"# experiment #{row['exp_id']} · {row['status']} · PUS {row.get('pus')}\n# {row.get('description', '')}")
    return row


def _mlflow(row: dict[str, Any]) -> None:
    """Optional mirror of every experiment into MLflow (pip install mlflow; set MLFLOW_TRACKING_URI).
    results.tsv and the database stay the source of truth."""
    import os
    if not os.environ.get("MLFLOW_TRACKING_URI"):
        return
    try:
        import mlflow
    except ImportError:
        return
    try:
        mlflow.set_experiment("basis-autoresearch")
        with mlflow.start_run(run_name=f"exp_{row['exp_id']:04d}"):
            mlflow.set_tags({"status": row["status"], "proposer": row.get("proposer"), "parent": row.get("parent_id")})
            mlflow.log_params({k: str(v)[:250] for k, v in (row.get("changes") or {}).items()})
            metrics = {"pus": row.get("pus"), "delta": row.get("delta"), "p_improve": row.get("p_improve")}
            for k, v in ((row.get("components") or {}).get("parts") or {}).items():
                metrics[f"part_{k}"] = v
            mlflow.log_metrics({k: float(v) for k, v in metrics.items() if isinstance(v, (int, float))})
    except Exception as exc:  # pragma: no cover - tracking must never break the loop
        log.warning("MLflow logging failed: %s", exc)


def init(apps: list[str] | None = None, embedder=None, progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Experiment #0: measure the current config/recipe.yaml on the dev apps."""
    if history():
        raise ValueError("The lab notebook already has experiments. Use `research run`, or `research reset` to start over.")
    recipe = recipes.load()
    t0 = time.time()
    from ..backtest.runner import load_latest, split_apps
    prev = load_latest("dev")
    if prev and prev.get("recipe_hash") == recipes.recipe_hash(recipe) and prev.get("backtest_id") \
            and sorted(prev["apps"]) == sorted(apps or split_apps("dev")):
        bt = prev                                   # `backtest` already measured exactly this recipe → reuse it
        (progress or print)(f"Reusing backtest {bt['backtest_id']} (same recipe, same apps).")
    else:
        bt = run_backtest(apps, "dev", recipe, embedder, progress=progress)
    if not bt.get("backtest_id"):
        raise ValueError("Backtest produced no folds — collect/clean more data first.")
    return _record({"parent_id": None, "recipe_hash": recipes.recipe_hash(recipe), "recipe": recipe, "changes": {},
                    "description": "baseline: hand-tuned recipe", "proposer": "human", "status": "baseline",
                    "pus": bt["pus"], "ci_low": bt["ci"][0], "ci_high": bt["ci"][1], "delta": 0.0, "p_improve": None,
                    "components": bt["components"], "seconds": round(time.time() - t0, 1),
                    "backtest_id": bt["backtest_id"]})


def evaluate_candidate(changes: dict[str, Any], description: str, proposer: str, apps: list[str] | None = None,
                       embedder=None, progress=None, min_delta: float = MIN_DELTA, min_p: float = MIN_P,
                       _best: tuple[dict, list[dict]] | None = None) -> dict[str, Any]:
    """Run ONE experiment against the current best and record keep/discard/invalid/crash."""
    best = best_experiment()
    if best is None:
        raise ValueError("No baseline yet. Run: python -m basis research init")
    best_recipe = recipes.validate(best["recipe"])
    best_folds = _best[1] if _best else _folds_of(best)
    cand = best_recipe
    for p, v in changes.items():
        cand = recipes.set_value(cand, p, v)
    h = recipes.recipe_hash(cand)
    base = {"parent_id": best["exp_id"], "recipe_hash": h, "recipe": cand, "description": description,
            "proposer": proposer, "changes": {p: recipes.get(cand, p) for p in changes}}
    if h == recipes.recipe_hash(best_recipe) or any(x["recipe_hash"] == h for x in history()):
        return {**base, "status": "duplicate", "recorded": False}
    t0 = time.time()
    try:
        bt = run_backtest(apps or best_apps(best), "dev", cand, embedder, progress=progress, tag_latest=False)
    except Exception as exc:  # a crash is a result too (Karpathy logs them)
        log.error("experiment crashed: %s", exc)
        return _record({**base, "status": "crash", "seconds": round(time.time() - t0, 1),
                        "description": f"{description} [crash: {type(exc).__name__}: {str(exc)[:120]}]",
                        "components": {"traceback": traceback.format_exc()[-1500:]}})
    comp = bt["components"]
    pair = paired(bt["folds"], best_folds)
    if not comp.get("valid"):
        status = "invalid"
    elif pair["delta"] >= min_delta and pair["p_improve"] >= min_p:
        status = "keep"
    elif pair["delta"] >= TIE_DELTA and complexity(cand) < complexity(best_recipe):
        status = "keep"
        description += " [simplicity: same score, simpler recipe]"
    else:
        status = "discard"
    row = _record({**base, "status": status, "pus": bt["pus"], "ci_low": bt["ci"][0], "ci_high": bt["ci"][1],
                   "delta": pair["delta"], "p_improve": pair["p_improve"], "components": comp,
                   "seconds": round(time.time() - t0, 1), "backtest_id": bt.get("backtest_id"),
                   "description": description})
    if status == "keep":
        recipes.save(cand, header=(f"# Basis recipe — written by the self-improving loop (Phase 6)\n"
                                   f"# experiment #{row['exp_id']}: PUS {bt['pus']:.2f} "
                                   f"(Δ{pair['delta']:+.2f} vs #{best['exp_id']}, P(better)={pair['p_improve']:.2f})\n"
                                   f"# {description}\n# Allowed ranges: basis/recipe.py (SPACE). History: research/results.tsv"))
        row["folds"] = bt["folds"]
    return row


def best_apps(exp: dict[str, Any]) -> list[str] | None:
    with db.connect() as conn:
        r = conn.execute(select(db.backtest_runs.c.apps).where(db.backtest_runs.c.backtest_id == exp["backtest_id"])).first()
    return list(r.apps) if r and r.apps else None


def run(experiments: int = 20, minutes: float | None = None, proposer: str = "auto", fast_only: bool = False,
        seed: int = 0, apps: list[str] | None = None, embedder=None, progress: Callable[[str], None] | None = None,
        min_delta: float = MIN_DELTA, min_p: float = MIN_P, _proposer: Proposer | None = None) -> list[dict[str, Any]]:
    """The loop. Stops after `experiments` or `minutes`, whichever comes first."""
    say = progress or (lambda m: print(m, flush=True))
    best = best_experiment()
    if best is None:
        say("No baseline yet — measuring the current recipe first (experiment #0).")
        best = init(apps, embedder, progress)
    program_path = get_settings().research_dir / "program.md"
    program = program_path.read_text(encoding="utf-8") if program_path.exists() else ""
    prop = _proposer or make_proposer(proposer, seed=seed, fast_only=fast_only, program=program)
    say(f"Best so far: #{best['exp_id']} PUS {best['pus']:.2f}. Proposer: {prop.name}. "
        f"Budget: {experiments} experiments" + (f" / {minutes} min" if minutes else ""))
    deadline = time.time() + minutes * 60 if minutes else None
    best_folds = _folds_of(best)
    results, done, dupes = [], 0, 0
    while done < experiments and (deadline is None or time.time() < deadline):
        hist = history()
        p = prop.propose(recipes.validate(best["recipe"]), hist)
        if not p["changes"]:
            dupes += 1
            if dupes > 20:
                say("Proposer keeps repeating itself — stopping.")
                break
            continue
        row = evaluate_candidate(p["changes"], p["description"], p["proposer"], apps, embedder, None, min_delta, min_p,
                                 _best=(best, best_folds))
        if row["status"] == "duplicate":
            dupes += 1
            prop.observe(p, None, False)
            if dupes > 20:
                say("Proposer keeps repeating itself — stopping.")
                break
            continue
        done += 1
        kept = row["status"] == "keep"
        prop.observe(p, row.get("pus"), kept)
        say(f"#{row['exp_id']:<4} {row['status']:<8} PUS {row.get('pus') or 0:6.2f}  Δ{row.get('delta') or 0:+.2f}  "
            f"P(better)={row.get('p_improve') or 0:.2f}  {row['description'][:90]}")
        if kept:
            best_folds = row.pop("folds")
            best = {k: v for k, v in row.items()}
        results.append(row)
    say(f"Done. Best: #{best['exp_id']} PUS {best['pus']:.2f}. config/recipe.yaml updated." if any(
        r["status"] == "keep" for r in results) else f"Done. No improvement this session; best is still #{best['exp_id']}.")
    return results


def final(embedder=None, progress=None) -> dict[str, Any]:
    """The hold-out exam: does the improvement found on dev apps carry over to apps the loop never saw?"""
    hist = history()
    base = next((h for h in hist if h["status"] == "baseline"), None)
    best = best_experiment()
    if base is None:
        raise ValueError("No baseline. Run `research init` first.")
    a = run_backtest(None, "holdout", base["recipe"], embedder, progress=progress, tag_latest=False)
    b = run_backtest(None, "holdout", best["recipe"], embedder, progress=progress, tag_latest=False) \
        if best["exp_id"] != base["exp_id"] else a
    pair = paired(b["folds"], a["folds"])
    out = {"baseline": {"exp_id": base["exp_id"], "pus": a["pus"], "ci": a["ci"], "dev_pus": base["pus"]},
           "best": {"exp_id": best["exp_id"], "pus": b["pus"], "ci": b["ci"], "dev_pus": best["pus"]},
           "holdout_apps": a["apps"], "delta": pair["delta"], "p_improve": pair["p_improve"],
           "dev_delta": round((best["pus"] or 0) - (base["pus"] or 0), 3),
           "verdict": ("generalises" if pair["delta"] > 0 and pair["p_improve"] >= 0.8 else
                       "no clear transfer (possible overfitting to dev apps)" if best["exp_id"] != base["exp_id"]
                       else "no experiments kept yet"),
           "components": {"baseline": a["components"], "best": b["components"]}, "created_at": db.utcnow().isoformat()}
    (_dir() / "final.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    return out


def reset() -> int:
    with db.connect() as conn:
        n = conn.execute(db.research_experiments.delete()).rowcount
    tsv = _dir() / "results.tsv"
    if tsv.exists():
        tsv.rename(tsv.with_suffix(f".{int(time.time())}.bak"))
    return n
