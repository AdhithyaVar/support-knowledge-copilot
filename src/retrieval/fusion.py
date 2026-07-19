"""
Reciprocal Rank Fusion.

RRF is chosen over score-normalization fusion (e.g. min-max scaling dense
cosine similarity and BM25 scores into a shared range and summing) because
dense and sparse scores live on fundamentally incompatible scales — cosine
similarity is bounded [-1,1] and roughly Gaussian, BM25 is unbounded and
heavily right-skewed. RRF sidesteps this entirely by using only rank
position, not raw score magnitude, which is what makes it robust as a
fusion method without per-query recalibration.
"""
from __future__ import annotations


def reciprocal_rank_fusion(
    ranked_lists: list[tuple[list[str], float]],
    k: int = 60,
) -> list[tuple[str, float]]:
    """
    ranked_lists: list of (ordered_chunk_ids, weight) pairs. Each list is
                  assumed best-first (rank 1 = first element).
    k: RRF constant. 60 is the standard value from the original RRF paper;
       higher k flattens the influence of top ranks, lower k sharpens it.

    Returns (chunk_id, fused_score) pairs sorted descending by score.
    A chunk_id missing from a given list contributes 0 from that list —
    it is not penalized beyond simply not receiving that list's boost.
    """
    scores: dict[str, float] = {}
    for ordered_ids, weight in ranked_lists:
        for rank, chunk_id in enumerate(ordered_ids, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + weight * (1.0 / (k + rank))
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)
