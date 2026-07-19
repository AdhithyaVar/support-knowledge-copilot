# Support Knowledge Copilot

A production-style RAG system for a fictional SaaS knowledge base (Nexus Cloud): hybrid retrieval (dense + sparse + RRF fusion + cross-encoder reranking), citation-verified answer generation, confidence-based no-answer handling, and a 40-question eval suite with a dense-vs-hybrid comparison.

## Architecture

```
[7 Markdown docs]
      │
      ▼
[Ingestion: loaders.py → chunker.py → storage.py]
      ├── Hybrid chunking (heading-based + fixed-size fallback)
      ├── ChromaDB (dense, persistent, embedded)
      └── BM25 (sparse, pickled to disk — survives restarts)
              │
              ▼
      [Hybrid Retrieval Pipeline]
        dense top-20 ─┐
        sparse top-20 ─┼─→ RRF fusion → cross-encoder rerank → top-5
              │
              ▼
      [Answer Generation Pipeline]
        Groq (Llama-3.3-70B) generates answer with [chunk_id] citations
              │
              ├─ Citation parser (bracket + paren fallback, hallucination filter)
              ├─ NLI-style verifier (same cross-encoder, dual threshold:
              │    prose=0.65, table/list=0.55 — see Known Limitations)
              └─ Confidence scoring (weighted: retrieval + citation validity + completeness)
              │
              ▼
      [FastAPI: POST /query, GET /health]
              │
              ▼
      [Streamlit dashboard]  (calls FastAPI over HTTP, not in-process)
```

## Setup

```bash
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
copy .env.example .env         # then add your GROQ_API_KEY (free tier: console.groq.com)
```

All commands below assume you're running from the **repo root** — every script under `scripts/` inserts the repo root onto `sys.path` itself, so this works regardless of the CLI script's own location in the tree.

## Ingest the knowledge base

```bash
python scripts/ingest.py --source docs/ --rebuild
```

Incremental re-ingestion (only re-embeds chunks whose content hash changed):
```bash
python scripts/ingest.py --source docs/
```

## Run the eval suite

```bash
python scripts/eval.py --strategy all         # retrieval comparison (dense/sparse/hybrid) + full generation eval → outputs/eval_report.md
python scripts/verify_adversarial.py          # proves the citation verifier discriminates, doesn't rubber-stamp
python scripts/inspect_chunks.py <chunk_id>   # debug: print stored text for a specific chunk
```

Manual single-query testing:
```bash
python scripts/retrieve.py "your question"          # retrieval only
python scripts/answer.py "your question"            # full pipeline, pretty CLI output
```

## Run the API + UI locally (no Docker)

```bash
uvicorn api.main:app --reload --reload-dir api --reload-dir src --port 8000
streamlit run ui/streamlit_app.py
```

## Run with Docker Compose

```bash
python scripts/ingest.py --source docs/ --rebuild    # MUST run on host first — see note below
docker-compose up --build
```
- API: http://localhost:8000/docs (FastAPI's auto-generated Swagger UI)
- Dashboard: http://localhost:8501

**Why ingest on the host first:** ChromaDB runs in embedded/persistent-file mode (not a separate server container — see `docker-compose.yml` comments for the full reasoning), so the `./chroma_db` directory needs to already contain data before the containers mount it.

**Memory note:** the API container loads two transformer models (embedding + reranker) simultaneously. If `docker-compose up` shows `api exited with code 137` (OOM kill), increase Docker Desktop's WSL2 memory allocation — see `%UserProfile%\.wslconfig`:
```ini
[wsl2]
memory=8GB
```
then `wsl --shutdown` and restart Docker Desktop.

## Findings (from `outputs/eval_report.md`, 40 hand-written questions across 5 categories)

**Retrieval — hybrid's advantage is concentrated on multi-document synthesis, not uniform:**

| Category | dense_only | sparse_only | hybrid |
|---|---|---|---|
| simple | 1.000 | 1.000 | 1.000 |
| **multi_doc** | **0.875** | **0.875** | **1.000** |
| negative_fact | 0.875 | 1.000 | 1.000 |
| ambiguous | 1.000 | 1.000 | 1.000 |

