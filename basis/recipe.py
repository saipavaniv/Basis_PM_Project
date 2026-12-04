"""The recipe: every tunable decision in Basis, in one validated, hashable object.

`config/recipe.yaml` is the only thing the Phase 6 loop may change. This module loads it, fills any
missing knob from DEFAULTS (so old recipe files keep working), validates every value against SPACE,
and gives each recipe a stable hash so experiments and cached backtests can be matched exactly.
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .config import PROJECT_ROOT

RECIPE_FILE = PROJECT_ROOT / "config" / "recipe.yaml"   # default; overridable with BASIS_RECIPE_FILE

DEFAULTS: dict[str, Any] = {
    "version": 1,
    "understand": {"min_cluster_size_factor": 1.0, "min_samples_ratio": 0.3333, "umap_neighbors": 15, "umap_dims": 10,
                   "merge_quantile": 0.90, "rescue_quantile": 0.20, "max_issue_share": 0.20},
    "evidence": {"trend_weeks": 8, "alert_recent_weeks": 2, "alert_baseline_weeks": 8, "alert_min_lift": 1.5,
                 "alert_fdr": 0.05, "alert_min_reviews": 8, "changepoint_penalty": 1.0, "changepoint_min_weeks": 3,
                 "version_min_reviews": 40, "version_min_lift": 1.5, "impact_window_weeks": 12},
    "priority": {"w_reach": 0.40, "w_severity": 0.30, "w_momentum": 0.30, "momentum_z_scale": 2.0},
    "forecast": {"model": "ensemble", "lookback_weeks": 8, "ewma_alpha": 0.4, "glm_damping": 0.5, "hgb_max_iter": 150,
                 "hgb_learning_rate": 0.05, "hgb_max_depth": 3, "hgb_l2": 1.0, "shrink_to_naive": 0.3,
                 "interval_scale": 1.0,
                 "features": ["lag1", "mean4", "mean8", "ewma", "slope8", "volume", "age", "rating", "severity",
                              "zero_frac"]},
}

ALL_FEATURES = ["lag1", "lag2", "mean4", "mean8", "ewma", "slope8", "volume", "age", "rating", "severity",
                "zero_frac", "trend_z", "share_all"]


@dataclass(frozen=True)
class Knob:
    kind: str                      # float | int | choice | subset
    low: float | None = None
    high: float | None = None
    step: float | None = None      # typical mutation step
    choices: tuple = ()
    slow: bool = False             # True = changes the clustering (needs re-clustering in the backtest)
    doc: str = ""
    scored: bool = True            # False = only changes how evidence is presented; the backtest can't measure it


SPACE: dict[str, Knob] = {
    "understand.min_cluster_size_factor": Knob("float", 0.5, 2.5, 0.25, slow=True, doc="issue granularity"),
    "understand.min_samples_ratio": Knob("float", 0.15, 0.8, 0.1, slow=True, doc="HDBSCAN noise strictness"),
    "understand.umap_neighbors": Knob("int", 5, 50, 5, slow=True, doc="local vs global structure"),
    "understand.umap_dims": Knob("int", 5, 25, 5, slow=True, doc="reduced dimensions"),
    "understand.merge_quantile": Knob("float", 0.75, 0.99, 0.03, slow=True, doc="merge strictness"),
    "understand.rescue_quantile": Knob("float", 0.05, 0.5, 0.05, slow=True, doc="leftover assignment strictness"),
    "understand.max_issue_share": Knob("float", 0.10, 0.35, 0.05, slow=True, doc="split threshold"),
    "evidence.trend_weeks": Knob("int", 4, 16, 2),
    "evidence.alert_recent_weeks": Knob("int", 1, 4, 1),
    "evidence.alert_baseline_weeks": Knob("int", 4, 16, 2),
    "evidence.alert_min_lift": Knob("float", 1.1, 3.0, 0.2),
    "evidence.alert_fdr": Knob("float", 0.01, 0.2, 0.02),
    "evidence.alert_min_reviews": Knob("int", 3, 30, 3),
    "evidence.changepoint_penalty": Knob("float", 0.5, 4.0, 0.5, scored=False),
    "evidence.changepoint_min_weeks": Knob("int", 2, 6, 1, scored=False),
    "evidence.version_min_reviews": Knob("int", 15, 200, 15, scored=False),
    "evidence.version_min_lift": Knob("float", 1.2, 3.0, 0.2, scored=False),
    "evidence.impact_window_weeks": Knob("int", 4, 26, 4, scored=False),
    "priority.w_reach": Knob("float", 0.0, 1.0, 0.1),
    "priority.w_severity": Knob("float", 0.0, 1.0, 0.1),
    "priority.w_momentum": Knob("float", 0.0, 1.0, 0.1),
    "priority.momentum_z_scale": Knob("float", 0.5, 5.0, 0.5),
    "forecast.model": Knob("choice", choices=("naive", "ewma", "glm", "hgb", "ensemble")),
    "forecast.lookback_weeks": Knob("int", 4, 16, 2),
    "forecast.ewma_alpha": Knob("float", 0.05, 0.95, 0.1),
    "forecast.glm_damping": Knob("float", 0.0, 1.0, 0.1),
    "forecast.hgb_max_iter": Knob("int", 30, 500, 50),
    "forecast.hgb_learning_rate": Knob("float", 0.01, 0.3, 0.02),
    "forecast.hgb_max_depth": Knob("int", 2, 8, 1),
    "forecast.hgb_l2": Knob("float", 0.0, 10.0, 1.0),
    "forecast.shrink_to_naive": Knob("float", 0.0, 0.9, 0.1),
    "forecast.interval_scale": Knob("float", 0.6, 3.0, 0.2, doc="widens/narrows the conformal intervals"),
    "forecast.features": Knob("subset", choices=tuple(ALL_FEATURES)),
}


class RecipeError(ValueError):
    pass


def _deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def get(recipe: dict, path: str) -> Any:
    node: Any = recipe
    for part in path.split("."):
        node = node[part]
    return node


def set_value(recipe: dict, path: str, value: Any) -> dict:
    """Return a COPY of the recipe with `path` set to a validated, clamped value."""
    out = copy.deepcopy(recipe)
    parts = path.split(".")
    node = out
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = coerce(path, value)
    return out


def coerce(path: str, value: Any) -> Any:
    if path not in SPACE:
        raise RecipeError(f"Unknown recipe knob '{path}'. Allowed: {', '.join(sorted(SPACE))}")
    k = SPACE[path]
    if k.kind == "float":
        v = float(value)
        return round(min(k.high, max(k.low, v)), 4)
    if k.kind == "int":
        v = int(round(float(value)))
        return int(min(k.high, max(k.low, v)))
    if k.kind == "choice":
        if value not in k.choices:
            raise RecipeError(f"{path} must be one of {k.choices}, got {value!r}")
        return value
    if k.kind == "subset":
        vals = [v for v in dict.fromkeys(value or []) if v in k.choices]
        if not vals:
            raise RecipeError(f"{path} needs at least one of {k.choices}")
        return vals
    raise RecipeError(path)  # pragma: no cover


def validate(recipe: dict) -> dict:
    """Fill defaults, coerce every knob into its allowed range, reject unknown sections."""
    unknown = set(recipe) - set(DEFAULTS)
    if unknown:
        raise RecipeError(f"Unknown recipe sections: {sorted(unknown)}")
    out = _deep_merge(DEFAULTS, recipe)
    for path in SPACE:
        out = set_value(out, path, get(out, path))
    w = out["priority"]
    if w["w_reach"] + w["w_severity"] + w["w_momentum"] <= 0:
        raise RecipeError("priority weights cannot all be zero")
    return out


def default_path() -> Path:
    from .config import get_settings
    return Path(get_settings().recipe_file)


def load(path: str | Path | None = None) -> dict:
    path = Path(path or default_path())
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    return validate(raw or {})


def save(recipe: dict, path: str | Path | None = None, header: str = "") -> Path:
    path = Path(path or default_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    body = yaml.safe_dump(validate(recipe), sort_keys=False, allow_unicode=True)
    path.write_text((header.rstrip() + "\n\n" if header else "") + body, encoding="utf-8")
    return path


def recipe_hash(recipe: dict, section: str | None = None) -> str:
    """Stable short hash (of one section, or the whole recipe)."""
    obj = validate(recipe)
    if section:
        obj = obj[section]
    return hashlib.sha1(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:12]


def diff(a: dict, b: dict) -> dict[str, tuple[Any, Any]]:
    a, b = validate(a), validate(b)
    return {p: (get(a, p), get(b, p)) for p in SPACE if get(a, p) != get(b, p)}


def cluster_kwargs(recipe: dict, n: int, min_cluster_size: int | None = None) -> dict[str, Any]:
    """Translate the `understand` section into arguments for understand.cluster.cluster()."""
    from .understand.cluster import auto_min_cluster_size
    u = validate(recipe)["understand"]
    mcs = min_cluster_size or max(8, int(round(auto_min_cluster_size(n) * u["min_cluster_size_factor"])))
    return {"min_cluster_size": mcs, "min_samples": max(5, int(mcs * u["min_samples_ratio"] + 0.01)),
            "n_neighbors": u["umap_neighbors"], "n_components": u["umap_dims"],
            "merge_quantile": u["merge_quantile"], "rescue_quantile": u["rescue_quantile"],
            "max_share": u["max_issue_share"]}
