"""
Pure metric functions for the eval suite. No model/network dependency —
fully unit-testable in isolation from actual retrieval quality.

Design decision from the pre-build audit: ground truth is expressed as
(expected_source_files, expected_answer_contains) rather than hardcoded
chunk_ids. chunk_ids are an implementation detail of the chunker (auto-
generated as {source_stem}_{index:04d}); hardcoding them in eval data
would make the eval brittle to any chunking retune, and wrong guesses
would look like retrieval failures when they're actually eval-data bugs.
Matching on (source file + content substring) ties correctness to what
actually matters — was the right information found — independent of how
it happened to get chunked.
"""
from __future__ import annotations

import os


def chunk_matches_expectation(
    chunk_source: str,
    chunk_text: str,
    expected_source_files: list[str],
    expected_answer_contains: list[str],
) -> bool:
    """
    A retrieved chunk counts as a match if it satisfies BOTH constraints
    that are actually specified (an empty constraint list means "don't
    check this dimension", not "must be empty").
    """
    source_ok = True
    if expected_source_files:
        chunk_filename = os.path.basename(chunk_source)
        source_ok = chunk_filename in expected_source_files

    content_ok = True
    if expected_answer_contains:
        lowered = chunk_text.lower()
        content_ok = any(phrase.lower() in lowered for phrase in expected_answer_contains)

    return source_ok and content_ok


def hit_at_k(retrieved_chunks: list, expected_source_files: list[str], expected_answer_contains: list[str]) -> bool:
    """retrieved_chunks: list of dicts/objects exposing .source/.text (or ['source']/['text'])."""
    for chunk in retrieved_chunks:
        source = chunk.source if hasattr(chunk, "source") else chunk["source"]
        text = chunk.text if hasattr(chunk, "text") else chunk["text"]
        if chunk_matches_expectation(source, text, expected_source_files, expected_answer_contains):
            return True
    return False


def reciprocal_rank(retrieved_chunks: list, expected_source_files: list[str], expected_answer_contains: list[str]) -> float:
    for rank, chunk in enumerate(retrieved_chunks, start=1):
        source = chunk.source if hasattr(chunk, "source") else chunk["source"]
        text = chunk.text if hasattr(chunk, "text") else chunk["text"]
        if chunk_matches_expectation(source, text, expected_source_files, expected_answer_contains):
            return 1.0 / rank
    return 0.0


def answer_contains_expected(answer_text: str, expected_answer_contains: list[str]) -> bool:
    """Vacuously True when nothing is specified — used for ambiguous/unanswerable
    questions where a fixed correctness phrase doesn't apply."""
    if not expected_answer_contains:
        return True
    lowered = answer_text.lower()
    return any(phrase.lower() in lowered for phrase in expected_answer_contains)
