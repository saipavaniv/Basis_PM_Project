"""Hypothesis testing: a sentence → an explicit, editable test spec → numbers computed here → a verdict.

    "OTP failures are the primary reason for negative reviews in the latest version"
        → kind=primary_driver, issue=#7 (OTP…), population={rating ≤ 2, version = latest}

The parser (rules, optionally helped by an LLM) only proposes the spec; the person confirms or edits it;
every number in the result is computed by this module from the review data. Re-running a saved spec on
the same analysis run gives the same result.

Kinds
  primary_driver   is this issue the largest share of the population's specific complaints?
                   exact conditional binomial test against the runner-up issue
  change           did the issue's rate go up/down between two slices (versions, time windows, languages,
                   stores)? one-sided Fisher exact test + rate ratio with 95% CI
  rating_impact    do people reporting this issue rate lower than other complainers?
                   one-sided Mann–Whitney U, rank-biserial effect size
"""
from __future__ import annotations

import copy
import re
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as sps

from ..evidence import stats
from ..evidence.versions import timeline, version_key, vkeys
from ..jsonutil import jsonable
from . import context, matching
from .reviews import cards

VERDICTS = ("supported", "partially_supported", "not_supported", "inconclusive")
KINDS = ("primary_driver", "change", "rating_impact")

LANGS = {"hindi": "hi", "hinglish": "hinglish", "english": "en", "tamil": "ta", "telugu": "te", "marathi": "mr",
         "bengali": "bn", "bangla": "bn", "kannada": "kn", "malayalam": "ml", "gujarati": "gu", "punjabi": "pa",
         "urdu": "ur", "odia": "or", "spanish": "es"}
LANG_NAMES = {v: k.capitalize() for k, v in LANGS.items()}
LANG_NAMES.update({"hinglish": "Hinglish", "en": "English", "und": "Unknown"})

_RE = {
    "primary": re.compile(r"\b(primary|main|top|biggest|leading|most common|number one|#1|dominant|major|chief)\b"),
    "rating": re.compile(r"\b((low(er)?|bad|poor|worse|worst) (rating|ratings|stars?|scores?)|drag\w*|"
                         r"hurt\w* (the )?(app )?rating|cost\w* .{0,20}stars?|rate (it )?(lower|worse|badly))\b"),
    "up": re.compile(r"\b(increas\w*|rising|rose|grew|grow\w*|spik\w*|surg\w*|jump\w*|worse|went up|more (often|common|frequent)|higher)\b"),
    "down": re.compile(r"\b(decreas\w*|fell|fall\w*|drop\w*|declin\w*|reduc\w*|fewer|less (often|common|frequent)|"
                       r"improv\w*|fixed|went down|lower)\b"),
    "neg": re.compile(r"\b(negative|bad|angry|unhappy|1[- ]?2[- ]?star|low[- ]rated)\b"),
    "onestar": re.compile(r"\b(1|one)[- ]?star\b"),
    "complaints": re.compile(r"\bcomplain\w*\b"),
    "latest": re.compile(r"\b(latest|newest|new|current|recent|last) (app )?(version|update|release|build)\b|"
                         r"\bafter (the )?(latest |recent |last )?(update|release)\b"),
    "version": re.compile(r"\bv?(\d+\.\d+(?:\.\d+)?)\b"),
    "weeks": re.compile(r"\b(last|past|previous) (\d+) (day|week|month)s?\b"),
    "month": re.compile(r"\b(this|last|past) month\b"),
    "ios": re.compile(r"\b(ios|iphone|ipad|app ?store|apple)\b"),
    "android": re.compile(r"\b(android|play ?store|google play)\b"),
}


