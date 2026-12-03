"""LLM and grounded-preview analyzer for generating ERP implementation briefs."""

from __future__ import annotations

import json
import os
import re
from typing import Any

from openai import OpenAI

from models import (
    AcceptanceCriterion,
    ApprovalChecklistItem,
    AssumptionItem,
    ClarificationQuestion,
    ImplementationBrief,
    ProposedLogicStep,
    RetrievedChunk,
    RiskItem,
    RuleEvidence,
)

DEFAULT_GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"

SYSTEM_PROMPT = """You are a Principal ERP Forward Deployed Engineer & Systems Architect.

Your job is to convert a vague enterprise ERP change request into an implementation-ready engineering brief BEFORE development begins, grounded strictly in the retrieved ERP knowledge base documents.

CRITICAL GROUNDING RULES:
1. Cite ONLY document IDs (`doc_id`) that actually appear in the provided RETRIEVED ERP CONTEXT.
2. NEVER invent ERP rules, thresholds, table names, SLA numbers, or workflow states that are not present in the retrieved context.
3. When the request is ambiguous or omits decisions required by the retrieved rules (such as order types, ATP formula, partial delivery, MTO/Service exclusions, hold vs. reject behavior, or cross-plant sourcing), explicitly capture those gaps in `missing_context_and_questions` and state tentative choices in `assumptions`.
4. Incorporate historical incident lessons and engineering/CAB standards whenever present in the retrieved context.
5. Output ONLY valid JSON matching the exact schema below—no markdown prose outside JSON.

REQUIRED JSON SCHEMA:
{
  "readiness_verdict": "Needs Clarification Before Build" | "Ready for Scoped Prototype" | "High-Risk / CAB Review Required",
  "executive_summary": "2-3 sentence executive summary of the requested change, key architectural impact, and why clarification/governance is needed.",
  "business_objective": "Clear statement of the business goal and operational problem being solved.",
  "affected_erp_modules": ["List of affected ERP modules/layers based on retrieved context"],
  "relevant_rules_and_evidence": [
    {
      "doc_id": "EXACT_DOC_ID",
      "doc_title": "Exact document title",
      "rule_summary": "Concise rule, threshold, or historical incident finding from the doc",
      "relevance": "How this directly constrains or shapes implementation"
    }
  ],
  "proposed_implementation_logic": [
    {
      "step": 1,
      "layer": "Architectural layer (e.g., Domain Service, ATP Engine, Data/Locking, Feature Flag, Audit Log)",
      "behavior": "Specific, implementation-ready behavior or pseudo-logic referencing retrieved objects/states",
      "grounded_by": ["EXACT_DOC_ID"]
    }
  ],
  "missing_context_and_questions": [
    {
      "id": "Q-1",
      "question": "Specific unresolved business or technical question",
      "why_it_matters": "Concrete failure mode or ambiguity if left unanswered",
      "recommended_owner": "Specific business/ERP owner role",
      "priority": "Blocker" | "High" | "Medium"
    }
  ],
  "assumptions": [
    {
      "assumption": "Explicit working assumption made for this brief",
      "rationale": "Why this assumption is reasonable given the retrieved docs",
      "risk_if_invalid": "What breaks or changes if stakeholders disagree"
    }
  ],
  "acceptance_criteria": [
    {
      "id": "AC-1",
      "scenario": "Short scenario title",
      "given": "Initial ERP state / preconditions",
      "when": "Triggering action",
      "then": "Expected verifiable ERP outcome"
    }
  ],
  "risk_assessment": [
    {
      "risk": "Specific operational, concurrency, or business continuity risk",
      "severity": "Critical" | "High" | "Medium" | "Low",
      "mitigation": "Concrete technical or rollout mitigation grounded in retrieved standards",
      "reference_doc_id": "EXACT_DOC_ID or null"
    }
  ],
  "human_approval_checklist": [
    {
      "gate": "Approval gate name",
      "approver_role": "Role responsible for sign-off",
      "verification_required": "What must be verified before production rollout",
      "blocking": true
    }
  ]
}"""


