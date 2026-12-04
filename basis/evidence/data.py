"""Load one app's reviews + issue labels into a single frame, and turn it into weekly time series.

The frame has ALL reviews of the app (needed for ratings and denominators); complaints carry the issue
they were assigned to (-1 = complaint not in any issue, -2 = not a complaint).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select

from .. import db

NOT_COMPLAINT = -2
UNASSIGNED = -1


def week_start(ts: pd.Series | pd.DatetimeIndex) -> pd.Series:
    """Monday 00:00 UTC of each timestamp's ISO week."""
    s = pd.to_datetime(ts, utc=True)
    if isinstance(s, pd.DatetimeIndex):
        s = s.to_series(index=None)
    days = s.dt.normalize() - pd.to_timedelta(s.dt.weekday, unit="D")
    return days


def latest_run_id(app_key: str) -> str | None:
    with db.connect() as conn:
        row = conn.execute(select(db.understanding_runs.c.run_id).where(db.understanding_runs.c.app_key == app_key)
                           .where(db.understanding_runs.c.status == "ok")
                           .order_by(db.understanding_runs.c.created_at.desc()).limit(1)).first()
    return row.run_id if row else None


def load_reviews(app_key: str) -> pd.DataFrame:
    """Every review of the app (any rating, any cleaning outcome) + its cleaned text where available."""
    r, c = db.reviews.c, db.clean_reviews.c
    with db.connect() as conn:
        df = pd.read_sql(select(r.review_id, r.store, r.rating, r.created_at, r.app_version, r.thumbs_up,
                                c.text_clean, c.text_norm, c.lang, c.keep)
                         .select_from(db.reviews.outerjoin(db.clean_reviews, c.review_id == r.review_id))
                         .where(r.app_key == app_key), conn)
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True, format="mixed")
    df["rating"] = unrated_to_nan(df["rating"])
    return df


def unrated_to_nan(rating: pd.Series) -> pd.Series:
    """Sources without stars (GitHub issues, unrated CSV rows) store rating 0 → NaN in analysis."""
    r = pd.to_numeric(rating, errors="coerce").astype(float)
    return r.where(r > 0)


def load_frame(app_key: str, run_id: str | None = None) -> tuple[pd.DataFrame, dict[int, dict[str, Any]], str]:
    """(frame, issue metadata, run_id) for the latest (or given) understanding run."""
    run_id = run_id or latest_run_id(app_key)
    if not run_id:
        raise ValueError(f"No understanding run for '{app_key}'. Run: python -m basis understand --app {app_key}")
    df = load_reviews(app_key)
    with db.connect() as conn:
        a = pd.read_sql(select(db.issue_assignments.c.review_id, db.issue_assignments.c.issue_id,
                               db.issue_assignments.c.similarity)
                        .where(db.issue_assignments.c.run_id == run_id), conn)
        rows = conn.execute(select(db.issues).where(db.issues.c.run_id == run_id)).mappings().all()
    df = df.merge(a, on="review_id", how="left")
    df["issue_id"] = df["issue_id"].fillna(NOT_COMPLAINT).astype(int)
    df["is_complaint"] = df["issue_id"] != NOT_COMPLAINT
    meta = {int(r["issue_id"]): issue_meta_from_row(dict(r)) for r in rows}
    return prepare(df), meta, run_id


def issue_meta_from_row(r: dict) -> dict[str, Any]:
    extra = r.get("extra") or {}
    title = r.get("title") or ""
    return {"issue_id": int(r["issue_id"]), "title": title, "category": r.get("category") or "other",
            "symptom": r.get("symptom"), "problem": r.get("problem"), "user_need": r.get("user_need"),
            "keywords": r.get("keywords") or [], "size": int(r.get("size") or 0), "avg_rating": r.get("avg_rating"),
            "coherence": r.get("coherence"), "representative_ids": r.get("representative_ids") or [],
            "root_cause_id": r.get("root_cause_id"), "label_source": r.get("label_source"),
            "single_issue": extra.get("single_issue", True), "helpful_votes": extra.get("helpful_votes", 0),
            "general": title.startswith("General dissatisfaction") or (r.get("category") == "general")}


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True)
    df["week"] = week_start(df["created_at"])
    if "is_complaint" not in df:
        df["is_complaint"] = df["issue_id"] != NOT_COMPLAINT
    return df.sort_values("created_at").reset_index(drop=True)


@dataclass
class Panel:
    weeks: pd.DatetimeIndex
    total: np.ndarray                      # all reviews per week
    complaints: np.ndarray                 # complaints per week
    rating_mean: np.ndarray
    counts: dict[int, np.ndarray] = field(default_factory=dict)   # issue → complaints per week
    ratings: dict[int, np.ndarray] = field(default_factory=dict)  # issue → mean rating per week (nan if none)

    @property
    def m(self) -> int:
        return len(self.weeks)

    def share(self, i: int) -> np.ndarray:
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(self.complaints > 0, self.counts[i] / np.maximum(self.complaints, 1), 0.0)

    def head(self, m: int) -> "Panel":
        """The first m weeks only (used by forecasting to look at history as of an earlier week)."""
        return Panel(self.weeks[:m], self.total[:m], self.complaints[:m], self.rating_mean[:m],
                     {i: v[:m] for i, v in self.counts.items()}, {i: v[:m] for i, v in self.ratings.items()})


def build_panel(frame: pd.DataFrame, issue_ids, as_of: pd.Timestamp | None = None) -> Panel:
    """Weekly series from the first FULL week to the last COMPLETE week before `as_of`.

    The first collected week is partial (collection started mid-week) and the current week isn't over,
    so both would show fake dips; they are dropped."""
    if frame.empty:
        return Panel(pd.DatetimeIndex([]), np.zeros(0), np.zeros(0), np.zeros(0))
    as_of = pd.Timestamp(as_of) if as_of is not None else frame.created_at.max() + pd.Timedelta(seconds=1)
    if as_of.tzinfo is None:
        as_of = as_of.tz_localize("UTC")
    f = frame[frame.created_at < as_of]
    if f.empty:
        return Panel(pd.DatetimeIndex([]), np.zeros(0), np.zeros(0), np.zeros(0))
    first = f.week.min() + pd.Timedelta(days=7)
    last = week_start(pd.Series([as_of])).iloc[0]
    if last + pd.Timedelta(days=7) > as_of:          # as_of is inside this week → it's incomplete
        last = last - pd.Timedelta(days=7)
    if last < first:
        return Panel(pd.DatetimeIndex([]), np.zeros(0), np.zeros(0), np.zeros(0))
    weeks = pd.date_range(first, last, freq="7D")
    f = f[(f.week >= first) & (f.week <= last)]
    g = f.groupby("week")
    total = g.size().reindex(weeks, fill_value=0).to_numpy(float)
    comp = f[f.is_complaint].groupby("week").size().reindex(weeks, fill_value=0).to_numpy(float)
    rmean = g.rating.mean().reindex(weeks).to_numpy(float)
    counts, ratings = {}, {}
    c = f[f.issue_id >= 0]
    by = c.groupby(["issue_id", "week"])
    cnt = by.size()
    rat = by.rating.mean()
    for i in issue_ids:
        if i in cnt.index.get_level_values(0):
            counts[i] = cnt.loc[i].reindex(weeks, fill_value=0).to_numpy(float)
            ratings[i] = rat.loc[i].reindex(weeks).to_numpy(float)
        else:
            counts[i] = np.zeros(len(weeks))
            ratings[i] = np.full(len(weeks), np.nan)
    return Panel(pd.DatetimeIndex(weeks), total, comp, rmean, counts, ratings)