# --------------------------------------------------------------------------- parsing
def _population_from(text: str) -> tuple[dict[str, Any], list[str]]:
    t = text.lower()
    pop: dict[str, Any] = {"rating_max": None, "rating_min": None, "versions": None, "last_weeks": None,
                           "langs": None, "stores": None}
    notes = []
    if _RE["onestar"].search(t):
        pop["rating_max"] = 1
    elif _RE["neg"].search(t):
        pop["rating_max"] = 2
    elif _RE["complaints"].search(t):
        pop["rating_max"] = 3
    vs = _RE["version"].findall(t)
    if vs:
        pop["versions"] = [version_key(v) for v in vs]
    elif _RE["latest"].search(t):
        pop["versions"] = "latest"
    m = _RE["weeks"].search(t)
    if m:
        n, unit = int(m.group(2)), m.group(3)
        pop["last_weeks"] = max(1, round(n / 7)) if unit == "day" else n * 4 if unit == "month" else n
    elif _RE["month"].search(t):
        pop["last_weeks"] = 4
    langs = [code for name, code in LANGS.items() if re.search(rf"\b{name}\b", t)]
    if langs:
        pop["langs"] = langs[:1]
        if len(langs) > 1:
            notes.append(f"compare_langs:{langs[1]}")
    if _RE["ios"].search(t):
        pop["stores"] = ["apple"]
    elif _RE["android"].search(t):
        pop["stores"] = ["play"]
    return pop, notes


def parse(app_key: str, text: str, use_llm: bool = True) -> dict[str, Any]:
    """Sentence → proposed spec + issue candidates. Nothing is computed yet."""
    text = (text or "").strip()
    if len(text) < 8:
        raise ValueError("Write the hypothesis as a full sentence, e.g. 'Login OTP failures increased in the latest version'.")
    t = text.lower()
    pop, notes = _population_from(t)
    if _RE["rating"].search(t):
        kind, direction = "rating_impact", None
    elif _RE["primary"].search(t):
        kind, direction = "primary_driver", None
    elif _RE["up"].search(t) or _RE["down"].search(t) or any(n.startswith("compare_langs") for n in notes):
        kind = "change"
        direction = "down" if (_RE["down"].search(t) and not _RE["up"].search(t)) else "up"
    else:
        kind, direction = "primary_driver", None
    parser = "rules"
    issue_text = _strip_scaffolding(t)
    llm_hint = _llm_parse(text) if use_llm else None
    if llm_hint:
        parser = "rules+llm"
        kind = llm_hint.get("kind") if llm_hint.get("kind") in KINDS else kind
        direction = llm_hint.get("direction") if llm_hint.get("direction") in ("up", "down") else direction
        if llm_hint.get("issue_phrase"):
            issue_text = str(llm_hint["issue_phrase"])
    candidates = matching.match_issues(app_key, issue_text, k=6)
    comparison = None
    if kind == "change":
        comparison = _default_comparison(pop, notes)
    spec = {"kind": kind, "direction": direction, "issue_ids": [candidates[0]["issue_id"]] if candidates else [],
            "issue_query": issue_text, "population": pop, "comparison": comparison, "min_effect": 1.2}
    warnings = []
    ground = matching.grounding(app_key, issue_text, candidates[0]["issue_id"] if candidates else None) \
        if issue_text.strip() else None
    if ground and ground["strength"] == "none":
        warnings.append(f"Very few complaints talk about this ({ground['mentions']} mention "
                        f"{', '.join(repr(w) for w in ground['words'][:3]) or 'these words'}). The closest problem is "
                        "only a loose match, so a test would be about that problem, not your exact wording.")
    elif ground and ground["strength"] == "weak":
        warnings.append("Only a loose match: check that the selected problem is what you mean.")
    if not candidates:
        warnings.append("No issue matched the wording — pick one from the list.")
    elif len(candidates) > 1 and candidates[0]["score"] - candidates[1]["score"] < 0.05:
        warnings.append("Two issues match almost equally — check the issue selection.")
    if kind == "change" and comparison is None:
        warnings.append("Say what to compare against (a version, time window, language or store).")
    return jsonable({"text": text, "spec": spec, "candidates": candidates, "parser": parser, "warnings": warnings,
                     "grounding": ground,
                     "describe": describe(app_key, spec)})


