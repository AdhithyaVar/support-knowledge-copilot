"""
Extracts [chunk_id] citations from generated answer text.

LLMs following a citation-format instruction still deviate a meaningful
fraction of the time — parentheses instead of brackets, no marker at all —
flagged as a High risk in the pre-build audit. This parser tries a primary
pattern then a fallback, and degrades gracefully: if nothing matches, it
returns an empty list rather than raising, so the caller can treat the
answer as uncited instead of losing the whole response.
"""
from __future__ import annotations

import re

# chunk_id format is {source_stem}_{4-digit-index}, e.g. "getting_started_0004".
# The bracket bounds are what make the greedy inner group unambiguous even
# though source_stem itself may contain underscores.
_BRACKET_PATTERN = re.compile(r"\[([a-z0-9_]+_\d{4})\]")
_PAREN_PATTERN = re.compile(r"\(([a-z0-9_]+_\d{4})\)")


def extract_citations(text: str, valid_chunk_ids: set[str] | None = None) -> list[str]:
    """
    Returns a de-duplicated, order-preserving list of cited chunk_ids.
    If valid_chunk_ids is given, silently drops any citation not in that
    set — guards against the LLM hallucinating a chunk_id it was never
    shown.
    """
    found = _BRACKET_PATTERN.findall(text)
    if not found:
        found = _PAREN_PATTERN.findall(text)

    seen: set[str] = set()
    ordered_unique: list[str] = []
    for cid in found:
        if cid not in seen:
            seen.add(cid)
            ordered_unique.append(cid)

    if valid_chunk_ids is not None:
        ordered_unique = [cid for cid in ordered_unique if cid in valid_chunk_ids]

    return ordered_unique


def strip_citations(text: str) -> str:
    """Removes [chunk_id]/(chunk_id) markers — for citation-free display."""
    stripped = _BRACKET_PATTERN.sub("", text)
    stripped = _PAREN_PATTERN.sub("", stripped)
    return re.sub(r"\s{2,}", " ", stripped).strip()