`multi_doc` is the only category where both single-strategy baselines tie at a lower score and hybrid alone closes the gap — RRF fusion earns its complexity specifically on synthesis questions, not as a blanket improvement. `negative_fact` (exact terms like "SAP," "HIPAA") is BM25's home turf; `simple`/`ambiguous` saturate at 1.0 for everyone on this corpus size.

**Citation verifier — an honest debugging story, not a clean win:**
- Naive threshold (0.5): citation validity = **1.000** — looked perfect, was actually a rubber stamp. Proven via `verify_adversarial.py`: 3 of 4 deliberately false citations scored 0.500–0.513, indistinguishable from a threshold of 0.5.
- Recalibrated threshold (0.65, from adversarial data): citation validity dropped to **0.887** — a *more* trustworthy number, but introduced a new problem.
- Root cause found via `inspect_chunks.py`: the cross-encoder systematically underscores citations sourced from markdown tables/lists vs. equivalent prose, independent of correctness.
- Fix: dual threshold (prose=0.65, table/list=0.55, detected via `verifier.looks_like_structured_content`). Citation validity: **0.958**.
- **3 known, disclosed exceptions remain**: one genuine misattribution correctly caught (`a03`), and two structurally different false negatives not resolved by the fix — a table fact sitting right at the noise floor (`n06`), and a plain-prose negation-phrasing case the structured-content fix doesn't address (`n02`).

**Generation:** unanswerable abstention recall 1.000 (8/8 correctly declined), false abstention rate 0.031 (1/32 — a cross-document inference question the model hedged on rather than synthesized), answer correctness 0.833.

## Known Limitations (stated plainly, not hidden)

1. **Citation verifier is relevance-scoring, not true NLI.** `bge-reranker-base` has no explicit contradiction concept; a negation-to-negation match can score lower than expected (see `n02` above), and a topically-relevant-but-contradicting claim can occasionally slip through. Documented in `src/generation/verifier.py`.
2. **Eval correctness checking is keyword-based**, not semantic — a correct paraphrase that avoids the exact expected phrase would be marked incorrect. Chosen over RAGAS/DeepEval to keep the stack free and dependency-light.
3. **ChromaDB runs embedded, not as a separate service** — see `docker-compose.yml` for the reasoning and what would change at larger scale.
4. **Answer correctness rate excludes the `ambiguous` category by design** (no single correct answer exists for those 8 questions) — an earlier version of `scripts/eval.py` had a bug where ambiguous questions vacuously passed correctness checks, inflating the metric; fixed during Phase 4.

## Project Structure

```
config.yaml                    — all tunable parameters, zero magic numbers in code
pyproject.toml                 — pytest/black/ruff config and project metadata
requirements.txt               — pinned dependencies (single source of truth, used by venv and Docker)

scripts/                       — CLI entry points (run as `python scripts/<name>.py` from repo root)
  ingest.py                      load → chunk → embed → store (incremental or --rebuild)
  retrieve.py                    manual retrieval testing
  answer.py                      manual full-pipeline testing
  eval.py                        retrieval comparison + generation eval → outputs/eval_report.md
  verify_adversarial.py          proves the citation verifier discriminates
  inspect_chunks.py              debug tool: print stored chunk text by ID

src/
  ingestion/                    loaders, hybrid chunker, ChromaDB+BM25 storage
  retrieval/                    dense, sparse, RRF fusion, cross-encoder reranker, pipeline
  generation/                   LLM client (Groq/Ollama), prompts, citation parser, NLI verifier, confidence scoring, pipeline
  eval/                         pure metric functions (hit_rate@k, MRR@k, answer correctness)

api/main.py                    — FastAPI service (/query, /health)
ui/streamlit_app.py            — Streamlit dashboard (calls the API over HTTP)

docs/                          — 7 synthetic Nexus Cloud knowledge base documents (ingestion input)
eval_data/qa_pairs.json        — 40 hand-written eval questions, 5 categories
outputs/                       — generated artifacts (eval_report.md), gitignored
chroma_db/                     — generated vector index, gitignored

tests/                         — pytest suite (fusion math, citation parsing, confidence scoring, API contract)
Dockerfile, docker-compose.yml
```
