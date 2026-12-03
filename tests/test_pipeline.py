"""Automated tests for ERP Change Intelligence retrieval and brief generation."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from analyzer import (
    analyze_change_request_with_llm,
    generate_grounded_preview_brief,
    resolve_llm_config,
)
from models import ImplementationBrief
from retriever import ERPKnowledgeRetriever
from samples import DEFAULT_REQUEST

KB_DIR = Path(__file__).resolve().parent.parent / "kb"


def test_knowledge_base_loads_all_documents() -> None:
    retriever = ERPKnowledgeRetriever(KB_DIR)
    doc_ids = {d.doc_id for d in retriever.documents}
    assert len(retriever.documents) == 8
    assert {
        "INV-POL-014",
        "WH-ALLOC-008",
        "OTC-WF-021",
        "OTC-BO-005",
        "INC-HIST-412",
        "DEV-STD-003",
        "FIN-GL-019",
        "PROC-PO-007",
    }.issubset(doc_ids)


def test_retriever_surfaces_relevant_otc_inventory_docs() -> None:
    retriever = ERPKnowledgeRetriever(KB_DIR)
    results = retriever.retrieve(DEFAULT_REQUEST, top_k=6, min_score=0.20)
    retrieved_ids = [r.doc_id for r in results]

    assert len(results) >= 5
    assert "INV-POL-014" in retrieved_ids
    assert "OTC-WF-021" in retrieved_ids
    assert "OTC-BO-005" in retrieved_ids
    assert "INC-HIST-412" in retrieved_ids
    # Off-topic finance & procurement docs should not appear in top 6
    assert "FIN-GL-019" not in retrieved_ids
    assert "PROC-PO-007" not in retrieved_ids


def test_grounded_preview_brief_is_strictly_cited() -> None:
    retriever = ERPKnowledgeRetriever(KB_DIR)
    chunks = retriever.retrieve(DEFAULT_REQUEST, top_k=6, min_score=0.20)
    valid_ids = {c.doc_id for c in chunks}

    brief = generate_grounded_preview_brief(DEFAULT_REQUEST, chunks)
    assert isinstance(brief, ImplementationBrief)
    assert brief.relevant_rules_and_evidence
    assert all(rule.doc_id in valid_ids for rule in brief.relevant_rules_and_evidence)
    assert len(brief.missing_context_and_questions) >= 3
    assert len(brief.assumptions) >= 2
    assert len(brief.acceptance_criteria) >= 2
    assert len(brief.risk_assessment) >= 2
    assert len(brief.human_approval_checklist) >= 2

    md = brief.to_markdown()
    assert "# ERP Change Intelligence Brief" in md
    assert "INV-POL-014" in md


def test_llm_analyzer_filters_hallucinated_doc_ids() -> None:
    retriever = ERPKnowledgeRetriever(KB_DIR)
    chunks = retriever.retrieve(DEFAULT_REQUEST, top_k=4, min_score=0.20)
    valid_doc_id = chunks[0].doc_id

    mock_payload = {
        "readiness_verdict": "Needs Clarification Before Build",
        "executive_summary": "Grounded summary.",
        "business_objective": "Prevent overselling during sales order approval.",
        "affected_erp_modules": ["Core ERP (SD / Workflow Engine)"],
        "relevant_rules_and_evidence": [
            {
                "doc_id": valid_doc_id,
                "doc_title": chunks[0].title,
                "rule_summary": "Use Net_ATP rather than raw on-hand stock.",
                "relevance": "Defines available inventory formula.",
            },
            {
                "doc_id": "FAKE-DOC-999",
                "doc_title": "Hallucinated Doc",
                "rule_summary": "Made-up rule.",
                "relevance": "Should be stripped.",
            },
        ],
        "proposed_implementation_logic": [
            {
                "step": 1,
                "layer": "OrderApprovalService",
                "behavior": "Validate Net_ATP before transitioning to APPROVED.",
                "grounded_by": [valid_doc_id],
            }
        ],
        "missing_context_and_questions": [
            {
                "id": "Q-1",
                "question": "Does this include ZRE rush orders?",
                "why_it_matters": "ZRE currently bypasses ATP checks.",
                "recommended_owner": "Order Management Owner",
                "priority": "Blocker",
            }
        ],
        "assumptions": [
            {
                "assumption": "Use Net_ATP per INV-POL-014.",
                "rationale": "Standard commercial policy.",
                "risk_if_invalid": "Safety stock behavior differs.",
            }
        ],
        "acceptance_criteria": [
            {
                "id": "AC-1",
                "scenario": "Insufficient Net_ATP blocks approval",
                "given": "Net_ATP is 10",
                "when": "Approving order for 20",
                "then": "Approval is blocked",
            }
        ],
        "risk_assessment": [
            {
                "risk": "Concurrent approval race condition",
                "severity": "Critical",
                "mitigation": "Use row lock on ATP_POOL",
                "reference_doc_id": valid_doc_id,
            }
        ],
        "human_approval_checklist": [
            {
                "gate": "Functional Sign-Off",
                "approver_role": "Order Management Owner",
                "verification_required": "Confirm ZRE scope",
                "blocking": True,
            }
        ],
    }

    fake_response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(mock_payload)))]
    )
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = fake_response

    with patch("analyzer.OpenAI", return_value=mock_client):
        brief = analyze_change_request_with_llm(
            request_text=DEFAULT_REQUEST,
            retrieved_chunks=chunks,
            api_key="test-key",
            base_url="https://api.groq.com/openai/v1",
            model="llama-3.3-70b-versatile",
            provider_label="Groq",
        )

    cited_ids = {r.doc_id for r in brief.relevant_rules_and_evidence}
    assert cited_ids == {valid_doc_id}
    assert "FAKE-DOC-999" not in cited_ids
    assert brief.generation_mode == "Live LLM (Groq)"


def test_resolve_llm_config_defaults_to_groq(monkeypatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)

    cfg = resolve_llm_config()
    assert cfg["provider"] == "groq"
    assert cfg["base_url"] == "https://api.groq.com/openai/v1"
    assert cfg["model"] == "llama-3.3-70b-versatile"


def test_streamlit_app_renders_and_generates_brief() -> None:
    from streamlit.testing.v1 import AppTest

    app_path = Path(__file__).resolve().parent.parent / "main.py"
    at = AppTest.from_file(str(app_path), default_timeout=15).run()
    assert not at.exception
    assert len(at.metric) == 5
    assert at.metric[0].value == "6"

    # Switch scenario and regenerate
    at.selectbox(key="selected_preset").select_index(1).run()
    at.button[0].click().run()
    assert not at.exception
    assert "regional warehouses" in at.text_area[0].value.lower()

    # Reset back to primary demo
    at.button[1].click().run()
    assert not at.exception
    assert at.text_area[0].value == DEFAULT_REQUEST
