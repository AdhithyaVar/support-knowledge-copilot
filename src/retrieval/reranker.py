"""
Cross-encoder scoring model.

This class is deliberately generic — it just scores (query_or_claim, text)
pairs — because it serves TWO roles in this project, per the pre-build
decision to avoid a second separate component:
  1. Phase 2: reranks fused RRF candidates down to the final top-k.
  2. Phase 3: scores (claim, cited_chunk) pairs as a proxy for entailment
     in the citation verifier.

BAAI/bge-reranker-base outputs raw (unbounded) relevance logits. We apply
a sigmoid to map them into [0, 1] so that:
  - reranking order is unaffected (sigmoid is monotonic), and
  - the citation verifier's entailment_threshold (0.5, from config.yaml)
    is meaningful and comparable across queries.
"""
from __future__ import annotations

import math

from sentence_transformers import CrossEncoder


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


class CrossEncoderReranker:
    def __init__(self, model_name: str, batch_size: int = 8):
        self.model = CrossEncoder(model_name)
        self.batch_size = batch_size

    def score(self, query_or_claim: str, texts: list[str]) -> list[float]:
        """Returns sigmoid-normalized relevance/entailment scores in [0, 1],
        one per text, in the same order as `texts`."""
        if not texts:
            return []
        pairs = [[query_or_claim, t] for t in texts]
        raw_scores = self.model.predict(pairs, batch_size=self.batch_size)
        return [_sigmoid(float(s)) for s in raw_scores]

    def rerank(self, query: str, candidates: list[dict], top_k: int) -> list[dict]:
        """
        candidates: list of dicts, each must have a "text" key.
        Adds "rerank_score" to each dict (mutates in place) and returns
        the top_k candidates sorted by rerank_score descending.
        """
        if not candidates:
            return []
        texts = [c["text"] for c in candidates]
        scores = self.score(query, texts)
        for c, s in zip(candidates, scores):
            c["rerank_score"] = s
        ranked = sorted(candidates, key=lambda c: c["rerank_score"], reverse=True)
        return ranked[:top_k]
