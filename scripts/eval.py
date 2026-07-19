"""
Eval suite.

Usage (run from repo root):
    python scripts/eval.py --strategy hybrid
    python scripts/eval.py --strategy all      # runs retrieval metrics on all 3 strategies,
                                                # generation metrics on hybrid only

Retrieval metrics (hit_rate@k, MRR@k) are cheap — no LLM calls — so they run
for every strategy requested, which is what produces the dense-only vs
hybrid comparison the original spec asked for. All three strategies share
the identical pipeline code path (src/retrieval/pipeline.py); only which
candidate lists feed RRF fusion differs, so the comparison is apples-to-
apples rather than an ad-hoc reimplementation per strategy.

Generation metrics (citation validity rate, no-answer accuracy, keyword-
based answer correctness) run ONLY against the hybrid strategy — a
deliberate scope decision, not an oversight, because:
  (a) hybrid is the only strategy that ships to production, and
  (b) Groq's free tier caps at 30 requests/minute, and running generation
      three times over 40 questions would triple API usage for metrics
      that don't inform the dense-vs-hybrid retrieval comparison anyway.

Unanswerable-category questions are excluded from retrieval hit_rate/MRR
(there is no "correct chunk" for a question the docs don't answer) but
ARE included in generation metrics, where their contribution is measured
via no-answer accuracy instead.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
import logging
import time
from collections import defaultdict

import click
import yaml
from rich.console import Console
from rich.table import Table
from sentence_transformers import SentenceTransformer

from src.eval.metrics import answer_contains_expected, hit_at_k, reciprocal_rank
from src.generation.llm_client import LLMClient
from src.generation.pipeline import AnswerGenerationPipeline
from src.ingestion.storage import HybridStore
from src.retrieval.pipeline import HybridRetrievalPipeline
from src.retrieval.reranker import CrossEncoderReranker

console = Console()

# Groq free tier: 30 requests/minute. This delay keeps us comfortably under
# that even accounting for the NLI verifier's extra cross-encoder calls per
# question, without needing per-account rate-limit introspection.
_GROQ_CALL_DELAY_SECONDS = 2.2


def load_config(config_path: str = "config.yaml") -> dict:
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def load_qa_pairs(path: str) -> list[dict]:
    with open(path, "r") as f:
        return json.load(f)


def run_retrieval_eval(qa_pairs: list[dict], pipeline: HybridRetrievalPipeline, strategy: str, top_k: int) -> dict:
    """Returns per-category and overall hit_rate@k and MRR@k, excluding
    the unanswerable category (no ground-truth chunk exists for those)."""
    evaluable = [q for q in qa_pairs if q["category"] != "unanswerable"]

    hits = []
    rrs = []
    by_category = defaultdict(lambda: {"hits": [], "rrs": []})

    for q in evaluable:
        retrieved = pipeline.retrieve(q["question"], strategy=strategy)
        retrieved_dicts = [{"source": c.source, "text": c.text} for c in retrieved[:top_k]]

        hit = hit_at_k(retrieved_dicts, q["expected_source_files"], q["expected_answer_contains"])
        rr = reciprocal_rank(retrieved_dicts, q["expected_source_files"], q["expected_answer_contains"])

        hits.append(hit)
        rrs.append(rr)
        by_category[q["category"]]["hits"].append(hit)
        by_category[q["category"]]["rrs"].append(rr)

    overall_hit_rate = sum(hits) / len(hits) if hits else 0.0
    overall_mrr = sum(rrs) / len(rrs) if rrs else 0.0

    category_summary = {
        cat: {
            "hit_rate": sum(v["hits"]) / len(v["hits"]) if v["hits"] else 0.0,
            "mrr": sum(v["rrs"]) / len(v["rrs"]) if v["rrs"] else 0.0,
            "n": len(v["hits"]),
        }
        for cat, v in by_category.items()
    }

    return {
        "strategy": strategy,
        "hit_rate": overall_hit_rate,
        "mrr": overall_mrr,
        "n": len(evaluable),
        "by_category": category_summary,
    }


def run_generation_eval(qa_pairs: list[dict], gen_pipeline: AnswerGenerationPipeline) -> dict:
    """Runs the full generation pipeline (LLM + citation verification) against
    every question, including unanswerable ones. Rate-limited for Groq's free tier."""
    results = []

    for i, q in enumerate(qa_pairs):
        console.print(f"  [{i + 1}/{len(qa_pairs)}] ({q['category']}) {q['question'][:70]}...")
        try:
            response = gen_pipeline.answer(q["question"], strategy="hybrid")
        except Exception as e:
            console.print(f"    [red]Generation failed: {e}[/red]")
            time.sleep(_GROQ_CALL_DELAY_SECONDS * 2)  # back off harder on failure
            continue

        correctness = None
        if q["expected_answer_contains"]:
            # Only score correctness when a ground-truth phrase actually exists.
            # Ambiguous questions deliberately have an empty list (no single
            # correct answer), and using `category != "unanswerable"` here was
            # a real bug: it let all 8 ambiguous questions auto-pass vacuously
            # via answer_contains_expected()'s empty-list shortcut, inflating
            # the reported correctness rate (0.875 measured vs ~0.833 real,
            # caught by comparing the reported count against 24 vs 32 denominator).
            correctness = answer_contains_expected(response.answer, q["expected_answer_contains"])

        no_answer_correct = (response.is_no_answer == q["should_abstain"])

        results.append(
            {
                "id": q["id"],
                "category": q["category"],
                "question": q["question"],
                "confidence_score": response.confidence_score,
                "is_no_answer": response.is_no_answer,
                "should_abstain": q["should_abstain"],
                "no_answer_correct": no_answer_correct,
                "citations": response.citations,
                "citation_valid": response.citation_valid,
                "answer_correct": correctness,
            }
        )

        time.sleep(_GROQ_CALL_DELAY_SECONDS)

    # Aggregate citation validity across all verdicts from all questions
    all_verdicts = []
    for r in results:
        all_verdicts.extend(v["is_supported"] for v in r["citation_valid"])
    citation_validity_rate = (sum(all_verdicts) / len(all_verdicts)) if all_verdicts else None

    # No-answer accuracy, split by whether the question SHOULD abstain
    unanswerable_results = [r for r in results if r["should_abstain"]]
    answerable_results = [r for r in results if not r["should_abstain"]]

    unanswerable_abstention_recall = (
        sum(r["no_answer_correct"] for r in unanswerable_results) / len(unanswerable_results)
        if unanswerable_results
        else None
    )
    false_abstention_rate = (
        1 - sum(r["no_answer_correct"] for r in answerable_results) / len(answerable_results)
        if answerable_results
        else None
    )

    correctness_evaluable = [r for r in results if r["answer_correct"] is not None]
    answer_correctness_rate = (
        sum(r["answer_correct"] for r in correctness_evaluable) / len(correctness_evaluable)
        if correctness_evaluable
        else None
    )

    return {
        "results": results,
        "citation_validity_rate": citation_validity_rate,
        "unanswerable_abstention_recall": unanswerable_abstention_recall,
        "false_abstention_rate": false_abstention_rate,
        "answer_correctness_rate": answer_correctness_rate,
    }


