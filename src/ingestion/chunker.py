"""
Hybrid chunker: splits documents along Markdown heading boundaries first
(so a chunk never straddles two topics), then applies fixed-size
sub-splitting with overlap to any section that's still too large.

This solves the classic RAG chunking problem: naive fixed-size chunking
cuts a table or a numbered list in half; naive heading-only chunking
produces a single 4,000-token chunk for a long section that dense
retrieval then handles poorly.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from src.ingestion.loaders import LoadedDocument

# Rough tokens-per-word heuristic. Good enough for chunk sizing —
# we are not billing on token count, just controlling chunk granularity.
_WORDS_PER_TOKEN = 0.75


@dataclass
class Chunk:
    chunk_id: str
    text: str
    source: str
    section: str
    doc_type: str
    chunk_index: int
    chunk_hash: str = field(default="")

    def __post_init__(self):
        if not self.chunk_hash:
            self.chunk_hash = hashlib.sha256(self.text.encode("utf-8")).hexdigest()[:12]


def _estimate_tokens(text: str) -> int:
    words = len(text.split())
    return int(words / _WORDS_PER_TOKEN)


def _split_by_headings(text: str) -> list[tuple[str, str]]:
    """
    Split markdown text into (heading, section_text) pairs using ## or ###
    boundaries. Content before the first heading is kept as ("", text).
    """
    lines = text.split("\n")
    sections: list[tuple[str, list[str]]] = []
    current_heading = ""
    current_lines: list[str] = []

    heading_pattern = re.compile(r"^(#{1,3})\s+(.+)$")

    for line in lines:
        m = heading_pattern.match(line)
        if m and len(m.group(1)) >= 2:  # ## or ### — not the top-level H1 title
            if current_lines:
                sections.append((current_heading, current_lines))
            current_heading = m.group(2).strip()
            current_lines = [line]
        else:
            current_lines.append(line)

    if current_lines:
        sections.append((current_heading, current_lines))

    return [(h, "\n".join(lines).strip()) for h, lines in sections if "\n".join(lines).strip()]


def _fixed_size_split(text: str, chunk_size: int, overlap: int) -> list[str]:
    """
    Split text into overlapping windows measured in words (proxy for tokens).
    Splits on sentence boundaries where possible to avoid mid-sentence cuts.
    """
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0

    target_words = int(chunk_size * _WORDS_PER_TOKEN)
    overlap_words = int(overlap * _WORDS_PER_TOKEN)

    for sent in sentences:
        sent_words = len(sent.split())
        if current_tokens + sent_words > target_words and current:
            chunks.append(" ".join(current))
            # carry overlap_words worth of trailing sentences into next chunk
            overlap_buf: list[str] = []
            wc = 0
            for s in reversed(current):
                wc += len(s.split())
                overlap_buf.insert(0, s)
                if wc >= overlap_words:
                    break
            current = overlap_buf
            current_tokens = sum(len(s.split()) for s in current)
        current.append(sent)
        current_tokens += sent_words

    if current:
        chunks.append(" ".join(current))

    return [c.strip() for c in chunks if c.strip()]


def chunk_document(
    doc: LoadedDocument,
    chunk_size: int = 512,
    chunk_overlap: int = 50,
) -> list[Chunk]:
    """
    Hybrid chunking: heading-based split, then fixed-size sub-split for
    any section exceeding chunk_size tokens.
    """
    source_stem = doc.title.lower().replace(" ", "_")
    source_stem = re.sub(r"[^a-z0-9_]", "", source_stem)[:40] or "doc"

    sections = _split_by_headings(doc.text)
    if not sections:
        sections = [("", doc.text)]

    chunks: list[Chunk] = []
    idx = 0
    for heading, section_text in sections:
        if _estimate_tokens(section_text) <= chunk_size:
            pieces = [section_text]
        else:
            pieces = _fixed_size_split(section_text, chunk_size, chunk_overlap)

        for piece in pieces:
            chunk_id = f"{source_stem}_{idx:04d}"
            chunks.append(
                Chunk(
                    chunk_id=chunk_id,
                    text=piece,
                    source=doc.source_path,
                    section=heading or doc.title,
                    doc_type=doc.doc_type,
                    chunk_index=idx,
                )
            )
            idx += 1

    return chunks
