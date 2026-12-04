"""Group similar complaints into issues.

Steps
  1. UMAP squeezes the embeddings into ~10 dimensions where density-based clustering works well.
  2. HDBSCAN finds dense groups and leaves genuinely odd reviews as "noise" instead of forcing them
     into a wrong group. The number of issues is NOT fixed in advance.
  3. Noise rescue: a noise review joins its nearest issue only if it is at least as close as that
     issue's own typical members (per-issue threshold, so tight issues stay tight).
  4. Merge: two issues whose centres are as close to each other as their members are to their own
     centres are the same problem said differently (often: same issue in two languages).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

log = logging.getLogger(__name__)


@dataclass
class ClusterResult:
    labels: np.ndarray          # -1 = unassigned
    how: np.ndarray             # "cluster" | "nearest" | "none"
    similarity: np.ndarray      # cosine similarity to own issue centre
    centroids: dict[int, np.ndarray]
    params: dict


MAX_ISSUE_SHARE = 0.20     # no single issue may swallow more than 20% of complaints without being split


def center(vectors: np.ndarray) -> np.ndarray:
    """Remove the direction every review shares, then re-normalise.

    Sentence embeddings of app reviews are 'anisotropic': every complaint contains "app", "not
    working", "worst"..., so all vectors point roughly the same way (cosine ≈ 0.8 between unrelated
    complaints). Real data showed this collapsing 95% of complaints into ONE issue. Subtracting the
    mean vector leaves only what makes each complaint different — the actual topic."""
    v = vectors - vectors.mean(axis=0, keepdims=True)
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (v / n).astype(np.float32)


def center_by_language(vectors: np.ndarray, langs: list[str] | np.ndarray, min_group: int = 30) -> np.ndarray:
    """Centre each language separately, so reviews group by PROBLEM instead of by LANGUAGE.

    Multilingual models still keep a 'language direction': on real IRCTC data all Hinglish complaints
    formed one big issue ("nahi · ho · raha") whatever they were about. Subtracting each language's own
    mean removes that direction while keeping the topic (a standard cross-lingual alignment trick).
    Languages with fewer than `min_group` reviews use the global mean."""
    langs = np.asarray(langs)
    out = vectors - vectors.mean(axis=0, keepdims=True)
    for lang in np.unique(langs):
        m = langs == lang
        if m.sum() >= min_group:
            out[m] = vectors[m] - vectors[m].mean(axis=0, keepdims=True)
    n = np.linalg.norm(out, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (out / n).astype(np.float32)


def auto_min_cluster_size(n: int) -> int:
    # ~0.4% of complaints, at least 12 reviews, at most 120 → issues big enough to matter, small enough to be specific
    return int(min(120, max(12, round(n * 0.004))))


def reduce(vectors: np.ndarray, seed: int, n_components: int = 10, n_neighbors: int = 15) -> np.ndarray:
    """UMAP on UNIQUE vectors, then map duplicates back.

    Identical reviews ("worst app", copy-pasted complaints) create exact ties in the nearest-neighbour
    graph, which UMAP breaks non-deterministically — the same data and seed could give different issues.
    Reducing unique vectors makes results exactly reproducible (needed to compare experiments in
    Phase 6) and faster. Duplicates keep identical coordinates, so their density still counts in HDBSCAN.
    """
    uniq, inverse = np.unique(np.round(vectors, 6), axis=0, return_inverse=True)
    inverse = inverse.ravel()
    if len(uniq) < len(vectors):
        return _reduce_unique(uniq, seed, n_components, n_neighbors)[inverse]
    return _reduce_unique(vectors, seed, n_components, n_neighbors)


def _reduce_unique(vectors: np.ndarray, seed: int, n_components: int, n_neighbors: int = 15) -> np.ndarray:
    n = len(vectors)
    if n < 60:
        return vectors
    try:
        import warnings

        import umap
        warnings.filterwarnings("ignore", category=FutureWarning, module="umap")
        reducer = umap.UMAP(n_neighbors=min(n_neighbors, n - 1), n_components=min(n_components, n - 2), min_dist=0.0,
                            metric="cosine", random_state=seed, low_memory=True, n_jobs=1)
        return reducer.fit_transform(vectors)
    except ImportError:
        log.warning("umap-learn not installed; using PCA (lower quality clusters)")
        from sklearn.decomposition import PCA
        return PCA(n_components=min(30, vectors.shape[1], n - 1), random_state=seed).fit_transform(vectors)


def _centroids(vectors: np.ndarray, labels: np.ndarray) -> dict[int, np.ndarray]:
    out = {}
    for c in sorted(set(labels.tolist()) - {-1}):
        v = vectors[labels == c].mean(axis=0)
        out[c] = v / (np.linalg.norm(v) or 1.0)
    return out


def cluster(vectors: np.ndarray, *, seed: int = 42, min_cluster_size: int | None = None,
            min_samples: int | None = None, rescue: bool = True, merge: bool = True, n_neighbors: int = 15,
            n_components: int = 10, merge_quantile: float = 0.9, rescue_quantile: float = 0.2,
            max_share: float = MAX_ISSUE_SHARE) -> ClusterResult:
    """Embeddings → issues. The keyword knobs come from the `understand` section of config/recipe.yaml
    (defaults = the hand-tuned Phase 3 values), so the Phase 6 loop can tune them."""
    from sklearn.cluster import HDBSCAN

    n = len(vectors)
    mcs = min_cluster_size or auto_min_cluster_size(n)
    ms = min_samples or max(5, mcs // 3)
    knobs = {"n_neighbors": n_neighbors, "n_components": n_components, "merge_quantile": merge_quantile,
             "rescue_quantile": rescue_quantile, "max_share": max_share}
    params = {"n": n, "min_cluster_size": mcs, "min_samples": ms, "seed": seed,
              "reducer": f"umap({n_components}d, cosine, k={n_neighbors})", "knobs": knobs}
    if n < mcs * 2:
        labels = np.full(n, -1)
        return ClusterResult(labels, np.array(["none"] * n, dtype=object), np.zeros(n), {}, params)

    low = reduce(vectors, seed, n_components, n_neighbors)
    labels = HDBSCAN(min_cluster_size=mcs, min_samples=ms, cluster_selection_method="eom",
                     copy=True).fit_predict(low)

    cents = _centroids(vectors, labels)
    if merge and len(cents) > 1:
        labels, merged = _merge(vectors, labels, cents, merge_quantile)
        params["merged_pairs"] = merged

    # Split any issue that is too big to be one problem ("everything about tatkal booking") by
    # re-clustering inside it with its own centring. Repeats until nothing exceeds the cap.
    labels, splits = _split_oversized(vectors, labels, seed, mcs, ms, max_share=max_share)
    params["split_rounds"] = splits
    how = np.where(labels >= 0, "cluster", "none").astype(object)
    cents = _centroids(vectors, labels)

    sim = np.zeros(n, dtype=np.float32)
    for c, v in cents.items():
        m = labels == c
        sim[m] = vectors[m] @ v

    if rescue and cents:
        ids = np.array(sorted(cents))
        mat = np.stack([cents[c] for c in ids])
        # per-issue threshold: 20th percentile of members' similarity to their own centre
        thr = {c: float(np.quantile(sim[labels == c], rescue_quantile)) for c in ids}
        noise = np.where(labels == -1)[0]
        if len(noise):
            s = vectors[noise] @ mat.T
            best = s.argmax(axis=1)
            best_sim = s[np.arange(len(noise)), best]
            for k, i in enumerate(noise):
                c = int(ids[best[k]])
                if best_sim[k] >= thr[c]:
                    labels[i], how[i], sim[i] = c, "nearest", best_sim[k]
        params["rescued"] = int((how == "nearest").sum())

    # relabel 0..K-1 by size (biggest issue = 0)
    sizes = {c: int((labels == c).sum()) for c in set(labels.tolist()) - {-1}}
    order = {c: i for i, c in enumerate(sorted(sizes, key=lambda c: -sizes[c]))}
    labels = np.array([order.get(int(c), -1) for c in labels])
    cents = _centroids(vectors, labels)
    params["issues"] = len(cents)
    return ClusterResult(labels, how, sim, cents, params)


def _split_oversized(vectors: np.ndarray, labels: np.ndarray, seed: int, mcs: int, ms: int,
                     max_share: float = MAX_ISSUE_SHARE, max_rounds: int = 4) -> tuple[np.ndarray, int]:
    from sklearn.cluster import HDBSCAN
    labels = labels.copy()
    n = len(labels)
    rounds = 0
    tried: set[tuple[int, int]] = set()
    for _ in range(max_rounds):
        changed = False
        next_id = int(labels.max()) + 1
        for c in sorted(set(labels.tolist()) - {-1}):
            idx = np.where(labels == c)[0]
            if len(idx) / n <= max_share or len(idx) < 4 * mcs or (c, len(idx)) in tried:
                continue
            tried.add((c, len(idx)))
            sub_vec = center(vectors[idx])
            sub_low = reduce(sub_vec, seed)
            sub_mcs = max(mcs, int(len(idx) * 0.01))
            sl = HDBSCAN(min_cluster_size=sub_mcs, min_samples=max(5, sub_mcs // 3),
                         cluster_selection_method="leaf", copy=True).fit_predict(sub_low)
            parts = sorted(set(sl.tolist()) - {-1})
            if len(parts) < 2:
                continue
            for j, s in enumerate(parts):
                labels[idx[sl == s]] = c if j == 0 else next_id
                next_id += 0 if j == 0 else 1
            labels[idx[sl == -1]] = -1          # unclear members go back to the rescue step
            changed = True
        rounds += int(changed)
        if not changed:
            break
    return labels, rounds


def _merge(vectors: np.ndarray, labels: np.ndarray, cents: dict[int, np.ndarray],
           quantile: float = 0.9) -> tuple[np.ndarray, int]:
    """Union clusters whose centres are closer to each other than 90% of their own members are to them.

    (The first version used the median member, which on real data glued unrelated issues together.)"""
    ids = sorted(cents)
    cohesion = {c: float(np.quantile(vectors[labels == c] @ cents[c], quantile)) for c in ids}
    parent = {c: c for c in ids}

    def find(c):
        while parent[c] != c:
            parent[c] = parent[parent[c]]
            c = parent[c]
        return c

    merged = 0
    mat = np.stack([cents[c] for c in ids])
    sims = mat @ mat.T
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            ca, cb = ids[a], ids[b]
            if sims[a, b] >= max(cohesion[ca], cohesion[cb]):
                ra, rb = find(ca), find(cb)
                if ra != rb:
                    parent[rb] = ra
                    merged += 1
    new = np.array([find(int(c)) if c != -1 else -1 for c in labels])
    return new, merged


def stability(vectors: np.ndarray, base: ClusterResult, seed: int) -> float:
    """Adjusted Rand index between two runs with different random seeds (on reviews both runs assigned).
    1.0 = identical grouping; > 0.6 is generally considered stable for text clustering."""
    from sklearn.metrics import adjusted_rand_score
    other = cluster(vectors, seed=seed, min_cluster_size=base.params["min_cluster_size"],
                    min_samples=base.params["min_samples"], **base.params.get("knobs", {}))
    both = (base.labels >= 0) & (other.labels >= 0)
    if both.sum() < 20:
        return float("nan")
    return float(adjusted_rand_score(base.labels[both], other.labels[both]))