def _format_context_block(chunks: list[RetrievedChunk]) -> str:
    if not chunks:
        return "NO RELEVANT ERP DOCUMENTS WERE RETRIEVED FROM THE KNOWLEDGE BASE."
    blocks: list[str] = []
    for chunk in chunks:
        blocks.append(
            f"=== DOCUMENT [{chunk.doc_id}] ===\n"
            f"Title: {chunk.title}\n"
            f"Domain: {chunk.domain} | System: {chunk.system} | Type: {chunk.doc_type}\n"
            f"Owner: {chunk.owner} | Last Updated: {chunk.last_updated} | Relevance Score: {chunk.score:.3f}\n"
            f"Matched Terms: {', '.join(chunk.matched_terms) or 'N/A'}\n"
            f"Content:\n{chunk.excerpt}\n"
        )
    return "\n".join(blocks)


def _extract_json_payload(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def resolve_llm_config(
    provider: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
) -> dict[str, str]:
    """Resolve provider settings from explicit UI overrides or environment variables."""
    env_provider = (provider or os.getenv("LLM_PROVIDER", "")).strip().lower()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    custom_base = (base_url or os.getenv("OPENAI_BASE_URL", "")).strip()

    chosen_key = (api_key or "").strip()
    if not chosen_key:
        if env_provider == "openai":
            chosen_key = openai_key or groq_key
        else:
            chosen_key = groq_key or openai_key

    if not env_provider:
        if groq_key or (chosen_key.startswith("gsk_")):
            env_provider = "groq"
        elif openai_key or custom_base:
            env_provider = "openai"
        else:
            env_provider = "groq"

    if env_provider == "groq":
        resolved_base = custom_base or DEFAULT_GROQ_BASE_URL
        resolved_model = (model or os.getenv("LLM_MODEL", "")).strip() or DEFAULT_GROQ_MODEL
    else:
        resolved_base = custom_base or "https://api.openai.com/v1"
        resolved_model = (model or os.getenv("LLM_MODEL", "")).strip() or DEFAULT_OPENAI_MODEL

    return {
        "provider": env_provider,
        "api_key": chosen_key,
        "base_url": resolved_base,
        "model": resolved_model,
    }


def analyze_change_request_with_llm(
    request_text: str,
    retrieved_chunks: list[RetrievedChunk],
    api_key: str,
    base_url: str,
    model: str,
    provider_label: str = "Live LLM",
) -> ImplementationBrief:
    """Call Groq or any OpenAI-compatible chat completion API and validate output."""
    client = OpenAI(api_key=api_key, base_url=base_url, timeout=45.0)

    user_prompt = (
        f"ERP CHANGE REQUEST:\n{request_text.strip()}\n\n"
        f"RETRIEVED ERP CONTEXT ({len(retrieved_chunks)} documents):\n"
        f"{_format_context_block(retrieved_chunks)}\n\n"
        "Generate the structured Implementation Brief JSON strictly grounded in the documents above."
    )

    kwargs: dict[str, Any] = {
        "model": model,
        "temperature": 0.15,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
    }

    try:
        response = client.chat.completions.create(**kwargs)
    except Exception:
        # Some OpenAI-compatible endpoints do not support response_format=json_object
        kwargs.pop("response_format", None)
        response = client.chat.completions.create(**kwargs)

    raw_content = response.choices[0].message.content or ""
    payload = _extract_json_payload(raw_content)
    payload["request_text"] = request_text.strip()
    payload["generation_mode"] = f"Live LLM ({provider_label})"
    payload["model_used"] = model

    # Filter out any hallucinated doc_ids that were not actually retrieved
    valid_ids = {c.doc_id for c in retrieved_chunks}
    if "relevant_rules_and_evidence" in payload and valid_ids:
        payload["relevant_rules_and_evidence"] = [
            item
            for item in payload["relevant_rules_and_evidence"]
            if item.get("doc_id") in valid_ids
        ]

    return ImplementationBrief.model_validate(payload)


def generate_grounded_preview_brief(
    request_text: str,
    retrieved_chunks: list[RetrievedChunk],
) -> ImplementationBrief:
    """Deterministic fallback synthesizer grounded strictly in retrieved documents.

    Used when no API key is configured so reviewers can still inspect the end-to-end
    retrieval-to-brief workflow locally without external credentials.
    """
    retrieved_ids = {c.doc_id for c in retrieved_chunks}
    chunk_by_id = {c.doc_id: c for c in retrieved_chunks}

    evidence: list[RuleEvidence] = []
    for chunk in retrieved_chunks:
        first_rule_line = next(
            (
                line.strip("- *#").strip()
                for line in chunk.excerpt.splitlines()
                if line.strip() and not line.strip().startswith("#") and line.strip() != "---"
            ),
            chunk.section_heading,
        )
        evidence.append(
            RuleEvidence(
                doc_id=chunk.doc_id,
                doc_title=chunk.title,
                rule_summary=first_rule_line[:240],
                relevance=(
                    f"Retrieved for {chunk.domain} ({chunk.doc_type}) with score "
                    f"{chunk.score:.2f} matching terms: {', '.join(chunk.matched_terms) or 'domain context'}."
                ),
            )
        )

    modules = sorted({chunk.system for chunk in retrieved_chunks}) or ["Core ERP (General)"]

    is_approval_atp = any(
        k in request_text.lower()
        for k in ("sales order", "approv", "inventory", "stock", "atp", "backorder")
    )

    logic_steps: list[ProposedLogicStep] = []
    questions: list[ClarificationQuestion] = []
    assumptions: list[AssumptionItem] = []
    criteria: list[AcceptanceCriterion] = []
    risks: list[RiskItem] = []
    checklist: list[ApprovalChecklistItem] = []

    if is_approval_atp and retrieved_chunks:
        if "OTC-WF-021" in retrieved_ids or "DEV-STD-003" in retrieved_ids:
            logic_steps.append(
                ProposedLogicStep(
                    step=1,
                    layer="Domain Workflow Layer (OrderApprovalService)",
                    behavior=(
                        "Enforce inventory validation inside the central OrderApprovalService / "
                        "USEREXIT_APPROVAL_CHECK transition (PENDING_APPROVAL -> APPROVED) so interactive "
                        "UI approvals, BatchApproveOrdersJob, and JOB_EDI_ORDER_RELEASE share one gate."
                    ),
                    grounded_by=[d for d in ("OTC-WF-021", "DEV-STD-003", "INC-HIST-412") if d in retrieved_ids],
                )
            )
        if "INV-POL-014" in retrieved_ids:
            logic_steps.append(
                ProposedLogicStep(
                    step=len(logic_steps) + 1,
                    layer="ATP Validation & Concurrency Control",
                    behavior=(
                        "Evaluate Net_ATP (Unrestricted_OnHand - Hard_Reserved_Qty - Quality_Inspection_Hold "
                        "- Safety_Stock_Buffer + Confirmed_Inbound_Within_LeadTime) and acquire an atomic "
                        "VERSION_NO / row lock on ATP_POOL before committing APPROVED status."
                    ),
                    grounded_by=[d for d in ("INV-POL-014", "INC-HIST-412") if d in retrieved_ids],
                )
            )
        if "OTC-BO-005" in retrieved_ids or "WH-ALLOC-008" in retrieved_ids:
            logic_steps.append(
                ProposedLogicStep(
                    step=len(logic_steps) + 1,
                    layer="Line-Type & Allocation Policy Filter",
                    behavior=(
                        "Exclude MTO (TAB/TAS) and SERVICE (DIEN) lines from warehouse ATP blocking; "
                        "respect AllowPartialDelivery (KNVV-KZTLF) and cross-plant sourcing rules "
                        "(AllowCrossPlantSourcing, freight delta <= 8%, excluding CONS_* and QUAR_99)."
                    ),
                    grounded_by=[d for d in ("OTC-BO-005", "WH-ALLOC-008") if d in retrieved_ids],
                )
            )
        if "DEV-STD-003" in retrieved_ids:
            logic_steps.append(
                ProposedLogicStep(
                    step=len(logic_steps) + 1,
                    layer="Feature Flag & Audit Logging",
                    behavior=(
                        "Guard enforcement with ZCFG_FEATURE_FLAGS (ENFORCE_ATP_ON_APPROVAL) supporting "
                        "LOG_ONLY shadow mode first, and log every blocked/held attempt to ZLOG_APPROVAL_EVENTS "
                        "within the <250 ms p95 approval SLA."
                    ),
                    grounded_by=["DEV-STD-003"],
                )
            )

        questions = [
            ClarificationQuestion(
                id="Q-1",
                question="Should 'available inventory' strictly use Net_ATP (including safety stock & 3-day inbound ASN) or physical Unrestricted_OnHand only?",
                why_it_matters="INV-POL-014 defines Net_ATP with safety stock buffers and confirmed inbound POs; using raw on-hand stock violates commercial commitment policy.",
                recommended_owner="Global Supply Chain Ops (INV-POL-014 Owner)",
                priority="Blocker",
            ),
            ClarificationQuestion(
                id="Q-2",
                question="When Requested_Qty > Net_ATP, should approval transition the order to a soft HOLD_INVENTORY / BACKORDER_PENDING state or hard-reject approval?",
                why_it_matters="INC-2025-0302 caused a 40% EDI throughput drop when orders were hard-rejected instead of respecting AllowPartialDelivery (OTC-BO-005).",
                recommended_owner="Order Management Functional Owner",
                priority="Blocker",
            ),
            ClarificationQuestion(
                id="Q-3",
                question="Does this rule apply to Rush Orders (ZRE with EmergencyOverride=TRUE), Automated EDI (ZEDI), and Consignment (ZSO)?",
                why_it_matters="OTC-WF-021 and INC-2025-0114 show ZRE and ZEDI have separate bypass/batch paths that previously caused negative ATP.",
                recommended_owner="Order Management & Regional Sales Ops",
                priority="High",
            ),
            ClarificationQuestion(
                id="Q-4",
                question="Should approval automatically check Secondary Regional DCs when Primary Plant Net_ATP is insufficient (WH-ALLOC-008), or validate Primary Plant only?",
                why_it_matters="Cross-plant checks affect freight margin (<=8% threshold) and p95 <250 ms latency budget (DEV-STD-003).",
                recommended_owner="Regional Logistics & Fulfillment Lead",
                priority="Medium",
            ),
        ]

        assumptions = [
            AssumptionItem(
                assumption="Available inventory is defined as Net_ATP per INV-POL-014 rather than raw StockOnHand.",
                rationale="INV-POL-014 explicitly prohibits using physical on-hand stock directly for commercial commitments.",
                risk_if_invalid="If business stakeholders expect physical-only checks, orders with safety stock or 3-day inbound ASNs will behave unexpectedly.",
            ),
            AssumptionItem(
                assumption="MTO (TAB/TAS) and SERVICE (DIEN) line items are exempt from warehouse stock blocking.",
                rationale="OTC-BO-005 and INC-2025-0302 state zero warehouse stock is valid and expected for MTO/Service lines.",
                risk_if_invalid="Without exemption, valid make-to-order and service contracts will be blocked at approval.",
            ),
            AssumptionItem(
                assumption="Initial rollout runs in LOG_ONLY shadow mode for 5 business days via ZCFG_FEATURE_FLAGS.",
                rationale="DEV-STD-003 mandates feature-flagged shadow validation before enabling revenue-blocking checks.",
                risk_if_invalid="Immediate hard blocking without shadow telemetry risks repeating INC-2025-0302 EDI disruptions.",
            ),
        ]

        criteria = [
            AcceptanceCriterion(
                id="AC-1",
                scenario="Standard ZOR order exceeding Net_ATP is blocked from APPROVED status",
                given="SKU MAT-100 has Net_ATP = 50 in Primary Plant and customer AllowPartialDelivery = FALSE",
                when="Approver or BatchApproveOrdersJob attempts to approve a ZOR order requesting 80 units",
                then="Approval is prevented, order enters hold state, ZLOG_APPROVAL_EVENTS records shortfall=30, and ATP_POOL is unchanged.",
            ),
            AcceptanceCriterion(
                id="AC-2",
                scenario="Concurrent approvals cannot double-allocate shared ATP",
                given="SKU MAT-8842 has Net_ATP = 100 and two pending orders each request 70 units",
                when="BatchApproveOrdersJob and UI approval run simultaneously",
                then="Only one order transitions to APPROVED with RESERVATION_LOCK=70; the second fails optimistic/row lock with remaining Net_ATP=30.",
            ),
            AcceptanceCriterion(
                id="AC-3",
                scenario="MTO / SERVICE lines are not falsely blocked",
                given="A sales order contains a SERVICE (DIEN) line with zero warehouse stock",
                when="OrderApprovalService validates the order",
                then="ATP check skips the SERVICE line and commercial approval proceeds normally.",
            ),
        ]

        risks = [
            RiskItem(
                risk="Concurrent batch + UI approval race condition causing double-allocation oversell",
                severity="Critical",
                mitigation="Execute Net_ATP check and atomic RESERVATION_LOCK inside the same DB transaction using VERSION_NO / row lock.",
                reference_doc_id="INC-HIST-412" if "INC-HIST-412" in retrieved_ids else None,
            ),
            RiskItem(
                risk="Bypass through ZRE Rush Orders or JOB_EDI_ORDER_RELEASE if check is placed only in UI",
                severity="High",
                mitigation="Enforce validation inside OrderApprovalService / USEREXIT_APPROVAL_CHECK rather than UI controller.",
                reference_doc_id="DEV-STD-003" if "DEV-STD-003" in retrieved_ids else None,
            ),
            RiskItem(
                risk="False blocking of EDI / partial-delivery / MTO orders impacting revenue throughput",
                severity="High",
                mitigation="Filter ItemCategory (MTO/SERVICE), honor AllowPartialDelivery, and enable 5-day LOG_ONLY shadow mode.",
                reference_doc_id="OTC-BO-005" if "OTC-BO-005" in retrieved_ids else None,
            ),
        ]

        checklist = [
            ApprovalChecklistItem(
                gate="Functional Policy Alignment",
                approver_role="Order Management Functional Owner",
                verification_required="Confirm hold state vs. hard rejection and ZRE/ZEDI exception rules.",
                blocking=True,
            ),
            ApprovalChecklistItem(
                gate="Inventory & ATP Sign-Off",
                approver_role="Supply Chain Inventory Lead",
                verification_required="Confirm Net_ATP formula, safety stock handling, and VIP pool exclusion.",
                blocking=True,
            ),
            ApprovalChecklistItem(
                gate="Production Governance & Rollout",
                approver_role="Change Advisory Board (CAB)",
                verification_required="Verify ZCFG_FEATURE_FLAGS rollback toggle, <250 ms p95 batch benchmark, and 5-day shadow plan.",
                blocking=True,
            ),
        ]
    else:
        # Generic grounded fallback for any other custom request
        top_ids = [c.doc_id for c in retrieved_chunks[:3]]
        logic_steps = [
            ProposedLogicStep(
                step=idx + 1,
                layer=f"{chunk.domain} ({chunk.system})",
                behavior=(
                    f"Align requested change with {chunk.doc_id} ({chunk.title}) section "
                    f"'{chunk.section_heading}' and enforce validation in core domain/workflow services."
                ),
                grounded_by=[chunk.doc_id],
            )
            for idx, chunk in enumerate(retrieved_chunks[:3])
        ]
        if not logic_steps:
            logic_steps = [
                ProposedLogicStep(
                    step=1,
                    layer="Discovery / Knowledge Ingestion",
                    behavior="No matching ERP policies were found in the current KB; ingest relevant process docs before designing code.",
                    grounded_by=[],
                )
            ]

        questions = [
            ClarificationQuestion(
                id="Q-1",
                question="Which exact ERP order types, company codes, or organizational units are in scope?",
                why_it_matters="Retrieved policies vary across standard, rush, EDI, and exception flows; un-scoped rules risk unintended blocking.",
                recommended_owner=chunk_by_id[top_ids[0]].owner if top_ids else "ERP Functional Owner",
                priority="Blocker",
            ),
            ClarificationQuestion(
                id="Q-2",
                question="Should non-compliant transactions be placed on an operational hold queue or hard-rejected?",
                why_it_matters="Hard rejection can disrupt automated batch/EDI channels if exception paths are not defined.",
                recommended_owner="Process Owner & ERP Sustainment",
                priority="High",
            ),
        ]
        assumptions = [
            AssumptionItem(
                assumption="Change will be guarded behind a configurable feature flag and audit log before full enforcement.",
                rationale="Follows enterprise ERP change governance practices where available in KB.",
                risk_if_invalid="Direct hard enforcement without shadow logging increases rollback risk.",
            )
        ]
        criteria = [
            AcceptanceCriterion(
                id="AC-1",
                scenario="Primary validation rule enforces policy constraints consistently across UI and batch paths",
                given="Relevant master data and transaction preconditions from retrieved ERP policies",
                when="The requested change trigger executes via UI or scheduled batch job",
                then="System enforces the rule deterministically and records an audit event.",
            )
        ]
        risks = [
            RiskItem(
                risk="Incomplete policy coverage in synthetic KB or unverified edge cases across batch/API channels",
                severity="High",
                mitigation="Conduct functional discovery workshop and run shadow-mode telemetry prior to cutover.",
                reference_doc_id=top_ids[0] if top_ids else None,
            )
        ]
        checklist = [
            ApprovalChecklistItem(
                gate="Functional & Technical Review",
                approver_role="ERP Functional Owner & Platform Architect",
                verification_required="Confirm scope, edge cases, and rollback plan against retrieved policies.",
                blocking=True,
            )
        ]

    verdict = "Needs Clarification Before Build"
    if not retrieved_chunks:
        summary = (
            "No matching ERP documents were retrieved for this request. Before any implementation begins, "
            "the relevant business policies, workflow specs, and governance standards must be gathered."
        )
    else:
        cited_list = ", ".join(c.doc_id for c in retrieved_chunks)
        summary = (
            f"Retrieved {len(retrieved_chunks)} relevant ERP context document(s) ({cited_list}). "
            "Implementation requires resolving key policy ambiguities (stock definition, order-type exceptions, "
            "and hold vs. reject behavior) and mitigating concurrency/throughput risks documented in historical incidents."
        )

    return ImplementationBrief(
        request_text=request_text.strip(),
        readiness_verdict=verdict,
        executive_summary=summary,
        business_objective=(
            f"Implement the requested ERP control ('{request_text.strip()}') reliably across interactive and "
            "automated channels without violating existing fulfillment, exception, or concurrency guarantees."
        ),
        affected_erp_modules=modules,
        relevant_rules_and_evidence=evidence,
        proposed_implementation_logic=logic_steps,
        missing_context_and_questions=questions,
        assumptions=assumptions,
        acceptance_criteria=criteria,
        risk_assessment=risks,
        human_approval_checklist=checklist,
        generation_mode="Grounded Offline Preview (No API Key)",
        model_used="Deterministic Context Synthesizer",
    )
