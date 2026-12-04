"""Database schema and helpers (SQLAlchemy Core).

SQLite by default (a single file in data/), but every query goes through
SQLAlchemy so the same code runs on PostgreSQL later (Phase 7) by changing
BASIS_DATABASE_URL.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterable, Iterator, Sequence

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    event,
    select,
)
from sqlalchemy.engine import Engine

from .config import get_settings

metadata = MetaData()

# ---------------------------------------------------------------- Phase 1
apps = Table(
    "apps", metadata,
    Column("app_key", String(64), primary_key=True),
    Column("name", String(200), nullable=False),
    Column("category", String(64)),
    Column("play_id", String(200)),
    Column("apple_id", String(32)),
    Column("country", String(8), nullable=False, default="in"),
    Column("lang", String(8), nullable=False, default="en"),
    Column("holdout", Boolean, nullable=False, default=False),
    Column("website", String(300)),
    Column("source", String(32)),          # config | link
    Column("resolver_notes", JSON),         # how the ids were found (confidence, alternatives)
    Column("created_at", DateTime(timezone=True)),
    Column("updated_at", DateTime(timezone=True)),
)

app_snapshots = Table(
    "app_snapshots", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("store", String(8), nullable=False),         # play | apple
    Column("fetched_at", DateTime(timezone=True), nullable=False),
    Column("title", String(300)),
    Column("developer", String(300)),
    Column("genre", String(100)),
    Column("installs_label", String(50)),               # e.g. "100,000,000+" (public bucket)
    Column("min_installs", Integer),
    Column("score", Float),                              # store average rating
    Column("ratings_count", Integer),
    Column("reviews_count", Integer),
    Column("histogram", JSON),                           # [n1, n2, n3, n4, n5]
    Column("version", String(100)),
    Column("updated", DateTime(timezone=True)),
    Column("released", String(50)),
    Column("developer_website", String(300)),
    Column("raw", JSON),
)

reviews = Table(
    "reviews", metadata,
    Column("review_id", String(200), primary_key=True),  # "play:<id>" / "apple:<id>"
    Column("app_key", String(64), nullable=False, index=True),
    Column("store", String(8), nullable=False),
    Column("rating", Integer, nullable=False),
    Column("title", Text),                               # App Store only
    Column("text", Text),
    Column("thumbs_up", Integer),
    Column("app_version", String(100), index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("reply_text", Text),
    Column("replied_at", DateTime(timezone=True)),
    Column("author_hash", String(24)),                   # pseudonymous; real names are never stored
    Column("country", String(8)),
    Column("lang_requested", String(8)),
    Column("fetched_at", DateTime(timezone=True), nullable=False),
)

collection_state = Table(
    "collection_state", metadata,
    Column("app_key", String(64), primary_key=True),
    Column("store", String(8), primary_key=True),
    Column("backfill_token", Text),        # Google Play continuation token for resuming deep history
    Column("exhausted", Boolean, default=False),
    Column("newest_at", DateTime(timezone=True)),
    Column("oldest_at", DateTime(timezone=True)),
    Column("total", Integer, default=0),
    Column("updated_at", DateTime(timezone=True)),
)

collection_runs = Table(
    "collection_runs", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("store", String(8), nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True)),
    Column("pages", Integer, default=0),
    Column("fetched", Integer, default=0),
    Column("inserted", Integer, default=0),
    Column("retries", Integer, default=0),
    Column("status", String(20)),          # ok | partial | failed
    Column("message", Text),
)

# ---------------------------------------------------------------- Phase 2
clean_reviews = Table(
    "clean_reviews", metadata,
    Column("review_id", String(200), primary_key=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("text_clean", Text),            # PII masked, whitespace/emoji normalised; shown to users
    Column("text_norm", Text),             # lowercased, elongations squeezed; used for dedupe/keywords
    Column("lang", String(16), index=True),    # en, hi, ta, ... | hinglish | und
    Column("script", String(16)),          # latin, devanagari, tamil, ...
    Column("lang_confidence", Float),
    Column("word_count", Integer),
    Column("emoji_count", Integer),
    Column("pii_masked", Boolean),
    Column("is_duplicate", Boolean),
    Column("duplicate_of", String(200)),
    Column("dup_kind", String(16)),        # exact | same_author | template
    Column("is_spam", Boolean),
    Column("spam_reason", String(64)),
    Column("is_low_info", Boolean),        # "good", "nice app", "👍" → useless for finding problems
    Column("rating_text_mismatch", Boolean),
    Column("keep", Boolean, index=True),   # usable for problem analysis
    Column("cleaned_at", DateTime(timezone=True)),
)

translations = Table(
    "translations", metadata,
    Column("text_hash", String(40), primary_key=True),
    Column("target_lang", String(8), primary_key=True),
    Column("source_lang", String(16)),
    Column("translation", Text),
    Column("provider", String(64)),
    Column("created_at", DateTime(timezone=True)),
)

# ---------------------------------------------------------------- Phase 3
understanding_runs = Table(
    "understanding_runs", metadata,
    Column("run_id", String(64), primary_key=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("snapshot_id", String(64)),
    Column("params", JSON),
    Column("metrics", JSON),
    Column("status", String(20)),
)

issues = Table(
    "issues", metadata,
    Column("run_id", String(64), primary_key=True),
    Column("issue_id", Integer, primary_key=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("title", String(200)),
    Column("symptom", Text),
    Column("problem", Text),
    Column("user_need", Text),
    Column("category", String(40)),
    Column("size", Integer),
    Column("share", Float),
    Column("avg_rating", Float),
    Column("keywords", JSON),
    Column("representative_ids", JSON),
    Column("lang_mix", JSON),
    Column("first_seen", DateTime(timezone=True)),
    Column("last_seen", DateTime(timezone=True)),
    Column("top_versions", JSON),
    Column("coherence", Float),            # judged purity 0..1
    Column("root_cause_id", Integer),
    Column("label_source", String(32)),    # llm | keywords
    Column("extra", JSON),
)

issue_assignments = Table(
    "issue_assignments", metadata,
    Column("run_id", String(64), primary_key=True),
    Column("review_id", String(200), primary_key=True),
    Column("issue_id", Integer, nullable=False),   # -1 = unassigned
    Column("similarity", Float),
    Column("how", String(16)),                     # cluster | nearest | none
)

root_causes = Table(
    "root_causes", metadata,
    Column("run_id", String(64), primary_key=True),
    Column("root_cause_id", Integer, primary_key=True),
    Column("app_key", String(64), nullable=False),
    Column("title", String(200)),
    Column("explanation", Text),
    Column("member_issue_ids", JSON),
    Column("evidence", JSON),
    Column("confidence", Float),
    Column("status", String(20)),          # supported | hypothesis
)


# ---------------------------------------------------------------- Phase 4: evidence
evidence_runs = Table(
    "evidence_runs", metadata,
    Column("evidence_id", String(80), primary_key=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("run_id", String(64), nullable=False),          # the understanding run it explains
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("as_of", DateTime(timezone=True)),
    Column("recipe_hash", String(16)),
    Column("summary", JSON),
    Column("status", String(20)),
)

issue_evidence = Table(
    "issue_evidence", metadata,
    Column("evidence_id", String(80), primary_key=True),
    Column("issue_id", Integer, primary_key=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("title", String(200)),
    Column("priority", Float),
    Column("tier", String(4)),
    Column("share_recent", Float),
    Column("trend", JSON),
    Column("change_points", JSON),
    Column("versions", JSON),
    Column("impact", JSON),
    Column("alert", JSON),
    Column("claims", JSON),
    Column("series", JSON),
)

# ---------------------------------------------------------------- Phase 5: backtest
backtest_runs = Table(
    "backtest_runs", metadata,
    Column("backtest_id", String(80), primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("split", String(16)),                           # dev | holdout | custom
    Column("recipe_hash", String(16), index=True),
    Column("apps", JSON),
    Column("harness", JSON),
    Column("pus", Float),
    Column("ci_low", Float),
    Column("ci_high", Float),
    Column("components", JSON),
    Column("per_app", JSON),
    Column("units", JSON),
    Column("seconds", Float),
)

# ---------------------------------------------------------------- Phase 6: self-improving loop
research_experiments = Table(
    "research_experiments", metadata,
    Column("exp_id", Integer, primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("parent_id", Integer),
    Column("recipe_hash", String(16)),
    Column("recipe", JSON),
    Column("changes", JSON),
    Column("description", Text),
    Column("proposer", String(32)),
    Column("status", String(16)),                          # baseline | keep | discard | invalid | crash
    Column("pus", Float),
    Column("ci_low", Float),
    Column("ci_high", Float),
    Column("delta", Float),
    Column("p_improve", Float),
    Column("components", JSON),
    Column("seconds", Float),
    Column("backtest_id", String(80)),
)

# ---------------------------------------------------------------- Phase 7: background jobs (API)
jobs = Table(
    "jobs", metadata,
    Column("job_id", String(40), primary_key=True),
    Column("kind", String(32), nullable=False),
    Column("params", JSON),
    Column("status", String(16), nullable=False, index=True),   # queued | running | done | failed
    Column("progress", Float),
    Column("message", Text),
    Column("log", JSON),
    Column("result", JSON),
    Column("error", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
)


# ---------------------------------------------------------------- workspace: people & access
users = Table(
    "users", metadata,
    Column("user_id", Integer, primary_key=True, autoincrement=True),
    Column("email", String(200), nullable=False, unique=True),
    Column("name", String(120), nullable=False),
    Column("password_hash", String(300), nullable=False),
    Column("role", String(16), nullable=False),              # owner | editor | viewer
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("last_seen_at", DateTime(timezone=True)),
)

invites = Table(
    "invites", metadata,
    Column("code", String(40), primary_key=True),
    Column("role", String(16), nullable=False),
    Column("created_by", Integer),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("used_by", Integer),
    Column("used_at", DateTime(timezone=True)),
)

kv = Table(
    "kv", metadata,
    Column("key", String(80), primary_key=True),
    Column("value", JSON),
)

activity = Table(
    "activity", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("user_id", Integer),
    Column("app_key", String(64), index=True),
    Column("kind", String(32), nullable=False),
    Column("message", Text, nullable=False),
    Column("ref", JSON),
)

# ---------------------------------------------------------------- evidence inspector: human labels
custom_issues = Table(
    "custom_issues", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("name", String(200), nullable=False),
    Column("description", Text),
    Column("created_by", Integer),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

issue_names = Table(
    "issue_names", metadata,
    Column("run_id", String(64), primary_key=True),
    Column("issue_id", Integer, primary_key=True),
    Column("app_key", String(64), nullable=False),
    Column("name", String(200), nullable=False),
    Column("user_id", Integer),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

review_labels = Table(
    "review_labels", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("run_id", String(64), nullable=False, index=True),
    Column("review_id", String(200), nullable=False, index=True),
    Column("issue_id", Integer, nullable=False),            # the model's assignment when the human looked
    Column("action", String(12), nullable=False),           # confirm | move | reject
    Column("target_issue_id", Integer),
    Column("target_custom_id", Integer),
    Column("note", Text),
    Column("user_id", Integer),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# ---------------------------------------------------------------- investigation: hypotheses, challenges, decisions, reports
hypotheses = Table(
    "hypotheses", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("text", Text, nullable=False),
    Column("spec", JSON, nullable=False),
    Column("result", JSON),
    Column("verdict", String(24)),
    Column("run_id", String(64)),
    Column("parser", String(16)),
    Column("user_id", Integer),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

challenges = Table(
    "challenges", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("issue_id", Integer, nullable=False),
    Column("run_id", String(64)),
    Column("alternative", Text, nullable=False),
    Column("result", JSON),
    Column("verdict", String(32)),
    Column("user_id", Integer),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

decisions = Table(
    "decisions", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("run_id", String(64)),
    Column("issue_id", Integer),
    Column("issue_title", String(200)),
    Column("issue_signature", JSON),                        # keywords + centroid, to find the issue again in later runs
    Column("evidence", JSON),                               # claims + numbers frozen at decision time
    Column("priority", Float),
    Column("tier", String(4)),
    Column("decision", Text, nullable=False),
    Column("rationale", Text),
    Column("intervention", Text),
    Column("expected_outcome", Text),
    Column("expected_direction", String(8)),                # down | up | none
    Column("status", String(16), nullable=False),           # proposed | in_progress | shipped | abandoned
    Column("owner", String(120)),
    Column("decided_at", DateTime(timezone=True), nullable=False),
    Column("review_after", DateTime(timezone=True)),
    Column("created_by", Integer),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

decision_notes = Table(
    "decision_notes", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("decision_id", Integer, nullable=False, index=True),
    Column("kind", String(16), nullable=False),             # follow_up | outcome | check
    Column("text", Text, nullable=False),
    Column("data", JSON),
    Column("user_id", Integer),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

reports = Table(
    "reports", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("app_key", String(64), nullable=False, index=True),
    Column("title", String(200), nullable=False),
    Column("sections", JSON, nullable=False),               # [{"key": "...", "note": "..."}] in display order
    Column("created_by", Integer),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)


# ---------------------------------------------------------------- engine helpers
_engines: dict[str, Engine] = {}


def get_engine(url: str | None = None) -> Engine:
    url = url or get_settings().database_url
    if url not in _engines:
        kwargs: dict[str, Any] = {"future": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False, "timeout": 60}
        engine = create_engine(url, **kwargs)
        if url.startswith("sqlite"):
            @event.listens_for(engine, "connect")
            def _sqlite_pragmas(dbapi_conn, _):  # pragma: no cover - trivial
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA synchronous=NORMAL")
                cur.execute("PRAGMA cache_size=-65536")      # 64 MB page cache per connection
                cur.execute("PRAGMA temp_store=MEMORY")
                cur.execute("PRAGMA mmap_size=268435456")    # 256 MB memory-mapped reads
                cur.close()
        _engines[url] = engine
    return _engines[url]


def init_db(url: str | None = None) -> Engine:
    """Create missing tables (and extra indexes) once per process per database."""
    engine = get_engine(url)
    if not getattr(engine, "_basis_ready", False):
        metadata.create_all(engine)
        engine._basis_ready = True
        try:
            from .maintenance import ensure_indexes
            if url is None:
                ensure_indexes()
        except Exception:  # pragma: no cover - indexes are an optimisation only
            pass
    return engine


@contextmanager
def connect(url: str | None = None) -> Iterator[Any]:
    engine = init_db(url)
    with engine.begin() as conn:
        yield conn


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: Any) -> datetime | None:
    """Normalise datetimes (SQLite returns naive values) to timezone-aware UTC."""
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def upsert(conn, table: Table, rows: Sequence[dict], key_cols: Iterable[str], update: bool = True) -> int:
    """Insert rows; on primary-key conflict update (or skip). Returns number of NEW rows."""
    if not rows:
        return 0
    key_cols = list(key_cols)
    dialect = conn.engine.dialect.name
    if dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert as dialect_insert
    elif dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as dialect_insert
    else:  # pragma: no cover
        raise NotImplementedError(dialect)

    # count genuinely new keys first (cheap and portable)
    existing = set()
    if len(key_cols) == 1:
        col = table.c[key_cols[0]]
        keys = [r[key_cols[0]] for r in rows]
        for i in range(0, len(keys), 900):
            chunk = keys[i:i + 900]
            existing.update(v for (v,) in conn.execute(select(col).where(col.in_(chunk))))
        new_count = sum(1 for r in rows if r[key_cols[0]] not in existing)
    else:
        new_count = -1  # not tracked for composite keys

    for i in range(0, len(rows), 500):
        chunk = rows[i:i + 500]
        stmt = dialect_insert(table).values(chunk)
        if update:
            update_cols = {c.name: stmt.excluded[c.name] for c in table.columns if c.name not in key_cols and c.name in chunk[0]}
            stmt = stmt.on_conflict_do_update(index_elements=key_cols, set_=update_cols) if update_cols else stmt.on_conflict_do_nothing(index_elements=key_cols)
        else:
            stmt = stmt.on_conflict_do_nothing(index_elements=key_cols)
        conn.execute(stmt)
    return new_count
