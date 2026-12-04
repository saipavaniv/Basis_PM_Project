"""Churn radar: which problems make people say they're leaving, and where they say they're going.

  leave intent  reviews that say the person is quitting: "uninstalling", "deleted the app", "switching to X",
                "cancelled my subscription", "never ordering again", Hinglish "chhod diya", "uninstall kar diya",
                Devanagari "अनइंस्टॉल". A phrase list, tested against hand-checked examples, not an AI guess.
  destinations  competitor names in the same review: other projects in the workspace plus a list of well-known
                apps, with the person's own app excluded.
  per problem   share of the problem's reviews that carry leave intent vs. all other reviews: lift, Fisher's exact
                test, Benjamini-Hochberg FDR across problems. "Drives" = share of all leave-intent reviews.
  at risk       leave-intent reviews ÷ the share of users who write reviews (0.5–3 %), with a Poisson interval:
                a range, labelled as a rough estimate. Optional revenue per user turns it into money.
"""
from __future__ import annotations

import math
import re
from typing import Any

import numpy as np
import pandas as pd

from ..evidence import stats
from ..jsonutil import jsonable
from . import context

# Strong: on their own these mean the person is leaving (or has left).
STRONG = re.compile(r"""(?ix)
  \b(?:cancel(?:l?ed|l?ing)|ended|stopp(?:ed|ing))\s+(?:my|our|the)\s+(?:\w+\s+)?(?:subscription|membership|plan|premium)\b
| \b(?:delet(?:ed|ing)|clos(?:ed|ing))\s+my\s+account\b
| \b(?:never|not|won'?t|wont|will\s+not|not\s+going\s+to)\s+(?:be\s+)?(?:us(?:e|ing)|order(?:ing)?|book(?:ing)?|buy(?:ing)?|shop(?:ping)?)\s+(?:(?:this|that|it|the|your|app|application|from|here|there|you|them|with|on|any|anything|ever|food|tickets?|service)\s+){0,4}again\b
| \bi(?:'ll|\s+will|'m|\s+am)?\s+(?:never|not\s+going\s+to)\s+(?:use|order|book|buy)\b
| \bnever\s+again\b | \blast\s+time\s+(?:i(?:'m|\s+am)?\s+)?(?:ordering|using|booking|order|use|book)\b
| \bgood\s?bye\b | \bbye\s+bye\b | \blost\s+(?:a|one|your)\s+(?:loyal\s+|long\s?time\s+)?customer\b
| \b(?:switch(?:ed|ing)?|mov(?:ed|ing)|shift(?:ed|ing)?|go(?:ing)?\s+back|went\s+back|migrat(?:ed|ing))\s+to\s+(?:another|other|a\s+different|some\s+other|an?\s+alternative|competitor)\b
| \buninstall\s+(?:kar|kr)\s?(?:diya|dia|raha|rha|dunga|denge)\b
| \b(?:dobara|dubara|ab\s+kabhi|kabhi\s+bhi)\s+(?:nahi|nhi|nahin)\s+(?:use|order|book|lunga|karunga|karenge|mangaunga)\b
| अनइंस्टॉल\s+कर\s+(?:दिया|रहा) | (?:ऐप|एप|इसे)\s+(?:को\s+)?(?:हमेशा\s+के\s+लिए\s+)?छोड़\s+(?:दिया|रहा|देंगे)
""")
# Weak: usually leaving, unless the review is about reinstalling or about not being able to.
WEAK = re.compile(r"""(?ix)
  \b(?:un-?install(?:ed|ing)|uninstal+ed)\b
| \b(?:i|i've|i\s+have|have|just|finally)\s+(?:un-?installed|deleted|removed)\s+(?:the\s+|this\s+|your\s+)?app\b
| \bdeleted\s+(?:the|this|your)\s+app\b
| \b(?:chod|chhod|chor|chhor)\s?(?:diya|dia|rha|raha|rahe|denge|dunga|dungi)\b
""")
NOT_LEAVING = re.compile(r"""(?ix)
  re-?\s?install | install(?:ed|ing)?\s+(?:it\s+)?again | (?:and|then|&)\s+(?:re)?install
| \b(?:can'?t|cannot|unable\s+to|won'?t\s+let\s+me|not\s+let\s+me|doesn'?t\s+let\s+me)\s+(?:un-?install|delete|remove)
| \b(?:tried|try|trying)\s+(?:\w+\s+){0,3}?un-?install | clear(?:ed|ing)?\s+(?:the\s+)?(?:cache|data)
| \b(?:after|even\s+after|despite)\s+(?:\w+\s+){0,2}?un-?install
| install(?:ed|ing)?\s+(?:and|&)\s+un-?install | un-?install(?:ed|ing)?\s+(?:it\s+)?(?:and|&|then)\s+(?:\w+\s+){0,2}?(?:re)?install
| again\s+install | delet(?:ed|ing)\s+(?:the\s+)?cache
| \b(?:kaam|kam|chalna|khulna|open\s+hona)\s+(?:karna\s+)?(?:chod|chhod|chor|chhor) | काम\s+करना\s+छोड़ | \b(?:\d+|many|several|multiple|so\s+many)\s+(?:times|tym|tyms)\b
""")
NOT_REALLY = re.compile(r"(?i)\b(?:nearly|almost|thinking\s+(?:of|about)|was\s+going\s+to|about\s+to)\s+(?:\w+\s+)?(?:cancel|uninstall|delete|switch|leave|quit)")
# kept for callers that want one pattern (tests, quick checks)
LEAVE = STRONG