def _strip_scaffolding(t: str) -> str:
    for key in ("primary", "rating", "up", "down", "neg", "onestar", "complaints", "latest", "version", "weeks",
                "month", "ios", "android"):
        t = _RE[key].sub(" ", t)
    for name in LANGS:
        t = re.sub(rf"\b{name}\b", " ", t)
    return " ".join(matching.tokens(t)) or t


def _default_comparison(pop: dict, notes: list[str]) -> dict | None:
    for n in notes:
        if n.startswith("compare_langs:"):
            return {**_empty_pop(), "rating_max": pop["rating_max"], "langs": [n.split(":", 1)[1]]}
    if pop.get("versions") == "latest":
        return {**_empty_pop(), "rating_max": pop["rating_max"], "versions": "previous"}
    if pop.get("versions"):
        return {**_empty_pop(), "rating_max": pop["rating_max"], "versions": "previous"}
    if pop.get("last_weeks"):
        return {**_empty_pop(), "rating_max": pop["rating_max"], "window_before": pop["last_weeks"]}
    if pop.get("langs"):
        return {**_empty_pop(), "rating_max": pop["rating_max"], "langs_not": pop["langs"]}
    if pop.get("stores"):
        return {**_empty_pop(), "rating_max": pop["rating_max"], "stores": ["play" if pop["stores"] == ["apple"] else "apple"]}
    return None


def _empty_pop() -> dict[str, Any]:
    return {"rating_max": None, "rating_min": None, "versions": None, "last_weeks": None, "langs": None, "stores": None}


LLM_PROMPT = """Extract the structure of this product hypothesis. Return JSON only:
{{"issue_phrase": "<the user problem it is about, in a few words>",
  "kind": "primary_driver" | "change" | "rating_impact",
  "direction": "up" | "down" | null}}
primary_driver = claims the problem is the main/biggest reason; change = claims it increased/decreased or differs
between groups; rating_impact = claims it lowers ratings.
Hypothesis: {text}"""


def _llm_parse(text: str) -> dict | None:
    from ..llm import LLMError, get_llm
    try:
        llm = get_llm("auto")
        if llm is None:
            return None
        out = llm.complete_json(LLM_PROMPT.format(text=text), max_tokens=200)
        return out if isinstance(out, dict) else None
    except LLMError:
        return None


# --------------------------------------------------------------------------- populations
def _prepared(app_key: str) -> tuple[pd.DataFrame, dict, str, list[dict]]:
    f, meta, run_id = context.frame(app_key)
    if "vkey" not in f:
        f["vkey"] = vkeys(f)
    tl = timeline(f, min_reviews=30).to_dict("records")
    return f, meta, run_id, tl


def _resolve_versions(spec_versions: Any, tl: list[dict]) -> list[str] | None:
    if spec_versions is None:
        return None
    by_store: dict[str, list[str]] = {}
    for r in tl:                                   # tl is sorted by release date
        by_store.setdefault(r.get("store") or "play", []).append(r["version"])
    if spec_versions == "latest":                  # the newest release on each store
        return [vs[-1] for vs in by_store.values() if vs]
    if spec_versions == "previous":                # the two releases before it, same store
        return [v for vs in by_store.values() for v in vs[-3:-1]]
    known = {r["version"] for r in tl}
    out = []
    for v in spec_versions:
        k = version_key(v)
        out.append(k)
        if k and not k.startswith("ios-") and k not in known and f"ios-{k}" in known:
            out[-1] = f"ios-{k}"                   # "27.8.1" typed by a PM → the App Store release
    return out


