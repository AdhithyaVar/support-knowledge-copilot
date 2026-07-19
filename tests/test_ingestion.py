"""
Phase 1 tests — loaders and chunker. No network/model dependency,
so these run anywhere, including CI.
"""
from pathlib import Path

import pytest

from src.ingestion.chunker import chunk_document
from src.ingestion.loaders import discover_documents, load_document

DOCS_DIR = Path(__file__).parent.parent / "docs"


def test_discover_documents_finds_all_docs():
    paths = discover_documents(DOCS_DIR, [".md", ".txt", ".pdf"])
    assert len(paths) == 7
    assert all(p.suffix == ".md" for p in paths)  # all synthetic docs are markdown


def test_load_document_extracts_title():
    doc = load_document(DOCS_DIR / "getting_started.md")
    assert doc.title == "Getting Started with Nexus Cloud"
    assert doc.doc_type == "markdown"
    assert len(doc.text) > 100


def test_chunk_ids_are_unique_across_full_corpus():
    paths = discover_documents(DOCS_DIR, [".md"])
    all_chunks = []
    for p in paths:
        doc = load_document(p)
        all_chunks.extend(chunk_document(doc, chunk_size=512, chunk_overlap=50))
    ids = [c.chunk_id for c in all_chunks]
    assert len(ids) == len(set(ids)), "Duplicate chunk_id found — collision in ID scheme"


def test_chunk_id_format_matches_spec():
    """chunk_id must be {source_stem}_{4-digit-index} — decided during pre-build gap analysis."""
    doc = load_document(DOCS_DIR / "billing_plans.md")
    chunks = chunk_document(doc, chunk_size=512, chunk_overlap=50)
    for c in chunks:
        assert "_" in c.chunk_id
        stem, idx = c.chunk_id.rsplit("_", 1)
        assert idx.isdigit() and len(idx) == 4


def test_no_chunk_exceeds_reasonable_size():
    """Guards against the fixed-size splitter failing silently on pathological input."""
    doc = load_document(DOCS_DIR / "troubleshooting.md")
    chunks = chunk_document(doc, chunk_size=512, chunk_overlap=50)
    for c in chunks:
        word_count = len(c.text.split())
        assert word_count < 600, f"Chunk {c.chunk_id} has {word_count} words — chunker failed to split"


def test_chunk_hash_is_deterministic():
    doc = load_document(DOCS_DIR / "changelog.md")
    chunks_a = chunk_document(doc, chunk_size=512, chunk_overlap=50)
    chunks_b = chunk_document(doc, chunk_size=512, chunk_overlap=50)
    assert [c.chunk_hash for c in chunks_a] == [c.chunk_hash for c in chunks_b]


def test_every_chunk_has_nonempty_text():
    paths = discover_documents(DOCS_DIR, [".md"])
    for p in paths:
        doc = load_document(p)
        chunks = chunk_document(doc, chunk_size=512, chunk_overlap=50)
        for c in chunks:
            assert c.text.strip(), f"Empty chunk found: {c.chunk_id}"
