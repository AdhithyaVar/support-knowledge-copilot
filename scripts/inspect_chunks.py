"""
Chunk inspector — prints the actual stored text for specific chunk_ids.

Used to confirm or refute hypotheses about eval_report.md findings against
real ingested content, rather than reasoning from assumed chunk boundaries.
Cheap, reusable debugging tool — no LLM calls, no reranker needed.

Usage (run from repo root):
    python scripts/inspect_chunks.py billing_and_plans_0001 billing_and_plans_0005 changelog_0006 changelog_0008
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml
from rich.console import Console
from rich.panel import Panel
from sentence_transformers import SentenceTransformer

from src.ingestion.storage import HybridStore


def load_config(config_path: str = "config.yaml") -> dict:
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def main():
    if len(sys.argv) < 2:
        print("Usage: python inspect_chunks.py <chunk_id> [chunk_id ...]")
        sys.exit(1)

    chunk_ids = sys.argv[1:]
    console = Console()
    cfg = load_config()
    ing_cfg = cfg["ingestion"]

    console.print("Loading embedding model (needed to open the store, not used for lookup)...")
    embedding_model = SentenceTransformer(ing_cfg["embedding_model"])
    store = HybridStore(ing_cfg["chroma_persist_dir"], ing_cfg["bm25_index_path"], embedding_model)

    data = store.get_chunks_by_ids(chunk_ids)
    for cid in chunk_ids:
        if cid not in data:
            console.print(f"[red]{cid}: NOT FOUND in ChromaDB[/red]")
            continue
        entry = data[cid]
        section = entry["metadata"].get("section", "")
        console.print(Panel(entry["text"], title=f"{cid}  |  section: {section}"))


if __name__ == "__main__":
    main()
