"""
Answer generation pipeline: retrieve -> generate -> parse citations ->
verify citations -> compute confidence -> assemble response object.

Response object shape matches the original spec:
  answer, citations, citation_valid, confidence_score, unverified_claims
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field

from src.generation.citation_parser import extract_citations
from src.generation.confidence import compute_confidence
from src.generation.prompts import SYSTEM_PROMPT, build_user_prompt
from src.generation.verifier import verify_citations

logger = logging.getLogger("generation")

NO_ANSWER_PHRASE = "I couldn't find this in the documentation."


@dataclass
class RAGResponse:
    answer: str
    citations: list[str]
    # List of full verdict records: {chunk_id, claim, support_score, is_supported}.
    # Deliberately a list, not a {chunk_id: bool} dict — a dict silently drops
    # information when the same chunk_id is cited across multiple sentences
    # with different verdicts (last write wins). Caught during Phase 4 while
    # trying to surface a concrete "verifier caught a false citation" example
    # for the eval report and finding the underlying data had been collapsed.
    citation_valid: list
    confidence_score: float
    unverified_claims: list[str]
    retrieved_chunk_ids: list[str] = field(default_factory=list)
    is_no_answer: bool = False


class AnswerGenerationPipeline:
    def __init__(self, retrieval_pipeline, llm_client, reranker, config: dict):
        self.retrieval_pipeline = retrieval_pipeline
        self.llm_client = llm_client
        self.reranker = reranker
        v_cfg = config["verification"]
        self.entailment_threshold = v_cfg["entailment_threshold"]
        self.structured_content_threshold = v_cfg["structured_content_threshold"]
        self.confidence_weights = v_cfg["confidence_weights"]
        self.no_answer_threshold = v_cfg["no_answer_threshold"]

    def answer(self, question: str, strategy: str = "hybrid") -> RAGResponse:
        retrieved = self.retrieval_pipeline.retrieve(question, strategy=strategy)

        if not retrieved:
            return RAGResponse(
                answer=NO_ANSWER_PHRASE,
                citations=[],
                citation_valid=[],
                confidence_score=0.0,
                unverified_claims=[],
                retrieved_chunk_ids=[],
                is_no_answer=True,
            )

        chunk_dicts = [{"chunk_id": c.chunk_id, "text": c.text, "section": c.section} for c in retrieved]
        user_prompt = build_user_prompt(question, chunk_dicts)
        raw_answer = self.llm_client.generate(SYSTEM_PROMPT, user_prompt)

        valid_ids = {c.chunk_id for c in retrieved}
        citations = extract_citations(raw_answer, valid_chunk_ids=valid_ids)
        cited_chunk_texts = {c.chunk_id: c.text for c in retrieved if c.chunk_id in citations}

        verdicts = verify_citations(
            raw_answer, cited_chunk_texts, self.reranker,
            threshold=self.entailment_threshold,
            structured_content_threshold=self.structured_content_threshold,
        )
        citation_valid = [asdict(v) for v in verdicts]
        unverified_claims = [v.claim for v in verdicts if not v.is_supported]

        signals_no_answer = NO_ANSWER_PHRASE.lower() in raw_answer.lower()
        top_rerank_score = retrieved[0].rerank_score

        confidence = compute_confidence(
            top_rerank_score=top_rerank_score,
            citation_verdicts=verdicts,
            answer_signals_no_answer_phrase=signals_no_answer,
            weights=self.confidence_weights,
            no_answer_threshold=self.no_answer_threshold,
        )

        is_no_answer = signals_no_answer or confidence.is_no_answer

        final_answer = raw_answer
        if confidence.is_no_answer and not signals_no_answer:
            # Confidence fell below threshold even though the model didn't
            # self-report abstention. Override with the safe response and
            # surface the closest matching sections instead of shipping a
            # shaky, low-confidence claim to the user.
            closest_sections = ", ".join(sorted({c.section for c in retrieved[:3] if c.section}))
            final_answer = (
                f"{NO_ANSWER_PHRASE} The closest related sections are: {closest_sections}."
                if closest_sections
                else NO_ANSWER_PHRASE
            )

        logger.info(
            json.dumps(
                {
                    "event": "generation",
                    "question": question,
                    "citations_found": citations,
                    "citation_valid": citation_valid,
                    "confidence_score": round(confidence.final_score, 4),
                    "is_no_answer": is_no_answer,
                }
            )
        )

        return RAGResponse(
            answer=final_answer,
            citations=citations,
            citation_valid=citation_valid,
            confidence_score=round(confidence.final_score, 4),
            unverified_claims=unverified_claims,
            retrieved_chunk_ids=[c.chunk_id for c in retrieved],
            is_no_answer=is_no_answer,
        )
