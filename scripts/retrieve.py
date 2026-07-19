"""
Manual retrieval test CLI. Run a single query against the hybrid pipeline
and inspect dense/sparse/RRF/rerank scores directly.

Usage (run from repo root):
    python scripts/retrieve.py "how do I connect a database data source?"
    python scripts/retrieve.py "does nexus cloud support SAP?" --strategy dense_only
    python scripts/retrieve.py "what happens when I exceed my query limit?" --strategy sparse_only
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import logging

import click
import yaml
from rich.console import Console
from rich.table import Table
from sentence_transformers import SentenceTransformer

from src.ingestion.storage import HybridStore
from src.retrieval.pipeline import HybridRetrievalPipeline
from src.retrieval.reranker import CrossEncoderReranker

console = Console()


def load_config(config_path: str = "config.yaml") -> dict:
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


@click.command()
@click.argument("query")
@click.option(
    "--strategy",
    default="hybrid",
    type=click.Choice(["hybrid", "dense_only", "sparse_only"]),
)
@click.option("--config", "config_path", default="config.yaml")
def main(query: str, strategy: str, config_path: str):
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cfg = load_config(config_path)
    ing_cfg = cfg["ingestion"]
    ret_cfg = cfg["retrieval"]

    console.print(f"[bold cyan]Query:[/bold cyan] {query}  [dim](strategy={strategy})[/dim]\n")

    console.print("Loading embedding model...")
    embedding_model = SentenceTransformer(ing_cfg["embedding_model"])

    store = HybridStore(ing_cfg["chroma_persist_dir"], ing_cfg["bm25_index_path"], embedding_model)
    if store.count() == 0:
        console.print("[red]ChromaDB is empty. Run `python ingest.py --source docs/ --rebuild` first.[/red]")
        return
    if not store.load_bm25():
        console.print("[red]BM25 index not found on disk. Run ingest.py first.[/red]")
        return

    console.print(f"Loading cross-encoder reranker ({ret_cfg['reranker_model']})... (first run downloads ~280MB)")
    reranker = CrossEncoderReranker(ret_cfg["reranker_model"], batch_size=ret_cfg["reranker_batch_size"])

    pipeline = HybridRetrievalPipeline(store, embedding_model, cfg, reranker=reranker)
    results = pipeline.retrieve(query, strategy=strategy)

    if not results:
        console.print("[yellow]No results returned.[/yellow]")
        return

    table = Table(title=f"Top {len(results)} results ({strategy})")
    table.add_column("Rank", style="dim")
    table.add_column("chunk_id", style="cyan")
    table.add_column("dense_rank")
    table.add_column("sparse_rank")
    table.add_column("rrf_score")
    table.add_column("rerank_score", style="bold green")
    table.add_column("preview", overflow="fold", max_width=60)

    for i, r in enumerate(results, start=1):
        table.add_row(
            str(i),
            r.chunk_id,
            str(r.dense_rank) if r.dense_rank else "-",
            str(r.sparse_rank) if r.sparse_rank else "-",
            f"{r.rrf_score:.5f}",
            f"{r.rerank_score:.4f}" if r.rerank_score is not None else "-",
            r.text[:150].replace("\n", " ") + "...",
        )

    console.print(table)


if __name__ == "__main__":
    main()