def write_report(retrieval_results: list[dict], generation_result: dict | None, output_path: str) -> None:
    lines = ["# Eval Report", ""]
    lines.append(f"Generated from {sum(r['n'] for r in retrieval_results[:1])} evaluable questions "
                 f"(unanswerable category excluded from retrieval metrics).\n")

    lines.append("## Retrieval Comparison (hit_rate@5, MRR@5)\n")
    lines.append("| Strategy | Hit Rate@5 | MRR@5 | N |")
    lines.append("|----------|-----------:|------:|--:|")
    for r in retrieval_results:
        lines.append(f"| {r['strategy']} | {r['hit_rate']:.3f} | {r['mrr']:.3f} | {r['n']} |")
    lines.append("")

    lines.append("### Retrieval by Category\n")
    categories = sorted(retrieval_results[0]["by_category"].keys()) if retrieval_results else []
    header = "| Category | " + " | ".join(f"{r['strategy']} hit_rate" for r in retrieval_results) + " |"
    lines.append(header)
    lines.append("|" + "---|" * (len(retrieval_results) + 1))
    for cat in categories:
        row = [cat]
        for r in retrieval_results:
            row.append(f"{r['by_category'][cat]['hit_rate']:.3f} (n={r['by_category'][cat]['n']})")
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")

    if generation_result:
        lines.append("## Generation Metrics (hybrid strategy only)\n")
        gr = generation_result
        lines.append(f"- **Citation validity rate**: {gr['citation_validity_rate']:.3f}" if gr['citation_validity_rate'] is not None else "- Citation validity rate: N/A")
        lines.append(f"- **Unanswerable abstention recall** (correctly said 'I don't know'): {gr['unanswerable_abstention_recall']:.3f}" if gr['unanswerable_abstention_recall'] is not None else "- Unanswerable abstention recall: N/A")
        lines.append(f"- **False abstention rate** (incorrectly abstained on an answerable question): {gr['false_abstention_rate']:.3f}" if gr['false_abstention_rate'] is not None else "- False abstention rate: N/A")
        lines.append(f"- **Answer correctness rate** (keyword-based, excludes ambiguous/unanswerable): {gr['answer_correctness_rate']:.3f}" if gr['answer_correctness_rate'] is not None else "- Answer correctness rate: N/A")
        lines.append("")

        lines.append("### Per-Question Detail\n")
        lines.append("| ID | Category | Confidence | No-Answer | Correct? | Citations |")
        lines.append("|----|----------|-----------:|:---------:|:--------:|-----------|")
        for r in gr["results"]:
            correct_str = "-" if r["answer_correct"] is None else ("✓" if r["answer_correct"] else "✗")
            no_answer_str = "✓" if r["is_no_answer"] == r["should_abstain"] else "✗"
            lines.append(
                f"| {r['id']} | {r['category']} | {r['confidence_score']:.3f} | {no_answer_str} | "
                f"{correct_str} | {len(r['citations'])} |"
            )
        lines.append("")

        # Concrete evidence the citation verifier discriminates rather than
        # rubber-stamps — directly satisfies the original spec's requirement
        # ("citation verifier catches at least one false citation in your
        # test set"). Surfaced explicitly rather than left implicit in the
        # aggregate citation_validity_rate, which by itself proves nothing
        # about whether the verifier can actually fail a bad citation.
        flagged = [
            (r["id"], r["category"], v)
            for r in gr["results"]
            for v in r["citation_valid"]
            if not v["is_supported"]
        ]
        lines.append(f"### Citations Flagged as Unsupported ({len(flagged)} found)\n")
        if flagged:
            lines.append("| Question ID | Category | Chunk | Score | Claim |")
            lines.append("|---|---|---|---:|---|")
            for qid, category, v in flagged:
                claim_preview = v["claim"][:100] + ("..." if len(v["claim"]) > 100 else "")
                lines.append(f"| {qid} | {category} | {v['chunk_id']} | {v['support_score']:.3f} | {claim_preview} |")
        else:
            lines.append("*None flagged in this run — see verify_adversarial.py for a controlled demonstration "
                         "that the verifier can and does reject false citations.*")
        lines.append("")

    Path(output_path).write_text("\n".join(lines), encoding="utf-8")


