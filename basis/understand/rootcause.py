"""Group issues that probably share ONE underlying cause.

Different complaints can come from the same root cause: "payment failed", "money debited but no
order" and "refund not received" may all be one payment-gateway problem. Wording alone can't tell us
that, so we combine three independent kinds of evidence for every pair of issues:

  1. meaning    — how similar the two issues' centres are (embeddings)
  2. timing     — do they rise and fall together? Correlation of week-to-week CHANGES in their share of
                  complaints (changes, not levels, so two issues that merely both exist all year don't count)
  3. releases   — do they spike on the SAME app versions? (version lift ≥ 1.5× their normal share)

Pairs with enough evidence are shown to the LLM, which must explain a concrete shared cause or reject
the pair. Resulting groups carry their evidence and a status:
  supported  — timing or release evidence AND the LLM explains a shared cause
  hypothesis — the LLM sees a plausible shared cause but the data evidence is weak
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from ..llm import LLM, LLMError

log = logging.getLogger(__name__)

MIN_WEEKS = 8
VERSION_LIFT = 1.5
MIN_VERSION_REVIEWS = 15


@dataclass
class PairEvidence:
    a: int
    b: int
    semantic: float
    temporal: float | None
    weeks: int
    shared_spike_versions: list[str] = field(default_factory=list)

    @property
    def score(self) -> float:
        t = max(self.temporal or 0.0, 0.0)
        v = min(len(self.shared_spike_versions), 3) / 3
        return 0.45 * self.semantic + 0.35 * t + 0.20 * v


def weekly_shares(df: pd.DataFrame, issue_ids: list[int]) -> pd.DataFrame:
    """Rows = weeks, columns = issue ids, values = issue's share of ALL complaints that week."""
    d = df.copy()
    d["week"] = d.created_at.dt.tz_convert("UTC").dt.tz_localize(None).dt.to_period("W").dt.start_time
    total = d.groupby("week").size()
    counts = d[d.issue_id >= 0].groupby(["week", "issue_id"]).size().unstack(fill_value=0)
    counts = counts.reindex(columns=issue_ids, fill_value=0)
    return counts.div(total, axis=0).fillna(0.0)


def spike_versions(df: pd.DataFrame, issue_ids: list[int]) -> dict[int, list[str]]:
    """Versions where an issue's share of complaints is ≥ VERSION_LIFT × its overall share."""
    d = df[df.app_version.notna()]
    if d.empty:
        return {i: [] for i in issue_ids}
    per_version = d.groupby("app_version").size()
    big = per_version[per_version >= MIN_VERSION_REVIEWS].index
    d = d[d.app_version.isin(big)]
    out: dict[int, list[str]] = {}
    for i in issue_ids:
        overall = (df.issue_id == i).mean()
        if overall == 0 or d.empty:
            out[i] = []
            continue
        share = d.assign(hit=(d.issue_id == i)).groupby("app_version").hit.mean()
        out[i] = sorted(share[share >= VERSION_LIFT * overall].index.tolist())
    return out


def pair_evidence(df: pd.DataFrame, centroids: dict[int, np.ndarray]) -> list[PairEvidence]:
    ids = sorted(centroids)
    if len(ids) < 2:
        return []
    shares = weekly_shares(df, ids)
    changes = shares.diff().iloc[1:]
    spikes = spike_versions(df, ids)
    out = []
    for x in range(len(ids)):
        for y in range(x + 1, len(ids)):
            a, b = ids[x], ids[y]
            sem = float(centroids[a] @ centroids[b])
            temporal = None
            if len(changes) >= MIN_WEEKS and changes[a].std() > 0 and changes[b].std() > 0:
                temporal = float(np.corrcoef(changes[a], changes[b])[0, 1])
            shared = sorted(set(spikes.get(a, [])) & set(spikes.get(b, [])))
            out.append(PairEvidence(a, b, sem, temporal, len(changes), shared))
    return out


