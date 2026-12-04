"""Turn review text into vectors ("embeddings") so similar complaints sit close together.

Backends (EMBEDDING_BACKEND):
  sentence-transformers  default; best quality. Model: intfloat/multilingual-e5-base (≈100 languages,
                         including Hindi, Tamil, Telugu, Bengali, Marathi, and Hinglish reasonably well).
  fastembed              ONNX runtime, no PyTorch, ~4x less memory. Good for small laptops.
                         Default model: paraphrase-multilingual-MiniLM-L12-v2 (50+ languages; NOT Tamil/Telugu).
  tfidf                  no download at all; character n-grams. Works offline but does NOT match
                         across languages ("refund" ≠ "रिफंड"). Used only as a last resort.

Embeddings are cached per model on disk, keyed by review id + text hash, so re-runs are instant.
"""
from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path

import numpy as np

from ..config import get_settings

log = logging.getLogger(__name__)

FASTEMBED_DEFAULT = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def _l2(x: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(x, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (x / n).astype(np.float32)


class Embedder:
    name = "base"
    cross_lingual = True

    def encode(self, texts: list[str]) -> np.ndarray:  # pragma: no cover - interface
        raise NotImplementedError


class SentenceTransformerEmbedder(Embedder):
    def __init__(self, model: str, device: str | None = None, batch_size: int = 64):
        from sentence_transformers import SentenceTransformer
        self.model_name = model
        self.name = f"st:{model}"
        self.batch_size = batch_size
        self.model = SentenceTransformer(model, device=device)
        # E5 models were trained with an instruction prefix; "query: " is right for symmetric similarity.
        self.prefix = "query: " if "e5" in model.lower() else ""

    def encode(self, texts: list[str]) -> np.ndarray:
        vecs = self.model.encode([self.prefix + t for t in texts], batch_size=self.batch_size,
                                 show_progress_bar=len(texts) > 2000, normalize_embeddings=True,
                                 convert_to_numpy=True)
        return vecs.astype(np.float32)


class FastEmbedEmbedder(Embedder):
    def __init__(self, model: str = FASTEMBED_DEFAULT, batch_size: int = 64):
        from fastembed import TextEmbedding
        self.model_name = model
        self.name = f"fastembed:{model}"
        self.batch_size = batch_size
        self.model = TextEmbedding(model_name=model, threads=os.cpu_count())
        self.prefix = "query: " if "e5" in model.lower() else ""

    def encode(self, texts: list[str]) -> np.ndarray:
        vecs = np.array(list(self.model.embed([self.prefix + t for t in texts], batch_size=self.batch_size)))
        return _l2(vecs)


class TfidfEmbedder(Embedder):
    """Fallback with no model download. Character n-grams + SVD (LSA)."""
    name = "tfidf-char-lsa"
    cross_lingual = False

    def __init__(self, dims: int = 256, seed: int = 42):
        self.dims, self.seed = dims, seed

    def encode(self, texts: list[str]) -> np.ndarray:
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer
        x = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, max_features=200_000,
                            sublinear_tf=True).fit_transform(texts)
        k = max(2, min(self.dims, x.shape[1] - 1, x.shape[0] - 1))
        return _l2(TruncatedSVD(n_components=k, random_state=self.seed).fit_transform(x))


_cache: dict[str, Embedder] = {}


def get_embedder(backend: str | None = None, model: str | None = None) -> Embedder:
    s = get_settings()
    backend = backend or os.environ.get("EMBEDDING_BACKEND", "auto")
    key = f"{backend}|{model}"
    if key in _cache:
        return _cache[key]
    emb: Embedder | None = None
    errors = []
    order = [backend] if backend != "auto" else ["sentence-transformers", "fastembed", "tfidf"]
    for b in order:
        try:
            if b == "sentence-transformers":
                emb = SentenceTransformerEmbedder(model or s.embedding_model, s.embedding_device, s.embedding_batch_size)
            elif b == "fastembed":
                fe_model = model or os.environ.get("FASTEMBED_MODEL", FASTEMBED_DEFAULT)
                emb = FastEmbedEmbedder(fe_model, s.embedding_batch_size)
            elif b == "tfidf":
                emb = TfidfEmbedder()
            else:
                raise ValueError(f"unknown embedding backend {b!r}")
            break
        except Exception as exc:  # noqa: BLE001 - try the next backend
            errors.append(f"{b}: {type(exc).__name__}: {exc}")
            log.warning("embedding backend %s unavailable (%s)", b, exc)
    if emb is None:
        raise RuntimeError("No embedding backend available:\n" + "\n".join(errors))
    if errors:
        log.warning("Using %s (fallback). Reasons: %s", emb.name, " | ".join(errors))
    _cache[key] = emb
    return emb


def _cache_path(emb: Embedder, app_key: str) -> Path:
    slug = hashlib.sha1(emb.name.encode()).hexdigest()[:10]
    return get_settings().embeddings_dir / f"{app_key}__{slug}.npz"


def embed_reviews(app_key: str, ids: list[str], texts: list[str], emb: Embedder) -> np.ndarray:
    """Embed with an on-disk cache keyed by (review_id, text hash). TF-IDF is never cached (corpus-dependent)."""
    if isinstance(emb, TfidfEmbedder):
        return emb.encode(texts)
    keys = [f"{i}|{hashlib.sha1(t.encode()).hexdigest()[:12]}" for i, t in zip(ids, texts)]
    path = _cache_path(emb, app_key)
    cached: dict[str, np.ndarray] = {}
    if path.exists():
        z = np.load(path, allow_pickle=False)
        cached = dict(zip(z["keys"].tolist(), z["vecs"]))
    todo = [i for i, k in enumerate(keys) if k not in cached]
    if todo:
        log.info("embedding %d new texts for %s with %s", len(todo), app_key, emb.name)
        new = emb.encode([texts[i] for i in todo])
        for j, i in enumerate(todo):
            cached[keys[i]] = new[j]
        all_keys = list(cached)
        np.savez_compressed(path, keys=np.array(all_keys), vecs=np.stack([cached[k] for k in all_keys]))
    return np.stack([cached[k] for k in keys]).astype(np.float32)