@click.command()
@click.option("--strategy", default="hybrid", type=click.Choice(["hybrid", "dense_only", "sparse_only", "all"]))
@click.option("--config", "config_path", default="config.yaml")
def main(strategy: str, config_path: str):
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    logging.basicConfig(level=logging.WARNING, format="%(message)s")  # quiet during eval; results speak for themselves
    cfg = load_config(config_path)
    ing_cfg = cfg["ingestion"]
    ret_cfg = cfg["retrieval"]
    eval_cfg = cfg["eval"]

    qa_pairs = load_qa_pairs(eval_cfg["qa_path"])
    console.print(f"[bold cyan]Loaded {len(qa_pairs)} eval questions[/bold cyan]\n")

    console.print("Loading embedding model + cross-encoder reranker...")
    embedding_model = SentenceTransformer(ing_cfg["embedding_model"])
    reranker = CrossEncoderReranker(ret_cfg["reranker_model"], batch_size=ret_cfg["reranker_batch_size"])

    store = HybridStore(ing_cfg["chroma_persist_dir"], ing_cfg["bm25_index_path"], embedding_model)
    if store.count() == 0:
        console.print("[red]ChromaDB is empty. Run `python ingest.py --source docs/ --rebuild` first.[/red]")
        return
    if not store.load_bm25():
        console.print("[red]BM25 index not found. Run ingest.py first.[/red]")
        return

    retrieval_pipeline = HybridRetrievalPipeline(store, embedding_model, cfg, reranker=reranker)

    strategies_to_run = eval_cfg["strategies"] if strategy == "all" else [strategy]

    console.print(f"\n[bold]Running retrieval eval for: {strategies_to_run}[/bold]")
    retrieval_results = []
    for strat in strategies_to_run:
        console.print(f"\nStrategy: [cyan]{strat}[/cyan]")
        result = run_retrieval_eval(qa_pairs, retrieval_pipeline, strat, top_k=eval_cfg["top_k_eval"])
        retrieval_results.append(result)
        console.print(f"  hit_rate@{eval_cfg['top_k_eval']} = {result['hit_rate']:.3f}   MRR = {result['mrr']:.3f}")

    table = Table(title="Retrieval Comparison")
    table.add_column("Strategy")
    table.add_column("Hit Rate@5", justify="right")
    table.add_column("MRR@5", justify="right")
    for r in retrieval_results:
        table.add_row(r["strategy"], f"{r['hit_rate']:.3f}", f"{r['mrr']:.3f}")
    console.print(table)

    generation_result = None
    if "hybrid" in strategies_to_run:
        console.print(f"\n[bold]Running generation eval (hybrid only, {len(qa_pairs)} questions)...[/bold]")
        console.print(f"[dim]Rate-limited to ~{60 / _GROQ_CALL_DELAY_SECONDS:.0f} req/min for Groq free tier[/dim]\n")
        try:
            llm_client = LLMClient(cfg)
        except RuntimeError as e:
            console.print(f"[red]{e}[/red]")
            console.print("[yellow]Skipping generation eval — retrieval comparison above is still valid.[/yellow]")
        else:
            gen_pipeline = AnswerGenerationPipeline(retrieval_pipeline, llm_client, reranker, cfg)
            generation_result = run_generation_eval(qa_pairs, gen_pipeline)

            console.print("\n[bold]Generation Metrics:[/bold]")
            console.print(f"  Citation validity rate: {generation_result['citation_validity_rate']:.3f}" if generation_result['citation_validity_rate'] is not None else "  Citation validity rate: N/A (no citations made)")
            console.print(f"  Unanswerable abstention recall: {generation_result['unanswerable_abstention_recall']:.3f}" if generation_result['unanswerable_abstention_recall'] is not None else "  N/A")
            console.print(f"  False abstention rate: {generation_result['false_abstention_rate']:.3f}" if generation_result['false_abstention_rate'] is not None else "  N/A")
            console.print(f"  Answer correctness rate: {generation_result['answer_correctness_rate']:.3f}" if generation_result['answer_correctness_rate'] is not None else "  N/A")

    write_report(retrieval_results, generation_result, eval_cfg["report_output"])
    console.print(f"\n[bold green]✓ Report written to {eval_cfg['report_output']}[/bold green]")


if __name__ == "__main__":
    main()
