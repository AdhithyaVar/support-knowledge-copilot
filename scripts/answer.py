"""
Manual answer-generation test CLI. Runs the full pipeline: retrieve ->
generate -> parse citations -> NLI-verify -> confidence -> response.

Usage (run from repo root):
    python scripts/answer.py "how do I connect a database data source?"
    python scripts/answer.py "does nexus cloud support SAP integration?"    # should abstain

Requires GROQ_API_KEY (copy .env.example to .env and fill it in), or set
LLM_PROVIDER=ollama with a local Ollama server running.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import logging
import os

import click
import yaml
from rich.console import Console
from rich.panel import Panel
from sentence_transformers import SentenceTransformer

from src.generation.llm_client import LLMClient
from src.generation.pipeline import AnswerGenerationPipeline
from src.ingestion.storage import HybridStore
from src.retrieval.pipeline import HybridRetrievalPipeline
from src.retrieval.reranker import CrossEncoderReranker

console = Console()


def load_config(config_path: str = "config.yaml") -> dict:
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


@click.command()
@click.argument("question")
@click.option("--strategy", default="hybrid", type=click.Choice(["hybrid", "dense_only", "sparse_only"]))
@click.option("--config", "config_path", default="config.yaml")
def main(question: str, strategy: str, config_path: str):
    # Best-effort .env loading — doesn't hard-fail if python-dotenv isn't installed
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cfg = load_config(config_path)
    ing_cfg = cfg["ingestion"]
    ret_cfg = cfg["retrieval"]

    console.print(f"[bold cyan]Question:[/bold cyan] {question}  [dim](strategy={strategy})[/dim]\n")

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

    provider = os.environ.get("LLM_PROVIDER", cfg["generation"]["llm_provider"])
    console.print(f"Connecting to LLM provider: [bold]{provider}[/bold]")
    try:
        llm_client = LLMClient(cfg)
    except RuntimeError as e:
        console.print(f"[red]{e}[/red]")
        return

    gen_pipeline = AnswerGenerationPipeline(retrieval_pipeline, llm_client, reranker, cfg)

    console.print("Generating answer...\n")
    response = gen_pipeline.answer(question, strategy=strategy)

    console.print(
        Panel(
            response.answer,
            title="Answer",
            border_style="yellow" if response.is_no_answer else "green",
        )
    )

    console.print(
        f"\n[bold]Confidence score:[/bold] {response.confidence_score}  "
        f"[dim](no_answer_threshold={cfg['verification']['no_answer_threshold']})[/dim]"
    )
    console.print(f"[bold]No-answer triggered:[/bold] {response.is_no_answer}")
    console.print(f"[bold]Citations found:[/bold] {response.citations}")
    console.print(f"[bold]Citation validity:[/bold] {response.citation_valid}")

    if response.unverified_claims:
        console.print("[bold red]Unverified claims (failed NLI check):[/bold red]")
        for claim in response.unverified_claims:
            console.print(f"  - {claim}")

    console.print(f"\n[dim]Retrieved chunk IDs: {response.retrieved_chunk_ids}[/dim]")


if __name__ == "__main__":
    main()
