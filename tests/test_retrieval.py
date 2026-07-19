"""
Phase 2 tests — RRF fusion math. No network/model dependency, runs anywhere.
Dense/sparse/reranker components require a live store + downloaded models,
so they're validated manually via retrieve.py rather than in this suite.
"""
from src.retrieval.fusion import reciprocal_rank_fusion


def test_items_in_both_lists_outrank_single_list_items():
    dense = ["a", "b", "c"]
    sparse = ["b", "a", "d"]
    fused = reciprocal_rank_fusion([(dense, 0.5), (sparse, 0.5)], k=60)
    fused_ids = [cid for cid, _ in fused]
    assert set(fused_ids[:2]) == {"a", "b"}


def test_zero_weight_list_contributes_nothing():
    dense = ["a", "b"]
    sparse = ["c", "d"]
    fused = reciprocal_rank_fusion([(dense, 1.0), (sparse, 0.0)], k=60)
    scores = dict(fused)
    assert scores["c"] == 0.0
    assert scores["d"] == 0.0
    assert scores["a"] > 0


def test_empty_ranked_list_returns_empty_result():
    assert reciprocal_rank_fusion([([], 1.0)], k=60) == []


def test_presence_in_two_lists_scores_higher_than_presence_in_one():
    fused_both = reciprocal_rank_fusion([(["a"], 0.5), (["a"], 0.5)], k=60)
    fused_single = reciprocal_rank_fusion([(["a"], 0.5)], k=60)
    assert dict(fused_both)["a"] > dict(fused_single)["a"]


def test_earlier_rank_scores_higher_within_single_list():
    fused = reciprocal_rank_fusion([(["x", "y", "z"], 1.0)], k=60)
    assert fused[0][0] == "x"
    assert fused[-1][0] == "z"


def test_result_is_sorted_descending():
    fused = reciprocal_rank_fusion(
        [(["a", "b", "c"], 0.6), (["c", "a", "b"], 0.4)], k=60
    )
    scores = [s for _, s in fused]
    assert scores == sorted(scores, reverse=True)


def test_higher_k_flattens_score_differences():
    """Larger k reduces the score gap between rank 1 and rank 2 —
    this is the documented behavior of RRF's k constant."""
    low_k = reciprocal_rank_fusion([(["a", "b"], 1.0)], k=1)
    high_k = reciprocal_rank_fusion([(["a", "b"], 1.0)], k=1000)
    low_k_gap = dict(low_k)["a"] - dict(low_k)["b"]
    high_k_gap = dict(high_k)["a"] - dict(high_k)["b"]
    assert low_k_gap > high_k_gap
