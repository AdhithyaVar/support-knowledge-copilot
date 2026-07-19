"""
Sparse (lexical/keyword) retrieval via BM25.
"""
from __future__ import annotations


class SparseRetriever:
    def __init__(self, store):
        self.store = store

    def retrieve(self, query: str, top_k: int) -> list[dict]:
        """
        Returns [{chunk_id, score}, ...] ordered best-first.
        Raises RuntimeError with a clear message if BM25 hasn't been
        loaded/built yet — this is the failure mode flagged in the
        pre-build risk audit (silently falling back to dense-only was
        judged worse than an explicit crash here).
        """
        if self.store.bm25 is None:
            raise RuntimeError(
                "BM25 index not loaded. Call store.load_bm25() (on API startup) "
                "or store.build_bm25() (during ingestion) before retrieving."
            )
        tokens = query.lower().split()
        raw_scores = self.store.bm25.get_scores(tokens)
        ranked = sorted(
            zip(self.store.bm25_chunk_ids, raw_scores),
            key=lambda pair: pair[1],
            reverse=True,
        )
        return [{"chunk_id": cid, "score": float(score)} for cid, score in ranked[:top_k]]
