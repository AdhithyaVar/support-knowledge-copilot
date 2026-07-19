"""
Streamlit dashboard for the Support Knowledge Copilot.

Calls the FastAPI service over HTTP (not in-process) — this matches the
architecture in the original spec's pipeline diagram (Streamlit sits below
FastAPI, not beside it) and is what makes the two-container Docker Compose
setup meaningful: the UI and the API can be scaled, restarted, or deployed
independently.

Run standalone (API must already be running):
    streamlit run ui/streamlit_app.py

The API base URL is read from the API_BASE_URL env var, defaulting to
localhost for local dev; in Docker Compose it's set to the api service's
container name (see docker-compose.yml).
"""
from __future__ import annotations

import os

import httpx
import streamlit as st

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")

st.set_page_config(page_title="Support Knowledge Copilot", page_icon="🤖", layout="wide")

st.title("🤖 Support Knowledge Copilot")
st.caption("RAG over the Nexus Cloud knowledge base — hybrid retrieval, cited answers, NLI-verified citations.")

with st.sidebar:
    st.header("Settings")
    strategy = st.selectbox(
        "Retrieval strategy",
        options=["hybrid", "dense_only", "sparse_only"],
        index=0,
        help="hybrid = dense + sparse fused with RRF, then cross-encoder reranked. "
             "dense_only / sparse_only isolate one retrieval method for comparison.",
    )

    st.divider()
    st.subheader("Service status")
    try:
        health = httpx.get(f"{API_BASE_URL}/health", timeout=5.0).json()
        if health.get("status") == "ok":
            st.success("API reachable")
            st.metric("Chunks indexed", health.get("chroma_chunk_count", "?"))
            st.write(f"BM25 loaded: {'✓' if health.get('bm25_loaded') else '✗'}")
            if health.get("llm_provider_ready"):
                st.write("LLM provider: ✓ ready")
            else:
                st.error(f"LLM not ready: {health.get('llm_error')}")
        else:
            st.error("API returned an unexpected health status")
    except httpx.HTTPError as e:
        st.error(f"Cannot reach API at {API_BASE_URL}: {e}")
        st.info("Is the FastAPI service running? `uvicorn api.main:app --reload`")

question = st.text_input(
    "Ask a question about Nexus Cloud",
    placeholder="e.g. How do I connect a database data source?",
)

col1, col2 = st.columns([1, 5])
with col1:
    submitted = st.button("Ask", type="primary", width="stretch")

if submitted and question.strip():
    with st.spinner("Retrieving, generating, and verifying citations..."):
        try:
            resp = httpx.post(
                f"{API_BASE_URL}/query",
                json={"question": question, "strategy": strategy},
                timeout=60.0,
            )
        except httpx.HTTPError as e:
            st.error(f"Request failed: {e}")
            st.stop()

    if resp.status_code == 503:
        st.error(f"LLM unavailable: {resp.json().get('detail')}")
        st.stop()
    elif resp.status_code != 200:
        st.error(f"API error ({resp.status_code}): {resp.json().get('detail', resp.text)}")
        st.stop()

    data = resp.json()

    # --- Answer ---
    if data["is_no_answer"]:
        st.warning(data["answer"])
    else:
        st.success(data["answer"])

    # --- Confidence breakdown ---
    st.subheader("Confidence")
    conf = data["confidence"]
    st.progress(min(max(conf, 0.0), 1.0), text=f"{conf:.3f}")

    # --- Citations table ---
    if data["citation_valid"]:
        st.subheader("Citation Verdicts")
        rows = []
        for v in data["citation_valid"]:
            rows.append(
                {
                    "Chunk ID": v["chunk_id"],
                    "Claim": v["claim"],
                    "Score": round(v["support_score"], 3),
                    "Threshold used": v["threshold_used"],
                    "Supported?": "✓" if v["is_supported"] else "✗",
                }
            )
        st.dataframe(rows, width="stretch", hide_index=True)
    else:
        st.caption("No citations were made in this answer.")

    # --- Unverified claims warning ---
    if data["unverified"]:
        st.subheader("⚠️ Unverified Claims")
        for claim in data["unverified"]:
            st.warning(claim)

    # --- Retrieved chunks (debugging/transparency) ---
    with st.expander(f"Retrieved chunks ({len(data['retrieved_chunk_ids'])})"):
        for cid in data["retrieved_chunk_ids"]:
            st.code(cid, language=None)

elif submitted:
    st.warning("Please enter a question.")
