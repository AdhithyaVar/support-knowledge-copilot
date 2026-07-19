"""
Phase 3 tests — citation parsing and confidence scoring. Pure logic, no
network/model dependency. LLM generation and NLI verification (which need
a live Groq/Ollama connection and the cross-encoder model) are validated
manually via answer.py rather than in this suite.
"""
from src.generation.citation_parser import extract_citations, strip_citations
from src.generation.confidence import compute_confidence
from src.generation.verifier import CitationVerdict, split_into_claims


# ---------- citation_parser ----------


def test_extracts_standard_bracket_citation():
    text = "Free plan allows 2 sources [getting_started_0004]."
    assert extract_citations(text) == ["getting_started_0004"]


def test_extracts_multiple_distinct_citations_in_order():
    text = "Rate limit is 10/min [api_reference_0002] and timeout is 30s [api_reference_0003]."
    assert extract_citations(text) == ["api_reference_0002", "api_reference_0003"]


def test_deduplicates_repeated_citation():
    text = "Free plan [getting_started_0004] allows 2 sources and caches 1hr [getting_started_0004]."
    assert extract_citations(text) == ["getting_started_0004"]


def test_falls_back_to_parens_when_no_brackets_present():
    text = "Free plan supports 2 data sources (getting_started_0004)."
    assert extract_citations(text) == ["getting_started_0004"]


def test_returns_empty_list_for_uncited_text():
    text = "I couldn't find this in the documentation."
    assert extract_citations(text) == []


def test_filters_hallucinated_chunk_id_not_in_valid_set():
    text = "Claim one [made_up_chunk_9999] and claim two [api_reference_0002]."
    result = extract_citations(text, valid_chunk_ids={"api_reference_0002"})
    assert result == ["api_reference_0002"]


def test_handles_long_multiword_source_stem():
    text = "See [getting_started_with_nexus_cloud_0004] for details."
    assert extract_citations(text) == ["getting_started_with_nexus_cloud_0004"]


def test_strip_citations_removes_brackets_and_extra_whitespace():
    text = "Free plan allows 2 sources [getting_started_0004]."
    stripped = strip_citations(text)
    assert "[" not in stripped and "]" not in stripped


# ---------- confidence ----------

_WEIGHTS = {"retrieval_score": 0.4, "citation_validity": 0.4, "completeness": 0.2}
_THRESHOLD = 0.35


def test_strong_answer_scores_high_confidence():
    verdicts = [
        CitationVerdict("c1", "claim1", 0.9, True, threshold_used=0.65),
        CitationVerdict("c2", "claim2", 0.8, True, threshold_used=0.65),
    ]
    result = compute_confidence(0.85, verdicts, False, _WEIGHTS, _THRESHOLD)
    assert not result.is_no_answer
    assert result.final_score > 0.8


def test_one_false_citation_lowers_confidence_below_all_valid():
    verdicts_good = [
        CitationVerdict("c1", "c", 0.9, True, threshold_used=0.65),
        CitationVerdict("c2", "c", 0.8, True, threshold_used=0.65),
    ]
    verdicts_mixed = [
        CitationVerdict("c1", "c", 0.9, True, threshold_used=0.65),
        CitationVerdict("c2", "c", 0.2, False, threshold_used=0.65),
    ]
    good = compute_confidence(0.85, verdicts_good, False, _WEIGHTS, _THRESHOLD)
    mixed = compute_confidence(0.85, verdicts_mixed, False, _WEIGHTS, _THRESHOLD)
    assert mixed.final_score < good.final_score


def test_correct_abstention_does_not_get_penalized_on_citation_axis():
    result = compute_confidence(0.1, [], True, _WEIGHTS, _THRESHOLD)
    assert result.citation_validity == 1.0


def test_zero_citations_without_no_answer_phrase_is_penalized_not_rewarded():
    """
    Regression test for a real bug caught during development: a low-retrieval,
    zero-citation answer that does NOT explicitly abstain must not receive a
    free pass on citation_validity — that previously let a bad answer score
    deceptively high confidence.
    """
    result = compute_confidence(0.3, [], False, _WEIGHTS, _THRESHOLD)
    assert result.citation_validity == 0.0
    assert result.is_no_answer


def test_nothing_retrieved_hits_no_answer_floor():
    result = compute_confidence(None, [], False, _WEIGHTS, _THRESHOLD)
    assert result.retrieval_score == 0.0
    assert result.is_no_answer


def test_confidence_weights_sum_to_final_score_exactly():
    verdicts = [CitationVerdict("c1", "c", 0.9, True, threshold_used=0.65)]
    result = compute_confidence(0.6, verdicts, False, _WEIGHTS, _THRESHOLD)
    expected = _WEIGHTS["retrieval_score"] * 0.6 + _WEIGHTS["citation_validity"] * 1.0 + _WEIGHTS["completeness"] * 1.0
    assert abs(result.final_score - expected) < 1e-9


# ---------- verifier (claim-splitting only — NLI scoring needs the model) ----------


def test_split_into_claims_separates_sentences():
    text = "The Free plan allows 2 sources. Query timeout is 30 seconds."
    claims = split_into_claims(text)
    assert len(claims) == 2
    assert claims[0].startswith("The Free plan")
    assert claims[1].startswith("Query timeout")


def test_split_into_claims_handles_single_sentence():
    text = "I couldn't find this in the documentation."
    claims = split_into_claims(text)
    assert claims == ["I couldn't find this in the documentation."]
