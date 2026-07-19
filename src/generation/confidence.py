"""
Confidence scoring.

The original project spec described this as prose ("retrieval score +
citation support rate + completeness") with no formula — flagged as an
unimplementable gap in the pre-build audit. This module makes it concrete:
a weighted sum of three [0,1]-normalized signals, with weights and the
no-answer threshold both configurable in config.yaml (verification section)
rather than hardcoded.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ConfidenceBreakdown:
    retrieval_score: float
    citation_validity: float
    completeness: float
    final_score: float
    is_no_answer: bool


def compute_confidence(
    top_rerank_score: float | None,
    citation_verdicts: list,
    answer_signals_no_answer_phrase: bool,
    weights: dict,
    no_answer_threshold: float,
) -> ConfidenceBreakdown:
    """
    retrieval_score: the top reranked chunk's cross-encoder score (already
        sigmoid-normalized to [0,1] by CrossEncoderReranker). 0.0 if
        nothing was retrieved at all.

    citation_validity: fraction of citation verdicts that passed the NLI
        threshold, with two special cases:
          - If the answer explicitly signals no-answer, citations aren't
            applicable at all -> 1.0 (a correct abstention should not be
            penalized on an axis that doesn't apply to it).
          - If the answer made claims but cited NOTHING and did not signal
            no-answer, that is itself a citation-compliance failure (the
            system prompt requires a citation on every claim) -> 0.0, not
            a free pass. Defaulting this to 1.0 was an earlier design bug:
            it let a low-retrieval, zero-citation, non-abstaining answer
            score deceptively high confidence. Caught by
            test_no_citations_without_no_answer_phrase_is_penalized.

    completeness: 1.0 unless the model's own answer text contains the
        configured no-answer phrase, in which case 0.0. This is a cheap,
        reliable signal that avoids a second LLM call just to self-assess
        completeness.
    """
    retrieval_score = top_rerank_score if top_rerank_score is not None else 0.0

    if answer_signals_no_answer_phrase:
        citation_validity = 1.0
    elif not citation_verdicts:
        citation_validity = 0.0
    else:
        citation_validity = sum(1 for v in citation_verdicts if v.is_supported) / len(citation_verdicts)

    completeness = 0.0 if answer_signals_no_answer_phrase else 1.0

    final_score = (
        weights["retrieval_score"] * retrieval_score
        + weights["citation_validity"] * citation_validity
        + weights["completeness"] * completeness
    )

    return ConfidenceBreakdown(
        retrieval_score=retrieval_score,
        citation_validity=citation_validity,
        completeness=completeness,
        final_score=final_score,
        is_no_answer=final_score < no_answer_threshold,
    )
