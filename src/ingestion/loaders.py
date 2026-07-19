"""
Document loaders. Each loader normalizes a source file into plain text
plus lightweight metadata (title, source path). Loaders never chunk —
that's the chunker's job. Keep these two concerns separate so either
can be swapped independently.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class LoadedDocument:
    """A single normalized document, pre-chunking."""
    source_path: str
    doc_type: str          # "markdown" | "text" | "pdf"
    title: str
    text: str


def _guess_title(text: str, fallback: str) -> str:
    """Pull the first H1 heading as title, else use the filename."""
    match = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    if match:
        return match.group(1).strip()
    return fallback


def load_markdown(path: Path) -> LoadedDocument:
    raw = path.read_text(encoding="utf-8")
    # Normalize line endings and collapse >2 blank lines
    raw = raw.replace("\r\n", "\n")
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    title = _guess_title(raw, fallback=path.stem)
    return LoadedDocument(
        source_path=str(path),
        doc_type="markdown",
        title=title,
        text=raw.strip(),
    )


def load_text(path: Path) -> LoadedDocument:
    raw = path.read_text(encoding="utf-8")
    raw = raw.replace("\r\n", "\n")
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return LoadedDocument(
        source_path=str(path),
        doc_type="text",
        title=path.stem,
        text=raw.strip(),
    )


def load_pdf(path: Path) -> LoadedDocument:
    """
    Try PyMuPDF (fitz) first — better layout-aware extraction.
    Fall back to PyPDF2 if fitz is unavailable or fails.
    """
    text = ""
    try:
        import fitz  # PyMuPDF

        with fitz.open(str(path)) as doc:
            pages = [page.get_text("text") for page in doc]
            text = "\n\n".join(pages)
    except Exception:
        try:
            from PyPDF2 import PdfReader

            reader = PdfReader(str(path))
            pages = [page.extract_text() or "" for page in reader.pages]
            text = "\n\n".join(pages)
        except Exception as e:
            raise RuntimeError(f"Failed to extract text from PDF {path}: {e}")

    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    title = _guess_title(text, fallback=path.stem)
    return LoadedDocument(
        source_path=str(path),
        doc_type="pdf",
        title=title,
        text=text,
    )


LOADER_REGISTRY = {
    ".md": load_markdown,
    ".markdown": load_markdown,
    ".txt": load_text,
    ".pdf": load_pdf,
}


def load_document(path: Path) -> LoadedDocument:
    ext = path.suffix.lower()
    loader = LOADER_REGISTRY.get(ext)
    if loader is None:
        raise ValueError(f"No loader registered for extension '{ext}' ({path})")
    return loader(path)


def discover_documents(docs_dir: Path, extensions: list[str]) -> list[Path]:
    """Find all supported files under docs_dir, sorted for deterministic ingestion order."""
    found: list[Path] = []
    for ext in extensions:
        found.extend(docs_dir.rglob(f"*{ext}"))
    return sorted(set(found))