def select_slice(f: pd.DataFrame, pop: dict[str, Any], tl: list[dict], anchor: dict | None = None) -> tuple[pd.Series, dict]:
    """Boolean mask over the frame + a resolved, human-readable description of the slice."""
    m = pd.Series(True, index=f.index)
    end = f.created_at.max()
    desc: dict[str, Any] = {}
    if pop.get("rating_max"):
        m &= f.rating <= pop["rating_max"]
    if pop.get("rating_min"):
        m &= f.rating >= pop["rating_min"]
    vs = _resolve_versions(pop.get("versions"), tl)
    if vs is not None:
        m &= f.vkey.isin(vs)
        desc["versions"] = vs
    if pop.get("last_weeks"):
        start = end - pd.Timedelta(weeks=pop["last_weeks"])
        m &= f.created_at > start
        desc["window"] = [start.isoformat(), end.isoformat()]
    if pop.get("window_before"):
        w = pop["window_before"]
        hi = end - pd.Timedelta(weeks=w)
        lo = hi - pd.Timedelta(weeks=w)
        m &= (f.created_at > lo) & (f.created_at <= hi)
        desc["window"] = [lo.isoformat(), hi.isoformat()]
    if pop.get("since"):
        m &= f.created_at >= pd.Timestamp(pop["since"], tz="UTC")
    if pop.get("until"):
        m &= f.created_at < pd.Timestamp(pop["until"], tz="UTC")
    if pop.get("langs"):
        m &= f.lang.isin(pop["langs"])
    if pop.get("langs_not"):
        m &= ~f.lang.isin(pop["langs_not"])
    if pop.get("stores"):
        m &= f.store.isin(pop["stores"])
    if m.any():
        desc["from"], desc["to"] = f.created_at[m].min().isoformat(), f.created_at[m].max().isoformat()
    desc["reviews"] = int(m.sum())
    desc["text"] = population_text(pop, vs)
    return m, desc


def population_text(pop: dict, versions: list[str] | None = None) -> str:
    parts = []
    rmax, rmin = pop.get("rating_max"), pop.get("rating_min")
    if rmax == 1:
        parts.append("1★ reviews")
    elif rmax == 2:
        parts.append("negative reviews (1–2★)")
    elif rmax == 3:
        parts.append("complaints (1–3★)")
    elif rmin:
        parts.append(f"reviews rated {rmin}★ or more")
    else:
        parts.append("all reviews")
    v = pop.get("versions")
    if v == "latest":
        parts.append(f"on the latest version{f' ({versions[0]})' if versions else ''}")
    elif v == "previous":
        joined = ", ".join(versions or [])
        parts.append(f"on the previous versions ({joined})" if joined else "on the previous versions")
    elif v:
        parts.append(f"on version {', '.join(versions or v)}")
    if pop.get("last_weeks"):
        parts.append(f"in the last {pop['last_weeks']} weeks")
    if pop.get("window_before"):
        parts.append(f"in the {pop['window_before']} weeks before that")
    if pop.get("since") or pop.get("until"):
        parts.append(f"between {pop.get('since') or 'the start'} and {pop.get('until') or 'now'}")
    if pop.get("langs"):
        parts.append("in " + ", ".join(LANG_NAMES.get(l, l) for l in pop["langs"]))
    if pop.get("langs_not"):
        parts.append("in other languages than " + ", ".join(LANG_NAMES.get(l, l) for l in pop["langs_not"]))
    if pop.get("stores"):
        parts.append("on " + " and ".join({"play": "Google Play", "apple": "the App Store"}[s] for s in pop["stores"]))
    return " ".join(parts)


def describe(app_key: str, spec: dict[str, Any]) -> str:
    names = context.titles(app_key)
    issue = " + ".join(f"#{i} {names.get(i, '?')}" for i in spec.get("issue_ids") or []) or "(no issue selected)"
    pop = population_text(spec["population"])
    if spec["kind"] == "primary_driver":
        return f"Is {issue} the largest problem among {pop}?"
    if spec["kind"] == "rating_impact":
        return f"Do people reporting {issue} rate lower than other complainers, among {pop}?"
    comp = population_text(spec["comparison"]) if spec.get("comparison") else "(nothing to compare against)"
    word = "higher" if spec.get("direction") != "down" else "lower"
    return f"Is {issue} {word} among {pop} than among {comp}?"