VERIFY_PROMPT = """App: {app}

Issue A: "{ta}" — {sa}
Example reviews: {ea}

Issue B: "{tb}" — {sb}
Example reviews: {eb}

Data evidence: {evidence}

Could A and B be two symptoms of ONE underlying cause (one bug, one broken system, one policy)?
Only say yes if you can name a concrete shared cause that the reviews support. Different features that
merely both annoy users are NOT one cause.
Return JSON: {{"same_root_cause": true|false, "shared_cause": "short name or empty", "explanation": "one sentence"}}"""


def _evidence_text(p: PairEvidence) -> str:
    parts = [f"meaning similarity {p.semantic:.2f}"]
    if p.temporal is not None:
        parts.append(f"week-to-week movement correlation {p.temporal:+.2f} over {p.weeks} weeks")
    if p.shared_spike_versions:
        parts.append(f"both spike on versions {', '.join(p.shared_spike_versions[:5])}")
    return "; ".join(parts)


def find_root_causes(df: pd.DataFrame, centroids: dict[int, np.ndarray], issues: dict[int, dict[str, Any]],
                     llm: LLM | None, app: str, max_pairs: int = 25) -> tuple[list[dict[str, Any]], list[dict]]:
    """Return (root_cause_groups, checked_pairs)."""
    pairs = pair_evidence(df, centroids)
    if not pairs:
        return [], []
    sems = np.array([p.semantic for p in pairs])
    sem_floor = float(np.quantile(sems, 0.6))           # only reasonably related issues are candidates
    candidates = [p for p in pairs if p.semantic >= sem_floor and
                  ((p.temporal is not None and p.temporal >= 0.35) or p.shared_spike_versions or p.semantic >= np.quantile(sems, 0.9))]
    candidates = sorted(candidates, key=lambda p: -p.score)[:max_pairs]

    checked: list[dict] = []
    links: list[tuple[int, int, dict]] = []
    for p in candidates:
        rec = {"a": p.a, "b": p.b, "semantic": round(p.semantic, 3),
               "temporal": None if p.temporal is None else round(p.temporal, 3), "weeks": p.weeks,
               "shared_spike_versions": p.shared_spike_versions[:8], "score": round(p.score, 3)}
        data_support = (p.temporal is not None and p.temporal >= 0.35) or bool(p.shared_spike_versions)
        verdict = None
        if llm is not None:
            ia, ib = issues[p.a], issues[p.b]
            try:
                verdict = llm.complete_json(VERIFY_PROMPT.format(
                    app=app, ta=ia["title"], sa=ia["symptom"], ea=" | ".join(t[:160] for t in ia["examples"][:4]),
                    tb=ib["title"], sb=ib["symptom"], eb=" | ".join(t[:160] for t in ib["examples"][:4]),
                    evidence=_evidence_text(p)), max_tokens=300)
            except LLMError as exc:
                log.warning("root-cause check failed: %s", exc)
        rec["llm"] = verdict
        rec["data_support"] = data_support
        checked.append(rec)
        if isinstance(verdict, dict) and verdict.get("same_root_cause"):
            links.append((p.a, p.b, rec))

    # union-find over accepted links
    parent = {i: i for i in centroids}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b, _ in links:
        parent[find(b)] = find(a)
    groups: dict[int, list[int]] = {}
    for i in centroids:
        groups.setdefault(find(i), []).append(i)

    out = []
    for members in groups.values():
        if len(members) < 2:
            continue
        member_links = [r for a, b, r in links if a in members and b in members]
        supported = any(r["data_support"] for r in member_links)
        causes = [r["llm"].get("shared_cause") for r in member_links if r["llm"].get("shared_cause")]
        out.append({
            "member_issue_ids": sorted(members),
            "title": causes[0] if causes else " + ".join(issues[m]["title"] for m in members[:2]),
            "explanation": " ".join(r["llm"].get("explanation", "") for r in member_links[:3]),
            "evidence": member_links,
            "status": "supported" if supported else "hypothesis",
            "confidence": round(float(np.mean([r["score"] for r in member_links])) + (0.15 if supported else 0.0), 3),
        })
    return sorted(out, key=lambda g: -g["confidence"]), checked
