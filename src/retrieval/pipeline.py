"""
Hybrid retrieval pipeline: dense + sparse candidates -> RRF fusion ->
cross-encoder rerank -> final top-k.

Supports three strategies so eval.py can produce a reproducible dense-vs-hybrid
comparison using the *identical* pipeline code path, differing only in which
candidate lists feed the fusion step — this was flagged as a methodology gap
in the pre-build audit (an ad-hoc "dense-only" implementation would risk
comparing apples to oranges).

Structured JSON logging of per-query retrieval scores is emitted here, not
deferred to Phase 5, per the observability gap flagged in the pre-build audit —
debugging retrieval quality requires per-chunk dense/sparse/RRF/rerank scores,
and bolting that on later means re-running everything to get visibility.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from src.retrieval.dense import DenseRetriever
from src.retrieval.fusion import reciprocal_rank_fusion
from src.retrieval.reranker import CrossEncoderReranker
from src.retrieval.sparse import SparseRetriever

logger = logging.getLogger("retrieval")

# Candidates handed to the cross-encoder are capped regardless of how many
# unique chunks come out of fusion — reranking 40+ candidates when only
# rerank_top_k are ever kept wastes latency for no accuracy benefit.
_MAX_RERANK_CANDIDATES = 20


@dataclass
class RetrievedChunk:
    chunk_id: str
    text: str
    section: str
    source: str
    dense_rank: int | None
    sparse_rank: int | None
    rrf_score: float
    rerank_score: float | None = None


class HybridRetrievalPipeline:
    def __init__(self, store, embedding_model, config: dict, reranker: CrossEncoderReranker | None = None):
        r_cfg = config["retrieval"]
        self.store = store
        self.dense_top_k = r_cfg["dense_top_k"]
        self.sparse_top_k = r_cfg["sparse_top_k"]
        self.rrf_k = r_cfg["rrf_k"]
        self.rrf_weights = r_cfg["rrf_weights"]
        self.rerank_top_k = r_cfg["rerank_top_k"]

        self.dense_retriever = DenseRetriever(store, embedding_model)
        self.sparse_retriever = SparseRetriever(store)
        self.reranker = reranker  # caller-supplied: expensive to load, so shared across queries

        self.log_scores = config.get("logging", {}).get("log_retrieval_scores", True)

    def retrieve(self, query: str, strategy: str = "hybrid") -> list[RetrievedChunk]:
        """
        strategy: "hybrid" | "dense_only" | "sparse_only"
        """
        if strategy not in ("hybrid", "dense_only", "sparse_only"):
            raise ValueError(f"Unknown strategy '{strategy}'. Use hybrid | dense_only | sparse_only.")

        dense_results = (
            self.dense_retriever.retrieve(query, self.dense_top_k)
            if strategy in ("hybrid", "dense_only")
            else []
        )
        sparse_results = (
            self.sparse_retriever.retrieve(query, self.sparse_top_k)
            if strategy in ("hybrid", "sparse_only")
            else []
        )

        dense_ids = [r["chunk_id"] for r in dense_results]
        sparse_ids = [r["chunk_id"] for r in sparse_results]

        if strategy == "dense_only":
            ranked_lists = [(dense_ids, 1.0)]
        elif strategy == "sparse_only":
            ranked_lists = [(sparse_ids, 1.0)]
        else:
            ranked_lists = [
                (dense_ids, self.rrf_weights["dense"]),
                (sparse_ids, self.rrf_weights["sparse"]),
            ]

        fused = reciprocal_rank_fusion(ranked_lists, k=self.rrf_k)
        candidate_ids = [cid for cid, _ in fused[:_MAX_RERANK_CANDIDATES]]

        chunk_data = self.store.get_chunks_by_ids(candidate_ids)
        dense_rank_map = {cid: i + 1 for i, cid in enumerate(dense_ids)}
        sparse_rank_map = {cid: i + 1 for i, cid in enumerate(sparse_ids)}
        rrf_score_map = dict(fused)

        candidates = []
        for cid in candidate_ids:
            data = chunk_data.get(cid)
            if not data:
                # Defensive: chunk_id present in an index but missing from the
                # store itself — indicates dense/sparse indexes have drifted
                # out of sync. Skip rather than crash the whole query.
                logger.warning(json.dumps({"event": "missing_chunk_data", "chunk_id": cid}))
                continue
            candidates.append(
                {
                    "chunk_id": cid,
                    "text": data["text"],
                    "section": data["metadata"].get("section", ""),
                    "source": data["metadata"].get("source", ""),
                    "dense_rank": dense_rank_map.get(cid),
                    "sparse_rank": sparse_rank_map.get(cid),
                    "rrf_score": rrf_score_map.get(cid, 0.0),
                }
            )

        if self.reranker and candidates:
            final = self.reranker.rerank(query, candidates, top_k=self.rerank_top_k)
        else:
            final = candidates[: self.rerank_top_k]

        result = [
            RetrievedChunk(
                chunk_id=c["chunk_id"],
                text=c["text"],
                section=c["section"],
                source=c["source"],
                dense_rank=c["dense_rank"],
                sparse_rank=c["sparse_rank"],
                rrf_score=c["rrf_score"],
                rerank_score=c.get("rerank_score"),
            )
            for c in final
        ]

        if self.log_scores:
            logger.info(
                json.dumps(
                    {
                        "event": "retrieval",
                        "query": query,
                        "strategy": strategy,
                        "dense_candidates": len(dense_ids),
                        "sparse_candidates": len(sparse_ids),
                        "fused_candidates": len(fused),
                        "final_ranking": [
                            {
                                "chunk_id": c.chunk_id,
                                "dense_rank": c.dense_rank,
                                "sparse_rank": c.sparse_rank,
                                "rrf_score": round(c.rrf_score, 5),
                                "rerank_score": round(c.rerank_score, 5)
                                if c.rerank_score is not None
                                else None,
                            }
                            for c in result
                        ],
                    }
                )
            )

        return result