# --------------------------------------------------------------------------- running
def run(app_key: str, spec: dict[str, Any]) -> dict[str, Any]:
    spec = validate_spec(spec)
    f, meta, run_id, tl = _prepared(app_key)
    unknown = [i for i in spec["issue_ids"] if i not in meta]
    if unknown:
        raise ValueError(f"Issue(s) {unknown} don't exist in the current analysis.")
    target = set(spec["issue_ids"])
    m_pop, d_pop = select_slice(f, spec["population"], tl)
    fn = {"primary_driver": _primary, "change": _change, "rating_impact": _rating}[spec["kind"]]
    res = fn(app_key, f, meta, target, m_pop, d_pop, spec, tl)
    res["limitations"] = _limitations(app_key, f, m_pop, spec, res) + res.get("limitations", [])
    # Is the hypothesis' wording really about the selected problem? (the test itself only sees the problem)
    q = (spec.get("issue_query") or "").strip()
    if q and len(target) == 1:
        g = matching.grounding(app_key, q, next(iter(target)))
        res["grounding"] = g
        if g["strength"] == "none":
            res["limitations"].insert(0, f"Your wording barely appears in complaints ({g['mentions']} of "
                                          f"{g['complaints']:,} mention it) and the selected problem is only a loose "
                                          "match, so this verdict is about the selected problem, not your exact claim.")
            if res.get("verdict") in ("supported", "partially_supported"):
                res["verdict_before_grounding"] = res["verdict"]
                res["verdict"] = "inconclusive"
                res["headline"] = ("Customers rarely describe it this way. " + (res.get("headline") or "")).strip()
    res.update({"spec": spec, "question": describe(app_key, spec), "population": d_pop, "run_id": run_id,
                "data_as_of": f.created_at.max().isoformat()})
    return jsonable(res)


