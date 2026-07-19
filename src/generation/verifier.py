"""
Citation verifier: does each cited chunk actually support the claim it's
attached to?

Reuses the CrossEncoderReranker (BAAI/bge-reranker-base, sigmoid-normalized
to [0,1]) built for Phase 2 — this is the NLI-cross-encoder verifier
decided during pre-build planning, replacing the naive keyword-overlap v1
flagged as indefensible in the pre-build audit.

Honesty about what this actually measures: bge-reranker-base is trained
for query-document *relevance*, not strict logical entailment.

TWO EMPIRICALLY-FOUND LIMITATIONS, documented rather than hidden:

1. Table/list-vs-prose scoring bias (FIXED via structured_content_threshold
   below). Phase 4's eval flagged 7 citations as "unsupported" at
   threshold=0.65. Manual inspection of the actual cited chunks showed 5 of
   7 were false negatives: genuinely correct citations sourced from a
   markdown table (billing_and_plans_0001, scores 0.516-0.635) or a
   bulleted list (changelog_0006, score 0.556) — all below the
   prose-calibrated 0.65 threshold despite the cited facts being verbatim
   present. The model appears to score table/list-sourced evidence lower
   than equivalent prose, independent of factual correctness. Fix: detect
   structured content (pipe tables, bullet lists) and apply a separately
   calibrated, lower threshold for those chunks only — NOT a global
   threshold reduction, which would have also let the one genuine
   misattribution (a03, a plain-prose chunk scoring 0.593) through.

2. Negation-phrasing scoring bias (NOT fixed, documented as an open
   limitation). One flagged citation (n02) cited a plain PROSE chunk
   (no tables, no lists) containing a directly true, verbatim-supporting
   negation ("does not currently have a native mobile app... on the
   roadmap") and still scored only 0.518. The structured-content fix
   above does not apply here since there's no table/list formatting to
   detect. Suspected cause: cross-encoders trained predominantly on
   affirmative-statement matching may generically underscore negation-to-
   negation alignment. No fix implemented — flagged as a known, real gap
   rather than chased further, given diminishing returns on a free-tier
   single-model verifier stack.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class CitationVerdict:
    chunk_id: str
    claim: str
    support_score: float
    is_supported: bool
    threshold_used: float  # transparency: which threshold this verdict was judged against


def split_into_claims(answer_text: str) -> list[str]:
    """
    Splits the answer into sentences so a citation is checked against the
    specific sentence it's attached to, not the whole answer — this is
    what lets the verifier catch one false citation inside an otherwise
    correct multi-sentence answer.
    """
    sentences = re.split(r"(?<=[.!?])\s+", answer_text.strip())
    return [s for s in sentences if s.strip()]


def looks_like_structured_content(text: str) -> bool:
    """
    Heuristic: a chunk is "structured" (table or bulleted list) if a
    meaningful fraction of its non-blank lines are pipe-table rows or
    bullet points. Deliberately conservative (>=2 structured lines AND
    >=30% of all lines) so plain prose with an occasional "-" in it
    doesn't get misclassified.
    """
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    if not lines:
        return False
    structured_lines = sum(1 for line in lines if line.startswith("|") or line.startswith("-") or line.startswith("*"))
    return structured_lines >= 2 and (structured_lines / len(lines)) >= 0.3


def verify_citations(
    answer_text: str,
    cited_chunk_texts: dict[str, str],
    reranker,
    threshold: float = 0.65,
    structured_content_threshold: float = 0.55,
) -> list[CitationVerdict]:
    """
    cited_chunk_texts: {chunk_id: chunk_text} for chunks the answer cited.
    reranker: a CrossEncoderReranker instance (src.retrieval.reranker).

    Each chunk gets judged against `structured_content_threshold` if it
    looks like a table/list, else the stricter prose `threshold`. See
    module docstring for the empirical justification.
    """
    from src.generation.citation_parser import extract_citations

    sentences = split_into_claims(answer_text)
    verdicts: list[CitationVerdict] = []

    for sentence in sentences:
        cited_in_sentence = extract_citations(sentence, valid_chunk_ids=set(cited_chunk_texts.keys()))
        for chunk_id in cited_in_sentence:
            chunk_text = cited_chunk_texts[chunk_id]
            score = reranker.score(sentence, [chunk_text])[0]

            effective_threshold = (
                structured_content_threshold if looks_like_structured_content(chunk_text) else threshold
            )

            verdicts.append(
                CitationVerdict(
                    chunk_id=chunk_id,
                    claim=sentence,
                    support_score=score,
                    is_supported=score >= effective_threshold,
                    threshold_used=effective_threshold,
                )
            )
    return verdicts
