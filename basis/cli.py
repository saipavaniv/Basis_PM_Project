"""Command line interface:  python -m basis <command>

  init                      create the database and load config/apps.yaml
  resolve <link>            show which store apps a link/name points to (no saving)
  add <link>                add an app from a link (Play/App Store/website/name)
  collect [--app KEY ...]   collect app details + reviews (resumable)
  clean   [--app KEY ...]   Phase 2: clean, detect language, flag spam/duplicates
  translate [--app KEY]     Phase 2: translate a sample of non-English reviews (needs an LLM key)
  audit-clean               Phase 2: LLM judge audits a random sample of the cleaning flags
  freeze  --name NAME       Phase 2: freeze an immutable dataset snapshot with time split + held-out apps
  understand --app KEY      Phase 3: find issues and root causes for one app
  evidence --app KEY        Phase 4: trends, change points, version regressions, rating impact, priorities
  backtest [--split dev]    Phase 5: walk-forward backtest → Product Understanding Score (PUS)
  research init|run|try|final|status|reset
                            Phase 6: the self-improving loop (Karpathy-style autoresearch)
  serve                     Phase 7: start the API (http://127.0.0.1:8000/docs)
  report phase1..phase6
  status                    quick overview of what is in the database
"""
from __future__ import annotations

import argparse
import json
import logging
import sys

from sqlalchemy import func, select

