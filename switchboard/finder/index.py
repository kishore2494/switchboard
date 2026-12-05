"""Stage 1 of the Tool Finder: recall. Exact words (BM25) and meaning (embeddings), fused by rank.

Embeddings run locally (fastembed + ONNX, BAAI/bge-small-en-v1.5, ~70 MB, CPU). No API call, no
cost, and the vectors for the whole catalog are computed once and cached on disk.
In production this is pgvector or Qdrant; at 2,000 tools a numpy matrix answers in ~1 ms.
"""
from __future__ import annotations

import hashlib
import re
from functools import lru_cache

import numpy as np
from rank_bm25 import BM25Okapi

from .. import config
from ..catalog.enrich import STOP, singular

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-12-v2"   # cross-encoder, ~120 MB, CPU
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def tokenize(text: str) -> list[str]:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return [singular(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


@lru_cache
def _embedder():
    from fastembed import TextEmbedding
    return TextEmbedding(EMBED_MODEL, cache_dir=str(config.VAR / "models"))


@lru_cache
def _reranker():
    from fastembed.rerank.cross_encoder import TextCrossEncoder
    return TextCrossEncoder(RERANK_MODEL, cache_dir=str(config.VAR / "models"))


def rerank(query: str, texts: list[str]) -> list[float]:
    """Cross-encoder relevance: reads query and candidate together, so it gets verbs right
    ("which templates have I saved" -> list, not create) where bag-of-words and vectors blur."""
    return [float(x) for x in _reranker().rerank(query, texts, batch_size=32)]


def embed(texts: list[str], kind: str = "doc") -> np.ndarray:
    """Unit-length vectors. Document vectors are cached by content hash."""
    if kind == "query":
        vecs = np.array(list(_embedder().embed([QUERY_PREFIX + t for t in texts])), dtype=np.float32)
    else:
        key = hashlib.sha1(("\n".join(texts) + EMBED_MODEL).encode()).hexdigest()[:16]
        cache = config.VAR / "emb" / f"{key}.npy"
        if cache.exists():
            return np.load(cache)
        vecs = np.array(list(_embedder().embed(texts, batch_size=64)), dtype=np.float32)
        cache.parent.mkdir(exist_ok=True)
        np.save(cache, vecs)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    return vecs / np.maximum(norms, 1e-9)


class HybridIndex:
    """BM25 + vectors over catalog entries, fused with reciprocal rank fusion (RRF, k=60)."""

    def __init__(self, entries: list[dict], vectors: np.ndarray | None = None):
        self.entries = entries
        self.ids = [e["id"] for e in entries]
        self.pos = {i: n for n, i in enumerate(self.ids)}
        self.bm25 = BM25Okapi([tokenize(e["text"]) for e in entries])
        self.vectors = vectors if vectors is not None else embed([e["text"] for e in entries])

    def subset(self, keep_ids: set[str]) -> "HybridIndex":
        rows = [n for n, i in enumerate(self.ids) if i in keep_ids]
        return HybridIndex([self.entries[n] for n in rows], self.vectors[rows])

    # each search returns [(id, score)] best first
    def keyword(self, query: str, k: int = 30) -> list[tuple[str, float]]:
        scores = self.bm25.get_scores(tokenize(query))
        top = np.argsort(-scores)[:k]
        return [(self.ids[i], float(scores[i])) for i in top if scores[i] > 0]

    def semantic(self, query: str, k: int = 30, qvec: np.ndarray | None = None) -> list[tuple[str, float]]:
        q = qvec if qvec is not None else embed([query], kind="query")[0]
        sims = self.vectors @ q
        top = np.argsort(-sims)[:k]
        return [(self.ids[i], float(sims[i])) for i in top]

    def hybrid(self, queries: list[str], k: int = 30, rrf_k: int = 60, depth: int = 60,
               qvecs: list[np.ndarray] | None = None) -> list[tuple[str, float]]:
        """Each query runs both searches; every ranked list votes 1/(rrf_k + rank)."""
        fused: dict[str, float] = {}
        for n, q in enumerate(queries):
            if not q:
                continue
            qv = qvecs[n] if qvecs else None
            for ranked in (self.keyword(q, depth), self.semantic(q, depth, qv)):
                for rank, (i, _) in enumerate(ranked):
                    fused[i] = fused.get(i, 0.0) + 1.0 / (rrf_k + rank + 1)
        return sorted(fused.items(), key=lambda x: -x[1])[:k]
