"""
Ingestion CLI.

Usage (run from repo root):
    python scripts/ingest.py --source docs/ --rebuild
    python scripts/ingest.py --source docs/               # incremental (default)

--rebuild wipes both indexes and reprocesses every document.
Without --rebuild, only chunks whose content hash has changed since the
last run are re-embedded — this is what makes correcting a typo in the
knowledge base cheap instead of requiring a full re-ingest.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Repo root isn't on sys.path by default when running a script from inside
# scripts/ (Python only adds the script's own directory). Insert it so
# `from src.xxx import ...` resolves the same way it did when these CLIs
# lived at the repo root, regardless of the caller's current directory.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import shutil
import time

import click
import yaml
from rich.console import Console
from rich.table import Table
from sentence_transformers import SentenceTransformer

from src.ingestion.chunker import chunk_document
from src.ingestion.loaders import discover_documents, load_document
from src.ingestion.storage import HybridStore

console = Console()


def load_config(config_path: str = "config.yaml") -> dict:
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


@click.command()
@click.option("--source", default=None, help="Override docs_dir from config.yaml")
@click.option("--rebuild", is_flag=True, help="Wipe both indexes and reprocess everything")
@click.option("--config", "config_path", default="config.yaml")
def main(source: str | None, rebuild: bool, config_path: str):
    t0 = time.time()
    cfg = load_config(config_path)
    ing_cfg = cfg["ingestion"]

    docs_dir = Path(source or ing_cfg["docs_dir"])
    chroma_dir = ing_cfg["chroma_persist_dir"]
    bm25_path = ing_cfg["bm25_index_path"]
    chunk_size = ing_cfg["chunk_size"]
    chunk_overlap = ing_cfg["chunk_overlap"]
    extensions = ing_cfg["supported_extensions"]

    console.print(f"[bold cyan]Support Knowledge Copilot — Ingestion[/bold cyan]")
    console.print(f"Source: {docs_dir}  |  Rebuild: {rebuild}\n")

    if rebuild and Path(chroma_dir).exists():
        console.print("[yellow]--rebuild: wiping existing ChromaDB directory[/yellow]")
        shutil.rmtree(chroma_dir)
    if rebuild and Path(bm25_path).exists():
        console.print("[yellow]--rebuild: wiping existing BM25 index[/yellow]")
        Path(bm25_path).unlink()

    # 1. Discover
    paths = discover_documents(docs_dir, extensions)
    if not paths:
        console.print(f"[red]No documents found in {docs_dir} with extensions {extensions}[/red]")
        return
    console.print(f"Discovered [bold]{len(paths)}[/bold] source documents")

    # 2. Load
    console.print("Loading and normalizing documents...")
    loaded_docs = []
    for p in paths:
        try:
            loaded_docs.append(load_document(p))
        except Exception as e:
            console.print(f"[red]  ✗ Failed to load {p}: {e}[/red]")
    console.print(f"  Loaded {len(loaded_docs)}/{len(paths)} documents successfully")

    # 3. Chunk
    console.print("Chunking (hybrid: heading-based + fixed-size)...")
    all_chunks = []
    for doc in loaded_docs:
        chunks = chunk_document(doc, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        all_chunks.extend(chunks)
    console.print(f"  Produced {len(all_chunks)} chunks total")

    # 4. Load embedding model
    console.print(f"Loading embedding model [bold]{ing_cfg['embedding_model']}[/bold] (CPU)...")
    embedding_model = SentenceTransformer(ing_cfg["embedding_model"])

    # 5. Store
    store = HybridStore(chroma_dir, bm25_path, embedding_model)

    if rebuild:
        to_embed = all_chunks
        console.print(f"Embedding all {len(to_embed)} chunks (rebuild mode)...")
    else:
        existing = store.existing_chunk_hashes()
        to_embed = [c for c in all_chunks if existing.get(c.chunk_id) != c.chunk_hash]
        skipped = len(all_chunks) - len(to_embed)
        console.print(
            f"Incremental mode: {len(to_embed)} chunks changed/new, "
            f"{skipped} unchanged (skipped)"
        )

    if to_embed:
        store.upsert_dense(to_embed)

    # BM25 always rebuilds from the FULL chunk set — it's cheap (pure CPU
    # tokenization) and there's no incremental API for rank_bm25.
    console.print("Rebuilding BM25 sparse index (full corpus)...")
    store.build_bm25(all_chunks)

    # 6. Verify
    dense_count = store.count()
    elapsed = time.time() - t0

    table = Table(title="Ingestion Summary")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="bold green")
    table.add_row("Source documents", str(len(loaded_docs)))
    table.add_row("Total chunks", str(len(all_chunks)))
    table.add_row("Chunks embedded this run", str(len(to_embed)))
    table.add_row("ChromaDB collection.count()", str(dense_count))
    table.add_row("BM25 corpus size", str(len(store.bm25_chunk_ids)))
    table.add_row("Elapsed time", f"{elapsed:.1f}s")
    console.print(table)

    if dense_count != len(all_chunks):
        console.print(
            f"[red]WARNING: ChromaDB count ({dense_count}) != total chunks "
            f"({len(all_chunks)}). Investigate before proceeding to retrieval.[/red]"
        )
    else:
        console.print("[bold green]✓ Ingestion complete. Both indexes are consistent.[/bold green]")


if __name__ == "__main__":
    main()