def validate_spec(spec: dict[str, Any]) -> dict[str, Any]:
    s = copy.deepcopy(spec)
    if s.get("kind") not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    ids = [int(i) for i in (s.get("issue_ids") or [])]
    if not ids:
        raise ValueError("Select the issue the hypothesis is about.")
    s["issue_ids"] = ids
    s["population"] = {**_empty_pop(), **(s.get("population") or {})}
    if s["kind"] == "change":
        if not s.get("comparison"):
            raise ValueError("A change hypothesis needs a comparison group (version, time window, language or store).")
        s["comparison"] = {**_empty_pop(), **s["comparison"]}
        s["direction"] = s.get("direction") if s.get("direction") in ("up", "down") else "up"
    s["min_effect"] = float(s.get("min_effect") or 1.2)
    return s


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def _primary(app_key, f, meta, target, m_pop, d_pop, spec, tl):
    names = context.titles(app_key)
    P = f[m_pop]
    n = len(P)
    specific = P[P.issue_id >= 0]
    counts = specific.issue_id.value_counts()
    k = int(counts[counts.index.isin(target)].sum())
    others = counts[~counts.index.isin(target)]
    runner_id = int(others.index[0]) if len(others) else None
    k2 = int(others.iloc[0]) if len(others) else 0
    rank = 1 + int((others > k).sum())
    n_spec = len(specific)
    p = float(sps.binomtest(k, k + k2, 0.5, alternative="greater").pvalue) if k + k2 > 0 else 1.0
    lo, hi = stats.wilson(k, n)
    lo_s, hi_s = stats.wilson(k, n_spec)
    if n_spec < 30 or k + k2 < 10:
        verdict = "inconclusive"
    elif rank == 1 and p < 0.05:
        verdict = "supported"
    elif rank <= 3:
        verdict = "partially_supported"
    else:
        verdict = "not_supported"
    share_spec = k / n_spec if n_spec else 0.0
    head = {
        "supported": f"Yes — it is the largest specific problem: {_pct(share_spec)} of problem-describing reviews in scope, "
                     f"significantly ahead of the runner-up.",
        "partially_supported": f"Partly — it ranks #{rank} with {_pct(share_spec)} of problem-describing reviews"
                               + (", but is not significantly ahead of the runner-up." if rank == 1 else "."),
        "not_supported": f"No — it ranks #{rank} with {_pct(share_spec)}; other problems are larger.",
        "inconclusive": "Not enough reviews in this scope to say.",
    }[verdict]
    breakdown = [{"issue_id": int(i), "title": names.get(int(i)), "count": int(c), "share_of_specific": c / n_spec,
                  "share_of_scope": c / n, "is_target": int(i) in target, "rank": r + 1}
                 for r, (i, c) in enumerate(counts.items()) if r < 8 or int(i) in target]
    return {
        "verdict": verdict, "headline": head,
        "stats": [
            {"label": "Reviews in scope", "value": n, "detail": "all reviews matching the population"},
            {"label": "Describe a specific problem", "value": n_spec,
             "detail": f"{_pct(n_spec / n if n else 0)} — the rest are vague (\"worst app\") or unassigned"},
            {"label": "About this issue", "value": k, "fraction": [k, n_spec],
             "detail": f"{_pct(share_spec)} of specific (95% CI {_pct(lo_s)}–{_pct(hi_s)}); {_pct(k / n if n else 0)} of all in scope"},
            {"label": "Rank among issues", "value": rank, "detail": f"of {len(counts)} issues present"},
            {"label": "Runner-up", "value": k2, "detail": f"#{runner_id} {names.get(runner_id, '')}" if runner_id is not None else "none"},
        ],
        "test": {"name": "Exact conditional binomial test (this issue vs runner-up)", "p_value": p,
                 "statistic": f"{k} vs {k2}"},
        "breakdown": breakdown,
        "supporting": _examples(app_key, P, target, 6),
        "contradicting": _examples(app_key, P, {runner_id}, 4) if runner_id is not None else [],
        "contradicting_label": f"Reviews about the runner-up: #{runner_id} {names.get(runner_id, '')}" if runner_id is not None else None,
        "counts": {"k": k, "n_specific": n_spec, "n_scope": n, "runner_up": k2},
    }


def _change(app_key, f, meta, target, m_pop, d_pop, spec, tl):
    names = context.titles(app_key)
    m_cmp, d_cmp = select_slice(f, spec["comparison"], tl)
    overlap = int((m_pop & m_cmp).sum())
    A, B = f[m_pop], f[m_cmp]
    kA, nA = int(A.issue_id.isin(target).sum()), len(A)
    kB, nB = int(B.issue_id.isin(target).sum()), len(B)
    up = spec["direction"] == "up"
    p_claim = stats.fisher_greater(kA, nA, kB, nB) if up else stats.fisher_less(kA, nA, kB, nB)
    p_opp = stats.fisher_less(kA, nA, kB, nB) if up else stats.fisher_greater(kA, nA, kB, nB)
    rr, lo, hi = stats.rate_ratio(kA, nA, kB, nB)
    eff = rr if up else 1 / rr
    rA, rB = (kA / nA if nA else 0.0), (kB / nB if nB else 0.0)
    if nA < 30 or nB < 30 or kA + kB < 10:
        verdict = "inconclusive"
    elif p_claim < 0.05 and eff >= spec["min_effect"]:
        verdict = "supported"
    elif p_claim < 0.05 or (p_claim < 0.2 and eff > 1):
        verdict = "partially_supported"
    else:
        verdict = "not_supported"
    word = "higher" if up else "lower"
    head = {
        "supported": f"Yes — {_pct(rA)} vs {_pct(rB)} (×{rr:.2f}); the difference is significant and meaningful.",
        "partially_supported": f"Partly — {_pct(rA)} vs {_pct(rB)} (×{rr:.2f}); the direction matches but the "
                               f"evidence or the size of the effect is weak.",
        "not_supported": (f"No — it is significantly the opposite: {_pct(rA)} vs {_pct(rB)} (×{rr:.2f})." if p_opp < 0.05
                          else f"No — {_pct(rA)} vs {_pct(rB)} (×{rr:.2f}); no significant {word} rate."),
        "inconclusive": "Not enough reviews in one of the groups to say.",
    }[verdict]
    lims = []
    if overlap:
        lims.append(f"{overlap} reviews fall in both groups; the groups are not independent.")
    return {
        "verdict": verdict, "headline": head,
        "stats": [
            {"label": "Rate in scope", "value": rA, "fraction": [kA, nA], "detail": d_pop["text"]},
            {"label": "Rate in comparison", "value": rB, "fraction": [kB, nB], "detail": d_cmp["text"]},
            {"label": "Rate ratio", "value": rr, "detail": f"95% CI ×{lo:.2f}–×{hi:.2f}"},
            {"label": "Minimum meaningful change", "value": spec["min_effect"], "detail": "set in the spec"},
        ],
        "test": {"name": f"One-sided Fisher exact test ({word} in scope)", "p_value": p_claim,
                 "statistic": f"{kA}/{nA} vs {kB}/{nB}", "p_opposite": p_opp},
        "comparison": d_cmp,
        "supporting": _examples(app_key, A, target, 6),
        "contradicting": _examples(app_key, B, target, 4),
        "contradicting_label": "The same issue in the comparison group",
        "counts": {"kA": kA, "nA": nA, "kB": kB, "nB": nB},
        "limitations": lims,
        "breakdown": [{"issue_id": i, "title": names.get(i)} for i in sorted(target)],
    }


