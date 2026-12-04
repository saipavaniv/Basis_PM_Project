"""Database maintenance: merge an older SQLite file into the current one, add indexes.

`python -m basis db merge data/hindsight.db` copies every row the current
database does not already have (INSERT OR IGNORE, by primary key). Tables that
only exist on one side are skipped; columns are matched by name so an older
schema merges into a newer one.
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any

from sqlalchemy import Index, inspect

from . import db
from .config import get_settings

# integer ids that nothing else points at: let the target assign fresh ones
_FRESH_ID = {"activity", "app_snapshots", "challenges", "collection_runs", "custom_issues",
             "hypotheses", "reports", "review_labels"}
_NEVER = {"users", "invites", "kv"}          # accounts and secrets stay with the current database


def _sqlite_path() -> Path:
    url = get_settings().database_url or ""
    if not url.startswith("sqlite:///"):
        raise SystemExit("db merge works on SQLite databases only")
    return Path(url[len("sqlite:///"):])


def merge(source: str | Path, progress=print) -> dict[str, int]:
    src = Path(source).resolve()
    dst = _sqlite_path().resolve()
    if not src.exists():
        raise SystemExit(f"not found: {src}")
    if src == dst:
        raise SystemExit("source and target are the same file")
    db.init_db()                                   # make sure every current table exists
    con = sqlite3.connect(dst, timeout=60)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("ATTACH DATABASE ? AS old", (str(src),))
    marker = f"merged:{src.name}:{src.stat().st_size}"
    if con.execute("SELECT 1 FROM main.kv WHERE key=?", (marker,)).fetchone():
        con.close()
        progress(f"{src.name} was already merged into {dst.name}; nothing to do.")
        return {}
    old_tables = {r[0] for r in con.execute("SELECT name FROM old.sqlite_master WHERE type='table'")}
    counts: dict[str, int] = {}
    t0 = time.time()
    try:
        con.execute("BEGIN")
        for table in db.metadata.sorted_tables:
            name = table.name
            if name in _NEVER or name not in old_tables:
                continue
            new_cols = [c.name for c in table.columns]
            old_cols = {r[1] for r in con.execute(f'PRAGMA old.table_info("{name}")')}
            cols = [c for c in new_cols if c in old_cols]
            if name in _FRESH_ID and "id" in cols:
                cols.remove("id")
            if not cols:
                continue
            collist = ", ".join(f'"{c}"' for c in cols)
            before = con.execute(f'SELECT COUNT(*) FROM main."{name}"').fetchone()[0]
            con.execute(f'INSERT OR IGNORE INTO main."{name}" ({collist}) SELECT {collist} FROM old."{name}"')
            added = con.execute(f'SELECT COUNT(*) FROM main."{name}"').fetchone()[0] - before
            counts[name] = added
            if added:
                progress(f"  {name:<22} +{added:,}")
        con.execute("INSERT OR REPLACE INTO main.kv (key, value) VALUES (?, ?)", (marker, '"done"'))
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.execute("DETACH DATABASE old")
        con.close()
    progress(f"merged {src.name} → {dst.name} in {time.time() - t0:.0f}s")
    ensure_indexes(progress)
    return counts


# Composite indexes for the queries the workspace runs most (added to existing databases on startup).
_EXTRA_INDEXES = [
    ("reviews", "ix_reviews_app_created", ("app_key", "created_at")),
    ("reviews", "ix_reviews_app_store", ("app_key", "store")),
    ("clean_reviews", "ix_clean_app_keep", ("app_key", "keep")),
    ("issue_assignments", "ix_assign_review", ("review_id",)),
    ("issues", "ix_issues_run", ("run_id",)),
    ("jobs", "ix_jobs_created", ("created_at",)),
]


def ensure_indexes(progress=None) -> list[str]:
    eng = db.get_engine()
    insp = inspect(eng)
    made = []
    for table_name, ix_name, cols in _EXTRA_INDEXES:
        table = db.metadata.tables.get(table_name)
        if table is None or not insp.has_table(table_name):
            continue
        have = {i["name"] for i in insp.get_indexes(table_name)}
        if ix_name in have or any(c not in table.c for c in cols):
            continue
        Index(ix_name, *[table.c[c] for c in cols]).create(eng, checkfirst=True)
        made.append(ix_name)
    if made and progress:
        progress("indexes added: " + ", ".join(made))
    if eng.dialect.name == "sqlite":
        with eng.begin() as conn:
            conn.exec_driver_sql("PRAGMA optimize")
    return made


def stats() -> dict[str, Any]:
    eng = db.init_db()
    insp = inspect(eng)
    out = {}
    with eng.connect() as conn:
        for t in db.metadata.sorted_tables:
            if insp.has_table(t.name):
                out[t.name] = conn.exec_driver_sql(f'SELECT COUNT(*) FROM "{t.name}"').scalar()
    return out
