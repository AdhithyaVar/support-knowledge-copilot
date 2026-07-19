"""
Storage layer for both indexes.

Design decisions baked in here (from the pre-build gap analysis):
  - chunk_hash is used as the basis for change detection, enabling
    incremental ingestion instead of full teardown/rebuild every time.
  - BM25 has no native persistence, so we pickle the whole index
    (corpus + chunk_id mapping) next to the ChromaDB directory and
    reload it on API startup instead of silently losing the sparse
    index on every process restart.
"""
from __future__ import annotations

import pickle
from pathlib import Path

import chromadb
from rank_bm25 import BM25Okapi

from src.ingestion.chunker import Chunk


def _tokenize(text: str) -> list[str]:
    """Simple whitespace + lowercase tokenizer for BM25. Good enough —
    BM25 is a lexical/keyword signal, not a semantic one."""
    return text.lower().split()


class HybridStore:
    def __init__(self, chroma_persist_dir: str, bm25_index_path: str, embedding_model):
        self.chroma_persist_dir = chroma_persist_dir
        self.bm25_index_path = Path(bm25_index_path)
        self.embedding_model = embedding_model

        self.client = chromadb.PersistentClient(path=chroma_persist_dir)
        self.collection = self.client.get_or_create_collection(
            name="support_kb",
            metadata={"hnsw:space": "cosine"},
        )

        self.bm25: BM25Okapi | None = None
        self.bm25_chunk_ids: list[str] = []
        self.bm25_corpus_tokens: list[list[str]] = []

    # ---------- Dense (ChromaDB) ----------

    def upsert_dense(self, chunks: list[Chunk]) -> None:
        if not chunks:
            return
        texts = [c.text for c in chunks]
        embeddings = self.embedding_model.encode(
            texts, show_progress_bar=False, normalize_embeddings=True
        ).tolist()
        ids = [c.chunk_id for c in chunks]
        metadatas = [
            {
                "source": c.source,
                "section": c.section,
                "doc_type": c.doc_type,
                "chunk_hash": c.chunk_hash,
                "chunk_index": c.chunk_index,
            }
            for c in chunks
        ]
        # Chroma's upsert handles both insert and update by ID — this is
        # what makes re-running ingest.py idempotent and incremental.
        self.collection.upsert(
            ids=ids, embeddings=embeddings, documents=texts, metadatas=metadatas
        )

    def existing_chunk_hashes(self) -> dict[str, str]:
        """Returns {chunk_id: chunk_hash} for everything currently stored,
        used by ingest.py to skip unchanged chunks."""
        count = self.collection.count()
        if count == 0:
            return {}
        result = self.collection.get(include=["metadatas"])
        return {
            cid: meta.get("chunk_hash", "")
            for cid, meta in zip(result["ids"], result["metadatas"])
        }

    # ---------- Sparse (BM25) ----------

    def build_bm25(self, all_chunks: list[Chunk]) -> None:
        """Rebuild BM25 from the full chunk set. BM25 has no incremental
        update API, so this always rebuilds from all_chunks — cheap
        relative to re-embedding, since it's pure CPU tokenization."""
        self.bm25_chunk_ids = [c.chunk_id for c in all_chunks]
        self.bm25_corpus_tokens = [_tokenize(c.text) for c in all_chunks]
        self.bm25 = BM25Okapi(self.bm25_corpus_tokens)
        self._persist_bm25()

    def _persist_bm25(self) -> None:
        self.bm25_index_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.bm25_index_path, "wb") as f:
            pickle.dump(
                {
                    "chunk_ids": self.bm25_chunk_ids,
                    "corpus_tokens": self.bm25_corpus_tokens,
                },
                f,
            )

    def load_bm25(self) -> bool:
        """Load a previously persisted BM25 index. Returns True on success.
        Call this on API startup instead of rebuilding from scratch."""
        if not self.bm25_index_path.exists():
            return False
        with open(self.bm25_index_path, "rb") as f:
            data = pickle.load(f)
        self.bm25_chunk_ids = data["chunk_ids"]
        self.bm25_corpus_tokens = data["corpus_tokens"]
        self.bm25 = BM25Okapi(self.bm25_corpus_tokens)
        return True

    # ---------- Fetch by ID (used by retrieval + verification) ----------

    def get_chunks_by_ids(self, chunk_ids: list[str]) -> dict[str, dict]:
        if not chunk_ids:
            return {}
        result = self.collection.get(ids=chunk_ids, include=["documents", "metadatas"])
        out = {}
        for cid, doc, meta in zip(result["ids"], result["documents"], result["metadatas"]):
            out[cid] = {"text": doc, "metadata": meta}
        return out

    def count(self) -> int:
        return self.collection.count()
