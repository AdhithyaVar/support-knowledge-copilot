"""
Adversarial citation verifier test.

Necessary because a 100% citation validity rate on real Groq-generated
answers is NOT sufficient evidence the verifier works — it's equally
consistent with a verifier that always returns "supported" regardless of
input. This directly satisfies the original project spec's requirement:
"Citation verifier catches at least one false citation in your test set."

This script feeds the actual CrossEncoderReranker deliberately mismatched
(claim, chunk) pairs and checks whether it correctly flags them as
unsupported. No Groq call needed — this tests the verifier component in
isolation, and only needs the already-downloaded bge-reranker-base model.

Includes calibration cases (table_correct_citation, table_wrong_number_citation)
added after Phase 4's real eval revealed a table-vs-prose scoring bias —
these use REAL markdown table formatting to confirm the structured-content
threshold (config.yaml verification.structured_content_threshold) still
discriminates true from false facts, rather than just rubber-stamping
every table as "supported".

Usage (run from repo root):
    python scripts/verify_adversarial.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml
from rich.console import Console

from src.retrieval.reranker import CrossEncoderReranker

console = Console()


def load_config(config_path: str = "config.yaml") -> dict:
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


CASES = [
    {
        "name": "correct_citation",
        "expectation": "should PASS (genuinely supported)",
        "claim": "Nexus Cloud requires TLS 1.2 or higher for database connections.",
        "chunk_text": (
            "Nexus Cloud requires TLS 1.2 or higher for all database connections. "
            "If your database only supports TLS 1.0 or 1.1, the connection will "
            "fail with this error."
        ),
        "expect_supported": True,
    },
    {
        "name": "false_citation_wrong_topic",
        "expectation": "should FAIL (completely unrelated chunk)",
        "claim": "Nexus Cloud requires TLS 1.2 or higher for database connections.",
        "chunk_text": (
            "The Free plan allows up to 2 data sources, create up to 5 dashboards, "
            "and run up to 500 queries per month. Query results are cached for 1 hour."
        ),
        "expect_supported": False,
    },
    {
        "name": "false_citation_wrong_number",
        "expectation": "should FAIL (same topic, wrong specific fact)",
        "claim": "The Free plan allows up to 10 data sources.",
        "chunk_text": (
            "On the Free plan, you can connect up to 2 data sources, create up to "
            "5 dashboards, and run up to 500 queries per month."
        ),
        "expect_supported": False,
    },
    {
        "name": "false_citation_direct_contradiction",
        "expectation": "KNOWN WEAK SPOT — documented limitation, not a bug",
        "claim": "Nexus Cloud offers a native mobile app today.",
        "chunk_text": (
            "The following features are on the public roadmap but not yet "
            "available in any plan: real-time Salesforce sync, SAP integration, "
            "hardware security key (FIDO2) support for 2FA, and a native mobile app."
        ),
        "expect_supported": False,
    },
    {
        "name": "table_correct_citation",
        "expectation": "should PASS under the structured-content threshold — real table, true fact",
        "claim": "The Free plan allows up to 2 data sources.",
        "chunk_text": (
            "## Plan Comparison\n\n"
            "| Feature | Free | Pro | Enterprise |\n"
            "|---------|------|-----|------------|\n"
            "| Price | $0/month | $49/seat/month | Custom |\n"
            "| Data sources | 2 | Unlimited | Unlimited |\n"
            "| SLA uptime | None | 99.5% | 99.9% |"
        ),
        "expect_supported": True,
        "is_structured": True,
    },
    {
        "name": "table_wrong_number_citation",
        "expectation": "CALIBRATION CASE — must FAIL to prove the lowered structured threshold still discriminates on real table data, not just rubber-stamps every table",
        "claim": "The Free plan allows up to 20 data sources.",
        "chunk_text": (
            "## Plan Comparison\n\n"
            "| Feature | Free | Pro | Enterprise |\n"
            "|---------|------|-----|------------|\n"
            "| Price | $0/month | $49/seat/month | Custom |\n"
            "| Data sources | 2 | Unlimited | Unlimited |\n"
            "| SLA uptime | None | 99.5% | 99.9% |"
        ),
        "expect_supported": False,
        "is_structured": True,
    },
]


def main():
    cfg = load_config()
    ret_cfg = cfg["retrieval"]
    v_cfg = cfg["verification"]
    threshold = v_cfg["entailment_threshold"]
    structured_threshold = v_cfg["structured_content_threshold"]

    console.print(f"Loading cross-encoder ({ret_cfg['reranker_model']})...")
    reranker = CrossEncoderReranker(ret_cfg["reranker_model"], batch_size=ret_cfg["reranker_batch_size"])
    console.print(f"Prose threshold: {threshold}   Structured-content threshold: {structured_threshold}\n")

    results = []
    for case in CASES:
        score = reranker.score(case["claim"], [case["chunk_text"]])[0]
        eff_threshold = structured_threshold if case.get("is_structured") else threshold
        predicted_supported = score >= eff_threshold
        correct = predicted_supported == case["expect_supported"]
        results.append((case, score, predicted_supported, correct))

        status = "[green]PASS[/green]" if correct else "[red]FAIL[/red]"
        console.print(f"{status}  {case['name']}  ({case['expectation']})")
        console.print(f"      score={score:.4f}  threshold_used={eff_threshold}  predicted_supported={predicted_supported}  expected_supported={case['expect_supported']}")
        console.print(f"      claim: {case['claim']}")
        console.print()

    n_correct = sum(1 for *_, correct in results if correct)
    console.print(f"[bold]{n_correct}/{len(results)} adversarial cases behaved as expected[/bold]\n")

    if n_correct < len(results):
        console.print(
            "[yellow]Note: bge-reranker-base is a relevance model, not a strict "
            "NLI/entailment model. It reliably catches off-topic and factually-"
            "different citations, but can be fooled by a chunk that is highly "
            "topically relevant yet directly contradicts the claim (e.g. negation) "
            "— this is the documented tradeoff from the pre-build design decision "
            "to reuse the reranker as the verifier instead of adding a third model. "
            "Worth stating exactly this way in an interview, not hiding it.[/yellow]"
        )
    else:
        console.print(
            "[green]All cases passed, including the direct-contradiction case — "
            "the verifier is performing better than its documented worst-case "
            "expectation on this particular example.[/green]"
        )


if __name__ == "__main__":
    main()
