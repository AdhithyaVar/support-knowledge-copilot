"""
Dense (semantic) retrieval via ChromaDB.
"""
from __future__ import annotations


class DenseRetriever:
    def __init__(self, store, embedding_model):
        self.store = store
        self.embedding_model = embedding_model

    def retrieve(self, query: str, top_k: int) -> list[dict]:
        """
        Returns [{chunk_id, distance}, ...] ordered best-first.
        distance is cosine distance (lower = more similar) since the
        ChromaDB collection was created with hnsw:space=cosine — kept
        for logging/debugging, not used by RRF fusion (rank-only).
        """
        query_embedding = self.embedding_model.encode(
            [query], normalize_embeddings=True
        ).tolist()
        result = self.store.collection.query(
            query_embeddings=query_embedding,
            n_results=top_k,
            include=["distances"],
        )
        ids = result["ids"][0] if result["ids"] else []
        distances = result["distances"][0] if result["distances"] else []
        return [{"chunk_id": cid, "distance": dist} for cid, dist in zip(ids, distances)]