from . import db
from .config import get_settings


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(level=logging.INFO if verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def cmd_init(args) -> None:
    from .collect.collector import resolve_missing_apple_ids, sync_catalogue
    db.init_db()
    apps = sync_catalogue()
    print(f"Database ready at {get_settings().database_url}")
    print(f"Loaded {len(apps)} apps from {get_settings().apps_file}")
    if not args.skip_apple:
        print("Looking up App Store ids (skip with --skip-apple)...")
        resolve_missing_apple_ids()


def cmd_resolve(args) -> None:
    from .collect.resolver import resolve
    print(json.dumps(resolve(args.link, country=args.country, lang=args.lang).to_dict(), indent=2, default=str))


def cmd_add(args) -> None:
    from .collect.collector import add_from_link
    out = add_from_link(args.link, key=args.key, category=args.category, country=args.country, lang=args.lang,
                        holdout=args.holdout)
    print(f"Added '{out['app_key']}': Play={out['play_id']} (conf {out['play_confidence']}), "
          f"App Store={out['apple_id']} (conf {out['apple_confidence']})")
    for n in out["notes"]:
        print("  note:", n)


def cmd_collect(args) -> None:
    from .collect.collector import collect
    stores = tuple(args.stores.split(","))
    results = collect(args.app or None, stores=stores, max_reviews=args.max_reviews,
                      min_history_days=args.min_history_days, hard_cap=args.hard_cap)
    print("\nSummary:")
    for r in results:
        print(f"  {r.app_key:<12} {r.store:<5} {r.status:<8} fetched={r.fetched:<7} new={r.inserted:<7} "
              f"pages={r.pages:<5} retries={r.retries} {r.message}")


def cmd_clean(args) -> None:
    from .clean.pipeline import clean
    stats = clean(args.app or None)
    for k, v in stats.items():
        print(f"  {k}: {v}")


def cmd_translate(args) -> None:
    from .clean.translate import translate_sample
    n = translate_sample(args.app or None, per_app=args.per_app)
    print(f"Translated {n} reviews (cached in the database).")


def cmd_audit_clean(args) -> None:
    from .clean.audit import run_audit
    print(json.dumps(run_audit(sample_per_group=args.per_group), indent=2, ensure_ascii=False))


def cmd_freeze(args) -> None:
    from .clean.freeze import freeze
    manifest = freeze(args.name, test_days=args.test_days)
    print(json.dumps(manifest, indent=2, default=str))


def cmd_understand(args) -> None:
    from .understand.pipeline import understand
    for key in args.app:
        out = understand(key, snapshot=args.snapshot, llm=args.llm, min_cluster_size=args.min_cluster_size,
                         seed=args.seed)
        print(json.dumps(out["metrics"], indent=2, default=str))
        print(f"Issues written to {out['json_path']}")


def cmd_evidence(args) -> None:
    from .evidence.engine import build_evidence
    for key in args.app:
        res = build_evidence(key, run_id=args.run, llm=args.llm)
        s = res["summary"]
        print(f"[{key}] {s['issues']} issues · {s['weeks']} weeks · {s['alerts']} alerts · {s['rising']} rising / "
              f"{s['falling']} falling · {s['version_regressions']} version regressions ({s['version_tests']} tests) · "
              f"{s['claims']} claims · {res['seconds']}s")
        for t in s["top"]:
            print(f"    {t['tier']}  {t['priority']:5.1f}  {t['title']}")
        print(f"  → {res['json_path']}")


def cmd_backtest(args) -> None:
    from .backtest.runner import run_backtest
    res = run_backtest(args.app or None, args.split, progress=print, use_cache=not args.no_cache)
    c = res["components"]
    print(f"\nPUS ({args.split}) = {res['pus']:.2f}  (95% CI {res['ci'][0]:.1f}–{res['ci'][1]:.1f})  "
          f"in {res['seconds']}s")
    for k, v in c["parts"].items():
        print(f"  {k:<12} {v:.3f}")
    print(f"  raw: {json.dumps(c['raw'])}")
    if res.get("skipped"):
        print(f"  skipped: {res['skipped']}")


def cmd_research(args) -> None:
    from .research import loop
    if args.action == "init":
        row = loop.init(args.app or None, progress=print)
        print(f"Baseline recorded: experiment #0, PUS {row['pus']:.2f} ({row['ci_low']:.1f}–{row['ci_high']:.1f})")
    elif args.action == "run":
        loop.run(experiments=args.experiments, minutes=args.minutes, proposer=args.proposer,
                 fast_only=args.fast_only, seed=args.seed, apps=args.app or None)
    elif args.action == "try":
        if not args.set:
            raise ValueError("give at least one --set knob=value (see basis/recipe.py SPACE)")
        changes = {}
        for kv in args.set:
            k, _, v = kv.partition("=")
            changes[k.strip()] = _parse_value(v.strip())
        row = loop.evaluate_candidate(changes, args.desc or ", ".join(args.set), "human/agent", args.app or None,
                                      progress=print)
        print(f"#{row.get('exp_id', '-')} {row['status']}  PUS {row.get('pus') or 0:.2f}  "
              f"Δ{row.get('delta') or 0:+.2f}  P(better)={row.get('p_improve') or 0:.2f}")
    elif args.action == "final":
        out = loop.final(progress=print)
        print(json.dumps({k: out[k] for k in ("baseline", "best", "delta", "p_improve", "verdict")}, indent=2))
    elif args.action == "status":
        best = loop.best_experiment()
        for h in loop.history()[-25:]:
            print(f"#{h['exp_id']:<4} {h['status']:<9} {h['pus'] or 0:6.2f}  Δ{h['delta'] or 0:+.2f}  "
                  f"{(h['description'] or '')[:80]}")
        print(f"Best: #{best['exp_id']} PUS {best['pus']:.2f}" if best else "No experiments yet.")
    elif args.action == "reset":
        print(f"Removed {loop.reset()} experiments (results.tsv backed up).")


def _parse_value(v: str):
    import yaml
    return yaml.safe_load(v)


def cmd_serve(args) -> None:
    import os

    import uvicorn
    from .config import get_settings
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print(f"WARNING: listening on {args.host} makes Basis reachable from other machines on your network.")
        if not get_settings().secret_key:
            print("         Set BASIS_SECRET_KEY in .env and put HTTPS (a reverse proxy) in front of it.")
    docs = os.environ.get("BASIS_DOCS", "").lower() in ("1", "true", "yes")
    print(f"Basis API on http://{args.host}:{args.port}" + ("  (docs: /docs)" if docs else ""))
    uvicorn.run("basis.api.app:app", host=args.host, port=args.port, reload=args.reload, log_level="info",
                server_header=False, proxy_headers=False)


def cmd_report(args) -> None:
    from importlib import import_module
    module = {"phase1": "collection_report", "phase2": "cleaning_report", "phase3": "understanding_report",
              "phase4": "evidence_report", "phase5": "backtest_report", "phase6": "research_report"}[args.which]
    print(f"Report written to {import_module(f'.reports.{module}', __package__).build()}")


def cmd_demo_user(args) -> None:
    """Create (or reset) the shared read-only account that the website's "Explore the demo" button signs in with."""
    from sqlalchemy import select, update
    from . import auth, db
    email = args.email.strip().lower()
    auth.check_password_strength(args.password, email, "Demo visitor")
    with db.connect() as conn:
        row = conn.execute(select(db.users).where(db.users.c.email == email)).first()
        if row is None:
            if not conn.execute(select(db.users.c.user_id).where(db.users.c.role == "owner")).first():
                sys.exit("Create your own owner account first (sign in to Basis once), then add the demo account.")
            conn.execute(db.users.insert().values(email=email, name="Demo visitor", role="viewer",
                                                  password_hash=auth.hash_password(args.password),
                                                  created_at=db.utcnow()))
            print(f"Created read-only demo account {email}.")
        else:
            if row.role != "viewer":
                sys.exit(f"{email} is an existing {row.role} account; pick another email for the demo.")
            conn.execute(update(db.users).where(db.users.c.user_id == row.user_id)
                         .values(password_hash=auth.hash_password(args.password)))
            print(f"Reset the password of demo account {email}.")
    print("Add these lines so the site shows the demo button and visitors can't change its password:\n"
          f"  .env on this computer:   BASIS_DEMO_EMAILS={email}\n"
          f"  Vercel → Environment:    NEXT_PUBLIC_DEMO_EMAIL={email}\n"
          f"                           NEXT_PUBLIC_DEMO_PASSWORD=<the same password>")


def cmd_db(args) -> None:
    from . import maintenance
    if args.action == "merge":
        if not args.source:
            raise SystemExit("usage: python -m basis db merge data/hindsight.db")
        maintenance.merge(args.source)
    elif args.action == "index":
        made = maintenance.ensure_indexes(print)
        print("indexes up to date" if not made else "")
    else:
        for k, v in maintenance.stats().items():
            print(f"{k:<22} {v:>10,}")


def cmd_run_job(args) -> None:
    """Used by the API: run one queued job in this process (so the API stays responsive)."""
    from .api.jobs import JobManager
    raise SystemExit(JobManager(mode="thread").run_here(args.job_id))


def cmd_llm_check(args) -> None:
    from .llm import check
    r = check()
    if not r.get("on"):
        print(f"AI assist is OFF: {r.get('reason')}")
        print("Edit .env in the project folder, then restart `python -m basis serve`.")
        return
    print(f"provider/model : {r['name']}")
    if r.get("ok"):
        print(f"test call      : OK in {r['seconds']}s, reply={r.get('reply')!r}")
        if r.get("model_used") and f":{r['model_used']}" not in r["name"]:
            print(f"model used     : {r['model_used']} (the first model in LLM_MODEL was unavailable, so Basis "
                  "fell back to it automatically)")
        if r.get("hint"):
            print("note           : " + r["hint"])
    else:
        print(f"test call      : FAILED  {r.get('error')}")
        print("Every model in the fallback list failed. If they all say 'busy', Google is overloaded: try again "
              "in a few minutes.")
        if r.get("available_models"):
            print("models this key can use (set one as LLM_MODEL in .env):")
            for m in r["available_models"]:
                print("   ", m)


def cmd_status(args) -> None:
    with db.connect() as conn:
        rows = conn.execute(select(db.reviews.c.app_key, db.reviews.c.store, func.count(),
                                   func.min(db.reviews.c.created_at), func.max(db.reviews.c.created_at))
                            .group_by(db.reviews.c.app_key, db.reviews.c.store).order_by(db.reviews.c.app_key)).all()
    if not rows:
        print("No reviews yet. Run: python -m basis init  then  python -m basis collect")
    for r in rows:
        print(f"{r[0]:<12} {r[1]:<5} {r[2]:>8,}  {str(r[3])[:10]} → {str(r[4])[:10]}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="basis", description="Basis — measurable product intelligence")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init"); s.add_argument("--skip-apple", action="store_true"); s.set_defaults(fn=cmd_init)

    for name, fn in (("resolve", cmd_resolve), ("add", cmd_add)):
        s = sub.add_parser(name); s.add_argument("link")
        s.add_argument("--country", default="in"); s.add_argument("--lang", default="en")
        if name == "add":
            s.add_argument("--key"); s.add_argument("--category"); s.add_argument("--holdout", action="store_true")
        s.set_defaults(fn=fn)

    s = sub.add_parser("collect")
    s.add_argument("--app", nargs="*", help="app keys (default: all)")
    s.add_argument("--stores", default="play,apple")
    s.add_argument("--max-reviews", type=int); s.add_argument("--min-history-days", type=int)
    s.add_argument("--hard-cap", type=int)
    s.set_defaults(fn=cmd_collect)

    s = sub.add_parser("clean"); s.add_argument("--app", nargs="*"); s.set_defaults(fn=cmd_clean)
    s = sub.add_parser("translate"); s.add_argument("--app", nargs="*"); s.add_argument("--per-app", type=int, default=150)
    s.set_defaults(fn=cmd_translate)
    s = sub.add_parser("audit-clean"); s.add_argument("--per-group", type=int, default=40); s.set_defaults(fn=cmd_audit_clean)
    s = sub.add_parser("freeze"); s.add_argument("--name", required=True); s.add_argument("--test-days", type=int, default=30)
    s.set_defaults(fn=cmd_freeze)

    s = sub.add_parser("understand")
    s.add_argument("--app", nargs="+", required=True)
    s.add_argument("--snapshot", help="snapshot name (default: live cleaned data)")
    s.add_argument("--llm", choices=["auto", "anthropic", "openai", "none"], default="auto")
    s.add_argument("--min-cluster-size", type=int)
    s.add_argument("--seed", type=int, default=42)
    s.set_defaults(fn=cmd_understand)

    s = sub.add_parser("evidence")
    s.add_argument("--app", nargs="+", required=True)
    s.add_argument("--run", help="understanding run id (default: latest)")
    s.add_argument("--llm", choices=["auto", "anthropic", "openai", "none"], default="auto")
    s.set_defaults(fn=cmd_evidence)

    s = sub.add_parser("backtest")
    s.add_argument("--split", choices=["dev", "holdout"], default="dev")
    s.add_argument("--app", nargs="*", help="limit to these apps")
    s.add_argument("--no-cache", action="store_true", help="re-cluster every fold")
    s.set_defaults(fn=cmd_backtest)

    s = sub.add_parser("research")
    s.add_argument("action", choices=["init", "run", "try", "final", "status", "reset"])
    s.add_argument("--experiments", type=int, default=20)
    s.add_argument("--minutes", type=float)
    s.add_argument("--proposer", choices=["auto", "llm", "mutate", "optuna"], default="auto")
    s.add_argument("--fast-only", action="store_true", help="only knobs that don't need re-clustering")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--app", nargs="*", help="dev apps to use (default: all dev apps with data)")
    s.add_argument("--set", action="append", help="for `try`: knob=value, e.g. forecast.model=hgb")
    s.add_argument("--desc", help="for `try`: what this experiment tests")
    s.set_defaults(fn=cmd_research)

    s = sub.add_parser("serve")
    s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8000)
    s.add_argument("--reload", action="store_true")
    s.set_defaults(fn=cmd_serve)

    s = sub.add_parser("report")
    s.add_argument("which", choices=["phase1", "phase2", "phase3", "phase4", "phase5", "phase6"])
    s.set_defaults(fn=cmd_report)
    s = sub.add_parser("status"); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("db", help="database maintenance: merge | index | stats")
    s.add_argument("action", choices=["merge", "index", "stats"]); s.add_argument("source", nargs="?")
    s.set_defaults(fn=cmd_db)
    s = sub.add_parser("demo-user", help="create the read-only account for the public demo")
    s.add_argument("--email", default="demo@basis.app"); s.add_argument("--password", required=True)
    s.set_defaults(fn=cmd_demo_user)
    s = sub.add_parser("run-job", help=argparse.SUPPRESS); s.add_argument("job_id"); s.set_defaults(fn=cmd_run_job)
    s = sub.add_parser("llm-check", help="check the AI-assist setup with one real call"); s.set_defaults(fn=cmd_llm_check)
    return p


def main(argv: list[str] | None = None) -> int:
    try:  # show progress immediately even when output is redirected to a file
        sys.stdout.reconfigure(line_buffering=True)
    except AttributeError:  # pragma: no cover
        pass
    args = build_parser().parse_args(argv)
    _setup_logging(args.verbose)
    try:
        args.fn(args)
    except KeyboardInterrupt:
        print("\nStopped. Progress is saved — run the same command again to resume.")
        return 130
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0