def _rating(app_key, f, meta, target, m_pop, d_pop, spec, tl):
    P = f[m_pop & f.is_complaint]
    x = P[P.issue_id.isin(target)].rating.to_numpy(float)
    y = P[~P.issue_id.isin(target)].rating.to_numpy(float)
    x, y = x[np.isfinite(x)], y[np.isfinite(y)]
    if len(x) + len(y) == 0:
        return {"verdict": "inconclusive", "headline": "This source has no star ratings, so rating impact can't be tested.",
                "stats": [], "test": None, "supporting": _examples(app_key, P, target, 4), "contradicting": []}
    if len(x) < 20 or len(y) < 20:
        return {"verdict": "inconclusive", "headline": "Not enough complaints in this scope to compare ratings.",
                "stats": [{"label": "Complaints about this issue", "value": len(x)},
                          {"label": "Other complaints", "value": len(y)}],
                "test": None, "supporting": _examples(app_key, P, target, 4), "contradicting": []}
    u = sps.mannwhitneyu(x, y, alternative="less")
    rbc = 1 - 2 * u.statistic / (len(x) * len(y))       # >0 means this issue's reviews rate lower
    diff = float(y.mean() - x.mean())
    if u.pvalue < 0.05 and diff >= 0.25:
        verdict = "supported"
    elif u.pvalue < 0.05:
        verdict = "partially_supported"
    else:
        verdict = "not_supported"
    share1x, share1y = float((x == 1).mean()), float((y == 1).mean())
    head = {
        "supported": f"Yes — {x.mean():.2f}★ vs {y.mean():.2f}★ for other complaints; {_pct(share1x)} give 1★ vs {_pct(share1y)}.",
        "partially_supported": f"Slightly — {x.mean():.2f}★ vs {y.mean():.2f}★; significant but small.",
        "not_supported": f"No — {x.mean():.2f}★ vs {y.mean():.2f}★ for other complaints; not significantly lower.",
    }[verdict]
    sub = P[P.issue_id.isin(target)]
    return {
        "verdict": verdict, "headline": head,
        "stats": [
            {"label": "Mean rating, this issue", "value": float(x.mean()), "fraction": [int(len(x)), None]},
            {"label": "Mean rating, other complaints", "value": float(y.mean()), "fraction": [int(len(y)), None]},
            {"label": "Difference", "value": diff, "detail": "stars"},
            {"label": "Effect size", "value": float(rbc), "detail": "rank-biserial correlation (0 = none, 1 = always lower)"},
            {"label": "Rating distribution, this issue", "value": [int((x == s).sum()) for s in range(1, 4)],
             "detail": "1★ / 2★ / 3★"},
        ],
        "test": {"name": "One-sided Mann–Whitney U test", "p_value": float(u.pvalue), "statistic": float(u.statistic)},
        "supporting": _examples(app_key, sub[sub.rating == 1], target, 5),
        "contradicting": _examples(app_key, sub[sub.rating == 3], target, 4),
        "contradicting_label": "3★ reviews about this issue",
        "limitations": ["Only 1–3★ reviews are grouped into issues, so the comparison is against other complainers, "
                        "not against all users."],
    }