def leave_intent(text: pd.Series, brand_rx: re.Pattern | None = None) -> pd.Series:
    t = text.fillna("").str.lower()
    strong = t.str.contains(STRONG) & ~t.str.contains(NOT_REALLY)
    weak = t.str.contains(WEAK) & ~t.str.contains(NOT_LEAVING)
    out = strong | weak
    if brand_rx is not None:                         # "switching to Swiggy", "moved to Blinkit"
        sw = re.compile(r"(?i)\b(?:switch(?:ed|ing)?|mov(?:ed|ing)|shift(?:ed|ing)?|go(?:ing)?\s+back|went\s+back|migrat(?:ed|ing)"
                        r"|prefer|better\s+(?:to\s+)?use|use|using|order\s+from|ordering\s+from)\s+(?:to\s+|from\s+)?"
                        + brand_rx.pattern.removeprefix("(?i)").replace("(?<![\\w])(", "(?<![\\w])(?:", 1)
                        + r"(?:\s+instead|\s+from\s+now|\s+now)?")
        out |= t.str.contains(sw) & (t.str.contains(r"instead|from now|now on|switch|moved|moving|shift|go back|going back|went back|prefer|better") )
    return out


# Well-known apps people name when they leave (lower-case alias → display name). Workspace projects are added too.
BRANDS = {
    "swiggy": "Swiggy", "instamart": "Swiggy Instamart", "zomato": "Zomato", "zepto": "Zepto", "blinkit": "Blinkit",
    "bigbasket": "BigBasket", "big basket": "BigBasket", "dunzo": "Dunzo", "jiomart": "JioMart", "magicpin": "magicpin",
    "uber": "Uber", "ola": "Ola", "rapido": "Rapido", "namma yatri": "Namma Yatri", "blusmart": "BluSmart",
    "paytm": "Paytm", "phonepe": "PhonePe", "phone pe": "PhonePe", "gpay": "Google Pay", "google pay": "Google Pay",
    "amazon pay": "Amazon Pay", "cred": "CRED", "bhim": "BHIM", "mobikwik": "MobiKwik", "navi": "Navi",
    "netflix": "Netflix", "prime video": "Prime Video", "amazon prime": "Prime Video", "hotstar": "JioHotstar",
    "jiocinema": "JioCinema", "jio cinema": "JioCinema", "sonyliv": "SonyLIV", "zee5": "ZEE5", "crunchyroll": "Crunchyroll",
    "youtube": "YouTube", "spotify": "Spotify", "gaana": "Gaana", "jiosaavn": "JioSaavn", "wynk": "Wynk", "apple music": "Apple Music",
    "flipkart": "Flipkart", "amazon": "Amazon", "meesho": "Meesho", "myntra": "Myntra", "ajio": "AJIO", "nykaa": "Nykaa",
    "makemytrip": "MakeMyTrip", "goibibo": "Goibibo", "ixigo": "ixigo", "confirmtkt": "ConfirmTkt", "redbus": "redBus",
    "groww": "Groww", "zerodha": "Zerodha", "kite": "Zerodha", "upstox": "Upstox", "angel one": "Angel One", "dhan": "Dhan",
    "notion": "Notion", "obsidian": "Obsidian", "evernote": "Evernote", "slack": "Slack", "teams": "Microsoft Teams",
}
GENERIC_BRAND_WORDS = {"one", "pay", "prime", "kite", "teams", "navi", "dhan", "cred", "music", "food", "delivery"}


