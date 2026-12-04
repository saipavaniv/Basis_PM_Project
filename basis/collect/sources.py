"""Feedback sources beyond the app stores.

  github   issues (and optionally issue comments) of a public GitHub repository, via the REST API.
           Set GITHUB_TOKEN in .env for 5,000 requests/hour instead of 60.
  csv      any table of feedback a team already has (support tickets, survey answers, NPS comments,
           Intercom/Zendesk exports): CSV, TSV or JSON, with a column mapping.

Everything lands in the same `reviews` table, so cleaning, problem discovery, trends, hypotheses,
comparisons and forecasts work unchanged. Items without stars are stored with rating 0 and treated
as "unrated" (all of them are analysed as feedback; rating statistics skip them).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import pandas as pd
import requests

from .. import db

log = logging.getLogger(__name__)
Progress = Callable[[str], None]

GITHUB_API = "https://api.github.com"
_GH_LINK = re.compile(r"(?i)^(?:https?://)?(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:[/?#].*)?$")
_GH_SHORT = re.compile(r"^([\w.-]+)/([\w.-]+)$")


# --------------------------------------------------------------------------- GitHub
def parse_github(text: str) -> tuple[str, str] | None:
    """'https://github.com/vercel/next.js/issues' or 'vercel/next.js' → ('vercel', 'next.js')."""
    t = (text or "").strip()
    m = _GH_LINK.match(t) or (_GH_SHORT.match(t) if "github" not in t.lower() and " " not in t else None)
    return (m.group(1), m.group(2)) if m else None


def _gh_headers() -> dict[str, str]:
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
         "User-Agent": "Basis-feedback-research"}
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


class GitHubError(RuntimeError):
    pass


def _gh_get(path: str, params: dict | None = None, attempts: int = 4) -> requests.Response:
    delay = 2.0
    for attempt in range(1, attempts + 1):
        try:
            r = requests.get(GITHUB_API + path, headers=_gh_headers(), params=params, timeout=40)
        except requests.RequestException as exc:
            if attempt == attempts:
                raise GitHubError(f"GitHub unreachable: {exc}") from exc
            time.sleep(delay); delay *= 2
            continue
        if r.status_code == 404:
            raise GitHubError("Repository not found (or it's private). Check the link; private repos need GITHUB_TOKEN.")
        if r.status_code in (403, 429) and r.headers.get("X-RateLimit-Remaining") == "0":
            reset = int(r.headers.get("X-RateLimit-Reset", "0") or 0)
            wait = max(0, reset - int(time.time()))
            raise GitHubError(f"GitHub rate limit reached (resets in {wait // 60 + 1} min). "
                              "Add GITHUB_TOKEN to .env for 5,000 requests/hour.")
        if r.status_code >= 500 and attempt < attempts:
            time.sleep(delay); delay *= 2
            continue
        if r.status_code >= 400:
            raise GitHubError(f"GitHub HTTP {r.status_code}: {r.text[:200]}")
        return r
    raise GitHubError("unreachable")


def github_details(owner: str, repo: str) -> dict[str, Any]:
    d = _gh_get(f"/repos/{owner}/{repo}").json()
    return {"owner": d["owner"]["login"], "repo": d["name"], "full_name": d["full_name"],
            "description": d.get("description"), "stars": d.get("stargazers_count"),
            "open_issues": d.get("open_issues_count"), "language": d.get("language"),
            "icon": (d.get("owner") or {}).get("avatar_url"), "url": d.get("html_url"),
            "has_issues": d.get("has_issues", True), "pushed_at": d.get("pushed_at"),
            "authenticated": "Authorization" in _gh_headers()}


_CODE = re.compile(r"```.*?```", re.S)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
_IMG = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MDLINK = re.compile(r"\[([^\]]+)\]\((?:https?://)[^)]*\)")
_URL = re.compile(r"https?://\S+")
_TEMPLATE = re.compile(r"(?im)^\s*(#{1,6}\s.*|[-*]\s*\[[ xX]\]\s.*|\*\*[^*]{1,60}\*\*:?\s*)$")
_VERSION = re.compile(r"(?i)\b(?:version|ver\.?|release|v)\s*[:=]?\s*v?(\d+\.\d+(?:\.\d+)?)\b")


def clean_markdown(text: str | None, limit: int = 1800) -> str:
    """Issue bodies are markdown with templates, stack traces and links; keep the human description."""
    t = text or ""
    t = _HTML_COMMENT.sub(" ", t)
    t = _CODE.sub(" [code] ", t)
    t = _IMG.sub(" ", t)
    t = _MDLINK.sub(r"\1", t)
    t = _URL.sub(" ", t)
    t = _TEMPLATE.sub(" ", t)
    t = re.sub(r"`([^`]{1,80})`", r"\1", t)
    t = re.sub(r"[ \t]+", " ", re.sub(r"\n{2,}", "\n", t)).strip()
    return t[:limit]


def _version_in(*texts: str | None) -> str | None:
    for t in texts:
        m = _VERSION.search(t or "")
        if m:
            return m.group(1)
    return None


def _ts(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def collect_github(app: Any, *, max_items: int = 5000, min_history_days: int = 365, include_comments: bool = True,
                   progress: Progress = print):
    """Newest issues first, until `max_items` or the history target is reached. Re-running updates
    existing issues (edits, reactions) and adds new ones."""
    from .collector import CollectResult, _author_hash, _refresh_state
    notes = app.resolver_notes or {}
    gh = notes.get("github") or {}
    owner, repo = gh.get("owner"), gh.get("repo")
    res = CollectResult(app.app_key, "github")
    if not owner or not repo:
        res.status, res.message = "failed", "project has no GitHub repository configured"
        return res
    cutoff = datetime.now(timezone.utc) - timedelta(days=min_history_days)
    fetched_at = db.utcnow()
    page, kept = 1, 0
    try:
        while kept < max_items:
            r = _gh_get(f"/repos/{owner}/{repo}/issues", {"state": "all", "sort": "created", "direction": "desc",
                                                          "per_page": 100, "page": page})
            items = r.json()
            res.pages += 1
            if not items:
                break
            rows, oldest = [], None
            for it in items:
                oldest = _ts(it.get("created_at"))
                if "pull_request" in it:          # the issues endpoint also returns PRs
                    continue
                body = clean_markdown(it.get("body"))
                reactions = (it.get("reactions") or {}).get("total_count") or 0
                rows.append({
                    "review_id": f"github:{owner}/{repo}#{it['number']}", "app_key": app.app_key, "store": "github",
                    "rating": 0, "title": (it.get("title") or "")[:500], "text": body,
                    "thumbs_up": int(reactions) + int(it.get("comments") or 0),
                    "app_version": _version_in(it.get("title"), it.get("body")),
                    "created_at": _ts(it["created_at"]),
                    "reply_text": None, "replied_at": None,
                    "author_hash": _author_hash(app.app_key, (it.get("user") or {}).get("login")),
                    "country": None, "lang_requested": None, "fetched_at": fetched_at,
                })
            with db.connect() as conn:
                res.inserted += max(0, db.upsert(conn, db.reviews, rows, ["review_id"], update=True))
            res.fetched += len(rows)
            kept += len(rows)
            progress(f"[{app.app_key}] github: {kept} issues stored, oldest {oldest:%Y-%m-%d}" if oldest
                     else f"[{app.app_key}] github: {kept} issues stored")
            if oldest and oldest < cutoff and kept >= 200:
                break
            if 'rel="next"' not in (r.headers.get("Link") or ""):
                break
            page += 1
        if include_comments:
            res.extra["comments"] = _github_comments(app, owner, repo, max_items=max_items, cutoff=cutoff,
                                                     progress=progress)
    except GitHubError as exc:
        res.status, res.message = ("partial" if res.fetched else "failed"), str(exc)
        progress(f"[{app.app_key}] github: {exc}")
    with db.connect() as conn:
        _refresh_state(conn, app.app_key, "github")
    return res


def _github_comments(app: Any, owner: str, repo: str, *, max_items: int, cutoff: datetime, progress: Progress) -> int:
    """Issue comments ("same here on Android 14", "still broken in 2.3") are feedback too."""
    from .collector import _author_hash
    fetched_at, page, kept = db.utcnow(), 1, 0
    since = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")
    while kept < max_items:
        r = _gh_get(f"/repos/{owner}/{repo}/issues/comments", {"sort": "created", "direction": "desc",
                                                               "per_page": 100, "page": page, "since": since})
        items = r.json()
        if not items:
            break
        rows = []
        for c in items:
            if "/pull/" in (c.get("html_url") or ""):
                continue
            user = c.get("user") or {}
            if user.get("type") == "Bot":
                continue
            body = clean_markdown(c.get("body"), limit=1200)
            if len(body) < 15:
                continue
            num = (c.get("issue_url") or "").rsplit("/", 1)[-1]
            rows.append({
                "review_id": f"github:{owner}/{repo}#{num}/c{c['id']}", "app_key": app.app_key, "store": "github",
                "rating": 0, "title": None, "text": body,
                "thumbs_up": int((c.get("reactions") or {}).get("total_count") or 0),
                "app_version": _version_in(c.get("body")), "created_at": _ts(c["created_at"]),
                "reply_text": None, "replied_at": None,
                "author_hash": _author_hash(app.app_key, user.get("login")), "country": None,
                "lang_requested": None, "fetched_at": fetched_at,
            })
        with db.connect() as conn:
            db.upsert(conn, db.reviews, rows, ["review_id"], update=True)
        kept += len(rows)
        progress(f"[{app.app_key}] github: {kept} comments stored")
        if 'rel="next"' not in (r.headers.get("Link") or ""):
            break
        page += 1
    return kept


# --------------------------------------------------------------------------- CSV / JSON
TEXT_HINTS = ("text", "review", "comment", "feedback", "body", "message", "content", "description", "answer",
              "verbatim", "response")
RATING_HINTS = ("rating", "score", "stars", "star", "nps", "csat")
DATE_HINTS = ("date", "created", "time", "timestamp", "submitted", "at")
VERSION_HINTS = ("version", "app_version", "release", "build")
TITLE_HINTS = ("title", "subject", "summary", "topic")
ID_HINTS = ("id", "ticket", "review_id", "uuid")
MAX_ROWS = 200_000


def read_table(content: str, filename: str = "") -> pd.DataFrame:
    """CSV, TSV or JSON (a list of objects, or {"data": [...]}) → DataFrame of strings."""
    s = content.lstrip("﻿")
    name = filename.lower()
    if name.endswith(".json") or s.lstrip().startswith(("[", "{")):
        data = json.loads(s)
        if isinstance(data, dict):
            data = next((v for v in data.values() if isinstance(v, list)), [data])
        df = pd.json_normalize(data)
    else:
        try:
            dialect = csv.Sniffer().sniff(s[:20000], delimiters=",;\t|")
            sep = dialect.delimiter
        except csv.Error:
            sep = "\t" if name.endswith(".tsv") else ","
        df = pd.read_csv(io.StringIO(s), sep=sep, dtype=str, keep_default_na=False, on_bad_lines="skip")
    if len(df) > MAX_ROWS:
        df = df.head(MAX_ROWS)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _guess(cols: list[str], hints: tuple[str, ...]) -> str | None:
    low = {c: c.lower().replace(" ", "_") for c in cols}
    for h in hints:                                   # exact names first, then contains
        for c, l in low.items():
            if l == h:
                return c
    for h in hints:
        for c, l in low.items():
            if h in l:
                return c
    return None


def inspect_table(content: str, filename: str = "") -> dict[str, Any]:
    """Columns, a few sample rows and a suggested mapping, so the person can confirm before importing."""
    df = read_table(content, filename)
    if df.empty:
        raise ValueError("The file has no rows.")
    cols = list(df.columns)
    text_col = _guess(cols, TEXT_HINTS)
    if text_col is None:                              # fall back to the column with the longest values
        lens = {c: df[c].astype(str).str.len().mean() for c in cols}
        text_col = max(lens, key=lens.get)
    mapping = {"text": text_col, "rating": _guess(cols, RATING_HINTS), "date": _guess(cols, DATE_HINTS),
               "version": _guess(cols, VERSION_HINTS), "title": _guess(cols, TITLE_HINTS), "id": _guess(cols, ID_HINTS)}
    if mapping["title"] == mapping["text"]:
        mapping["title"] = None
    return {"columns": cols, "rows": int(len(df)), "sample": df.head(5).astype(str).to_dict("records"),
            "mapping": mapping}


def _ratings(series: pd.Series) -> tuple[pd.Series, str]:
    """Map whatever scale the file uses onto 1–5 stars (0 = no rating)."""
    x = pd.to_numeric(series.astype(str).str.extract(r"(-?\d+(?:\.\d+)?)")[0], errors="coerce")
    if x.notna().sum() == 0:
        return pd.Series(0, index=series.index), "none"
    hi = x.max()
    if hi <= 5:
        scale, y = "1–5", x
    elif hi <= 10:                                     # NPS / 0–10 → 1–5
        scale, y = "0–10", 1 + x.clip(0, 10) * 0.4
    elif hi <= 100:
        scale, y = "0–100", 1 + x.clip(0, 100) * 0.04
    else:
        return pd.Series(0, index=series.index), "unknown"
    return y.round().clip(1, 5).fillna(0).astype(int), scale


def import_table(app_key: str, content: str, filename: str, mapping: dict[str, str | None],
                 progress: Progress = print) -> dict[str, Any]:
    df = read_table(content, filename)
    text_col = mapping.get("text")
    if not text_col or text_col not in df.columns:
        raise ValueError("Choose the column that holds the feedback text.")
    for k in ("rating", "date", "version", "title", "id"):
        if mapping.get(k) and mapping[k] not in df.columns:
            raise ValueError(f"Column '{mapping[k]}' (for {k}) is not in the file.")
    text = df[text_col].astype(str).str.strip()
    keep = text.str.len() > 0
    df, text = df[keep], text[keep]
    now = db.utcnow()
    if mapping.get("date"):
        dates = pd.to_datetime(df[mapping["date"]], errors="coerce", utc=True, format="mixed")
        undated = int(dates.isna().sum())
        dates = dates.fillna(pd.Timestamp(now))
    else:
        dates, undated = pd.Series(pd.Timestamp(now), index=df.index), int(len(df))
    ratings, scale = _ratings(df[mapping["rating"]]) if mapping.get("rating") else (pd.Series(0, index=df.index), "none")
    rows = []
    for i in df.index:
        t = text[i]
        rid_src = str(df.at[i, mapping["id"]]) if mapping.get("id") else f"{t}|{dates[i].isoformat()}"
        rid = "csv:" + app_key + ":" + hashlib.sha1(rid_src.encode("utf-8", "ignore")).hexdigest()[:20]
        rows.append({
            "review_id": rid, "app_key": app_key, "store": "csv", "rating": int(ratings[i]),
            "title": (str(df.at[i, mapping["title"]])[:500] if mapping.get("title") else None),
            "text": t[:4000], "thumbs_up": None,
            "app_version": (str(df.at[i, mapping["version"]])[:100] or None) if mapping.get("version") else None,
            "created_at": dates[i].to_pydatetime(), "reply_text": None, "replied_at": None, "author_hash": None,
            "country": None, "lang_requested": None, "fetched_at": now,
        })
    new = 0
    with db.connect() as conn:
        for j in range(0, len(rows), 5000):
            new += max(0, db.upsert(conn, db.reviews, rows[j:j + 5000], ["review_id"], update=True))
            progress(f"[{app_key}] csv: {min(j + 5000, len(rows))}/{len(rows)} rows stored")
        from .collector import _refresh_state
        _refresh_state(conn, app_key, "csv")
    return {"rows": len(rows), "new": new, "rating_scale": scale, "undated": undated, "filename": filename}