def _examples(app_key: str, P: pd.DataFrame, ids: set, k: int) -> list[dict]:
    sub = P[P.issue_id.isin(ids)]
    if sub.empty:
        return []
    if "similarity" in sub:
        sub = sub.sort_values(["similarity", "created_at"], ascending=[False, False])
    ids_ = sub.review_id.head(k * 3).tolist()
    picked = ids_[:k]
    return cards(picked, app_key)


def _limitations(app_key: str, f: pd.DataFrame, m: pd.Series, spec: dict, res: dict) -> list[str]:
    from .inspect import label_quality
    out = ["Public reviews are written by a self-selected group of users; rates describe reviewers, not all users."]
    pv = spec["population"].get("versions") or (spec.get("comparison") or {}).get("versions")
    if pv:
        miss = float(f.vkey.isna().mean())
        if miss > 0.05:
            out.append(f"{_pct(miss)} of reviews don't report an app version and are excluded from version slices.")
    if spec["kind"] == "change":
        out.append("A difference between groups is an association; it does not show what caused it.")
    q = label_quality(app_key)
    issues = spec["issue_ids"]
    measured = [q["per_issue"].get(str(i)) for i in issues if q["per_issue"].get(str(i))]
    if measured:
        for i, mq in zip(issues, measured):
            out.append(f"Issue #{i} assignments audited by people: {mq['correct']}/{mq['inspected']} correct "
                       f"(precision {_pct(mq['precision'])}).")
    else:
        out.append("Assignments to this issue haven't been audited yet — open it in Issues and confirm or correct a sample.")
    return out


# --------------------------------------------------------------------------- persistence
def save(app_key: str, text: str, spec: dict, result: dict, parser: str, user_id: int | None) -> int:
    from .. import db
    with db.connect() as conn:
        hid = conn.execute(db.hypotheses.insert().values(
            app_key=app_key, text=text, spec=spec, result=result, verdict=result["verdict"], run_id=result["run_id"],
            parser=parser, user_id=user_id, created_at=db.utcnow())).inserted_primary_key[0]
    return int(hid)


def history(app_key: str, limit: int = 50) -> list[dict]:
    from sqlalchemy import select
    from .. import db
    h, u = db.hypotheses.c, db.users.c
    with db.connect() as conn:
        rows = conn.execute(select(h.id, h.text, h.verdict, h.spec, h.created_at, h.run_id, h.parser,
                                   u.name.label("user_name"))
                            .select_from(db.hypotheses.outerjoin(db.users, u.user_id == h.user_id))
                            .where(h.app_key == app_key).order_by(h.id.desc()).limit(limit)).all()
    return jsonable([dict(r._mapping) for r in rows])


def get(app_key: str, hid: int) -> dict:
    from sqlalchemy import select
    from .. import db
    with db.connect() as conn:
        row = conn.execute(select(db.hypotheses).where(db.hypotheses.c.id == hid)
                           .where(db.hypotheses.c.app_key == app_key)).first()
    if row is None:
        raise context.NotFound(f"No hypothesis #{hid}")
    return jsonable(dict(row._mapping))
