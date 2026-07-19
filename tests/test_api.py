"""
Tests the FastAPI /query and /health contract by monkeypatching api.main.state
directly, bypassing the real lifespan (which loads real models and needs a
live ChromaDB + Groq key). This validates the request/response schema and
routing logic in isolation — the actual pipeline behavior is already covered
by the manual CLI runs (answer.py, eval.py) against real data.
"""
from dataclasses import dataclass, field

from fastapi.testclient import TestClient

import api.main as main_module


@dataclass
class FakeRAGResponse:
    answer: str
    citations: list
    citation_valid: list
    confidence_score: float
    unverified_claims: list
    retrieved_chunk_ids: list = field(default_factory=list)
    is_no_answer: bool = False


class FakeGenerationPipeline:
    def __init__(self, canned_response: FakeRAGResponse):
        self.canned_response = canned_response

    def answer(self, question: str, strategy: str = "hybrid"):
        return self.canned_response


class FakeStore:
    def __init__(self, count: int = 72, bm25_loaded: bool = True):
        self._count = count
        self.bm25 = object() if bm25_loaded else None

    def count(self):
        return self._count


def _client_without_lifespan():
    """TestClient without the `with` context manager does not trigger
    lifespan startup/shutdown — this lets us test routes against
    monkeypatched state without loading real models."""
    return TestClient(main_module.app)


def test_health_reports_ok_and_diagnostics():
    main_module.state.store = FakeStore(count=72, bm25_loaded=True)
    main_module.state.generation_pipeline = FakeGenerationPipeline(
        FakeRAGResponse("irrelevant", [], [], 0.9, [])
    )
    main_module.state.llm_error = None

    client = _client_without_lifespan()
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["chroma_chunk_count"] == 72
    assert body["bm25_loaded"] is True
    assert body["llm_provider_ready"] is True


def test_query_returns_full_response_shape():
    fake_response = FakeRAGResponse(
        answer="The Free plan allows up to 2 data sources.",
        citations=["getting_started_0004"],
        citation_valid=[
            {"chunk_id": "getting_started_0004", "claim": "The Free plan allows up to 2 data sources.",
             "support_score": 0.85, "is_supported": True, "threshold_used": 0.65}
        ],
        confidence_score=0.89,
        unverified_claims=[],
        retrieved_chunk_ids=["getting_started_0004", "billing_plans_0001"],
        is_no_answer=False,
    )
    main_module.state.generation_pipeline = FakeGenerationPipeline(fake_response)
    main_module.state.store = FakeStore()

    client = _client_without_lifespan()
    resp = client.post("/query", json={"question": "How many data sources on Free?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"] == fake_response.answer
    assert body["citations"] == ["getting_started_0004"]
    assert body["confidence"] == 0.89
    assert body["is_no_answer"] is False
    assert len(body["citation_valid"]) == 1
    assert body["citation_valid"][0]["is_supported"] is True
    assert body["retrieved_chunk_ids"] == ["getting_started_0004", "billing_plans_0001"]


def test_query_rejects_invalid_strategy():
    main_module.state.generation_pipeline = FakeGenerationPipeline(
        FakeRAGResponse("x", [], [], 0.5, [])
    )
    client = _client_without_lifespan()
    resp = client.post("/query", json={"question": "test", "strategy": "not_a_real_strategy"})
    assert resp.status_code == 400


def test_query_returns_503_when_llm_unavailable():
    main_module.state.generation_pipeline = None
    main_module.state.llm_error = "GROQ_API_KEY not set"

    client = _client_without_lifespan()
    resp = client.post("/query", json={"question": "test"})
    assert resp.status_code == 503
    assert "GROQ_API_KEY" in resp.json()["detail"]


def test_query_rejects_empty_question():
    main_module.state.generation_pipeline = FakeGenerationPipeline(
        FakeRAGResponse("x", [], [], 0.5, [])
    )
    client = _client_without_lifespan()
    resp = client.post("/query", json={"question": ""})
    assert resp.status_code == 422  # pydantic min_length=1 validation


def test_query_handles_generation_exception_as_500():
    class ExplodingPipeline:
        def answer(self, question, strategy="hybrid"):
            raise ValueError("boom")

    main_module.state.generation_pipeline = ExplodingPipeline()
    client = _client_without_lifespan()
    resp = client.post("/query", json={"question": "test"})
    assert resp.status_code == 500
