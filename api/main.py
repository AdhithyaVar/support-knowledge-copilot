"""
FastAPI service exposing the RAG pipeline.

POST /query  -> {answer, citations, citation_valid, confidence, unverified, is_no_answer, retrieved_chunk_ids}
GET  /health -> {"status": "ok", ...diagnostics}

Models, the ChromaDB/BM25 store, and the LLM client are all loaded ONCE at
startup (FastAPI lifespan), not per-request — loading a SentenceTransformer
and a CrossEncoder on every request would make each query take as long as
the first cold-start call in the earlier CLI scripts (~5-10s of model
loading) instead of the sub-second inference it should be.

If GROQ_API_KEY is missing, the API still starts (so /health and retrieval-
only debugging work), but /query returns a clear 503 rather than crashing
the whole process at startup — fail loud at the point of use, not at import.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import yaml
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sentence_transformers import SentenceTransformer

from src.generation.llm_client import LLMClient
from src.generation.pipeline import AnswerGenerationPipeline
from src.ingestion.storage import HybridStore
from src.retrieval.pipeline import HybridRetrievalPipeline
from src.retrieval.reranker import CrossEncoderReranker

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("api")


def load_config(config_path: str = "config.yaml") -> dict:
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


class AppState:
    """Holds everything loaded once at startup, shared across requests.
    Plain object (not a FastAPI dependency-injection system) so tests can
    monkeypatch these attributes directly without triggering full startup."""

    config: dict = {}
    store: HybridStore | None = None
    retrieval_pipeline: HybridRetrievalPipeline | None = None
    generation_pipeline: AnswerGenerationPipeline | None = None
    llm_error: str | None = None


state = AppState()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    logger.info("Loading config...")
    state.config = load_config()
    ing_cfg = state.config["ingestion"]
    ret_cfg = state.config["retrieval"]

    logger.info(f"Loading embedding model {ing_cfg['embedding_model']}...")
    embedding_model = SentenceTransformer(ing_cfg["embedding_model"])

    logger.info(f"Loading cross-encoder reranker {ret_cfg['reranker_model']}...")
    reranker = CrossEncoderReranker(ret_cfg["reranker_model"], batch_size=ret_cfg["reranker_batch_size"])

    logger.info("Opening ChromaDB + BM25 store...")
    state.store = HybridStore(ing_cfg["chroma_persist_dir"], ing_cfg["bm25_index_path"], embedding_model)
    if state.store.count() == 0:
        raise RuntimeError(
            "ChromaDB is empty. Run `python ingest.py --source docs/ --rebuild` "
            "before starting the API."
        )
    if not state.store.load_bm25():
        raise RuntimeError("BM25 index not found on disk. Run ingest.py first.")

    state.retrieval_pipeline = HybridRetrievalPipeline(
        state.store, embedding_model, state.config, reranker=reranker
    )

    try:
        llm_client = LLMClient(state.config)
        state.generation_pipeline = AnswerGenerationPipeline(
            state.retrieval_pipeline, llm_client, reranker, state.config
        )
        state.llm_error = None
        logger.info(f"LLM provider ready: {llm_client.provider}")
    except RuntimeError as e:
        state.generation_pipeline = None
        state.llm_error = str(e)
        logger.warning(f"LLM client not available: {e}")

    logger.info("Startup complete.")
    yield
    logger.info("Shutting down.")


app = FastAPI(title="Support Knowledge Copilot", lifespan=lifespan)


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, description="The user's question")
    strategy: str = Field(default="hybrid", description="hybrid | dense_only | sparse_only")


class CitationVerdictOut(BaseModel):
    chunk_id: str
    claim: str
    support_score: float
    is_supported: bool
    threshold_used: float


class QueryResponse(BaseModel):
    answer: str
    citations: list[str]
    citation_valid: list[CitationVerdictOut]
    confidence: float
    unverified: list[str]
    is_no_answer: bool
    retrieved_chunk_ids: list[str]


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest) -> QueryResponse:
    if state.generation_pipeline is None:
        raise HTTPException(
            status_code=503,
            detail=f"LLM provider unavailable: {state.llm_error}. Set GROQ_API_KEY and restart the API.",
        )
    if req.strategy not in ("hybrid", "dense_only", "sparse_only"):
        raise HTTPException(status_code=400, detail="strategy must be one of: hybrid, dense_only, sparse_only")

    try:
        response = state.generation_pipeline.answer(req.question, strategy=req.strategy)
    except Exception as e:
        logger.exception("Generation failed")
        raise HTTPException(status_code=500, detail=f"Generation failed: {e}")

    return QueryResponse(
        answer=response.answer,
        citations=response.citations,
        citation_valid=response.citation_valid,
        confidence=response.confidence_score,
        unverified=response.unverified_claims,
        is_no_answer=response.is_no_answer,
        retrieved_chunk_ids=response.retrieved_chunk_ids,
    )


@app.get("/health")
def health() -> dict:
    chroma_count = state.store.count() if state.store is not None else 0
    return {
        "status": "ok",
        "chroma_chunk_count": chroma_count,
        "bm25_loaded": state.store.bm25 is not None if state.store is not None else False,
        "llm_provider_ready": state.generation_pipeline is not None,
        "llm_error": state.llm_error,
    }