def _brands(app_key: str) -> dict[str, str]:
    """Alias → display name, minus the project's own name."""
    from ..understand.titles import app_words
    from .projects import list_projects
    out = dict(BRANDS)
    me = None
    for p in list_projects():
        if p["app_key"] == app_key:
            me = p
            continue
        short = re.split(r"[:\-–|(]", p["name"])[0].strip().lower()
        if len(short) >= 3 and short not in GENERIC_BRAND_WORDS:
            out.setdefault(short, re.split(r"[:\-–|(]", p["name"])[0].strip())
    own = app_words(me["name"] if me else None, app_key)
    own_names = {(me["name"] if me else app_key).lower(), app_key.replace("_", " ")}
    out = {a: d for a, d in out.items()
           if a not in own and not any(w in own for w in a.split() + d.lower().split())
           and not any(a in n for n in own_names)}
    return out


def _brand_regex(brands: dict[str, str]) -> re.Pattern:
    alts = sorted(brands, key=len, reverse=True)
    return re.compile(r"(?i)(?<![\w])(" + "|".join(re.escape(a) for a in alts) + r")(?![\w])")


def radar(app_key: str, weeks: int = 12, arpu: float | None = None, rate_low: float = 0.005,
          rate_high: float = 0.03) -> dict[str, Any]:
    f, meta, _ = context.frame(app_key)
    titles = context.titles(app_key)
    end = f.created_at.max()
    start = end - pd.Timedelta(weeks=weeks)
    d = f[(f.created_at >= start) & f.keep.fillna(True).astype(bool)].copy()
    if len(d) < 200:
        raise ValueError("Too few reviews in this window for a churn analysis (needs 200+).")
    text = (d.text_clean.fillna("") + " " + d.text_norm.fillna("")).str.lower()
    brands = _brands(app_key)
    rx = _brand_regex(brands)
    d["leave"] = leave_intent(text, rx)
    d["dest"] = None
    lv = d[d.leave]
    dest = lv.text_clean.fillna("").str.cat(lv.text_norm.fillna(""), sep=" ").str.extract(rx, expand=False)
    d.loc[lv.index, "dest"] = dest.str.lower().map(lambda a: brands.get(a) if isinstance(a, str) else None)
    n_all, k_all = len(d), int(d.leave.sum())
    if k_all < 10:
        return jsonable({"app_key": app_key, "weeks": weeks, "reviews": n_all, "leave": k_all, "share": k_all / n_all,
                         "enough": False, "problems": [], "destinations": [], "flows": [], "trend": [],
                         "note": "Fewer than 10 reviews in this window say the person is leaving: too few to analyse."})
    # weekly trend of leave intent share
    wk = d.groupby(d.created_at.dt.tz_localize(None).dt.to_period("W").dt.start_time).agg(n=("leave", "size"), k=("leave", "sum"))
    trend = [{"week": w, "share": float(r.k / r.n) if r.n else 0.0, "k": int(r.k), "n": int(r.n),
              "ci": stats.wilson(int(r.k), int(r.n))} for w, r in wk.iterrows() if r.n >= 20]
    # recent half vs earlier half
    mid = start + (end - start) / 2
    a, b = d[d.created_at < mid], d[d.created_at >= mid]
    p_change = stats.fisher_greater(int(b.leave.sum()), len(b), int(a.leave.sum()), len(a)) if len(a) and len(b) else 1.0
    # per problem
    rows = []
    for iid, g in d[d.issue_id.notna() & (d.issue_id >= 0)].groupby("issue_id"):
        iid = int(iid)
        if iid not in meta:
            continue
        k1, n1 = int(g.leave.sum()), len(g)
        rest = d[d.issue_id != iid]
        k0, n0 = int(rest.leave.sum()), len(rest)
        if n1 < 30 or k1 < 3:
            continue
        r1, r0 = k1 / n1, (k0 + 0.5) / (n0 + 1)
        dests = g[g.leave & g.dest.notna()].dest.value_counts()
        rows.append({"issue_id": iid, "title": titles.get(iid) or meta[iid].get("title") or f"Problem {iid}",
                     "reviews": n1, "leave": k1, "rate": r1, "lift": r1 / r0, "drives": k1 / k_all,
                     "p": stats.fisher_greater(k1, n1, k0, n0), "ci": stats.wilson(k1, n1),
                     "destinations": [{"name": n, "count": int(c)} for n, c in dests.head(4).items()],
                     "examples": _examples(g[g.leave])})
    if rows:
        q = stats.bh_fdr([r["p"] for r in rows])
        for r, qi in zip(rows, q):
            r["q"] = float(qi)
            r["significant"] = bool(qi < 0.05 and r["lift"] >= 1.25)
            r["strength"] = round(min(1.0, math.log2(max(r["lift"], 1)) / 2) * (0.4 + 0.6 * min(1, r["drives"] / 0.25)), 3)
    rows.sort(key=lambda r: (-r["significant"], -r["leave"]))
    # where they go
    dv = d[d.leave & d.dest.notna()]
    destinations = []
    for name, c in dv.dest.value_counts().head(8).items():
        g = dv[dv.dest == name]
        why = g.issue_id.map(lambda i: titles.get(int(i)) if pd.notna(i) and int(i) >= 0 else None).value_counts().head(3)
        destinations.append({"name": name, "count": int(c), "share_of_leavers": int(c) / k_all,
                             "because": [{"title": t, "count": int(n)} for t, n in why.items()],
                             "examples": _examples(g, 2)})
    # flows for the diagram: top problems → top destinations (+ "doesn't say")
    top_p = [r for r in rows if r["significant"]][:6] or rows[:6]
    named = sum(x["count"] for x in destinations)
    top_d = [x["name"] for x in destinations[:5] if x["count"] >= max(2, 0.04 * named)]
    flows = []
    for r in top_p:
        g = d[(d.issue_id == r["issue_id"]) & d.leave]
        for name in top_d:
            c = int((g.dest == name).sum())
            if c:
                flows.append({"from": r["issue_id"], "to": name, "count": c})
        rare = int((~g.dest.isin(top_d) & g.dest.notna()).sum())
        if rare:
            flows.append({"from": r["issue_id"], "to": "Other apps", "count": rare})
        silent = int(g.dest.isna().sum())
        if silent:
            flows.append({"from": r["issue_id"], "to": "Doesn't say", "count": silent})
    # users at risk (rough): leave-intent reviews per quarter / share of users who review
    per_q = k_all / weeks * 13
    lo, hi = _poisson(k_all)
    scale = 13 / weeks
    at_risk = {"low": lo * scale / rate_high, "mid": per_q / math.sqrt(rate_low * rate_high), "high": hi * scale / rate_low}
    money = {k: v * arpu for k, v in at_risk.items()} if arpu else None
    reached = sum(r["drives"] for r in top_p)
    return jsonable({
        "app_key": app_key, "weeks": weeks, "start": start, "end": end, "enough": True,
        "reviews": n_all, "leave": k_all, "share": k_all / n_all, "share_ci": stats.wilson(k_all, n_all),
        "named_destination": int(d.dest.notna().sum()), "change": {"earlier": float(a.leave.mean()) if len(a) else None,
                                                                  "recent": float(b.leave.mean()) if len(b) else None,
                                                                  "p": p_change},
        "trend": trend, "problems": rows[:15], "destinations": destinations, "flows": flows,
        "flow_problems": [{"issue_id": r["issue_id"], "title": r["title"], "leave": r["leave"], "strength": r.get("strength", 0)} for r in top_p],
        "top_share": reached,
        "at_risk": {"users_per_quarter": at_risk, "revenue_per_quarter": money, "arpu": arpu,
                    "assumption": f"{rate_low:.1%}–{rate_high:.0%} of users who leave write a review saying so"},
        "method": ["Leave intent: a phrase list in English, Hinglish and Hindi (uninstall, switching to, cancelled my "
                   "subscription, chhod diya…).",
                   "Per problem: share of its reviews with leave intent vs. all other reviews; Fisher's exact test, "
                   "Benjamini-Hochberg FDR q < 0.05 and lift ≥ 1.25 to count as significant.",
                   "Destinations: competitor names in the same review (other workspace projects plus well-known apps).",
                   "At risk: leave-intent reviews scaled to a quarter, divided by the share of leavers who write a "
                   "review, with a 95% Poisson interval. A rough range, not a forecast."]})


def _poisson(k: int) -> tuple[float, float]:
    from scipy.stats import chi2
    lo = 0.0 if k == 0 else chi2.ppf(0.025, 2 * k) / 2
    return float(lo), float(chi2.ppf(0.975, 2 * (k + 1)) / 2)


def _examples(g: pd.DataFrame, k: int = 3) -> list[dict]:
    g = g.sort_values(["thumbs_up", "created_at"], ascending=False, na_position="last").head(k)
    return [{"review_id": r.review_id, "text": (r.text_clean or "")[:280],
             "rating": None if pd.isna(r.rating) else int(r.rating), "date": r.created_at} for r in g.itertuples()]


def summary(app_key: str) -> dict[str, Any] | None:
    """Small version for the overview page."""
    try:
        r = radar(app_key)
    except (ValueError, context.NoAnalysis):
        return None
    if not r.get("enough"):
        return None
    top = next((p for p in r["problems"] if p.get("significant")), None)
    return {"share": r["share"], "leave": r["leave"], "top": top and {k: top[k] for k in ("issue_id", "title", "drives")},
            "destination": r["destinations"][0]["name"] if r["destinations"] else None}
