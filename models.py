"""Structured data models for ERP Change Intelligence."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class KBDocument(BaseModel):
    """Represents a synthetic ERP knowledge base document."""

    doc_id: str
    title: str
    domain: str
    system: str
    owner: str
    last_updated: str
    doc_type: str
    tags: list[str] = Field(default_factory=list)
    file_path: str
    content: str


class RetrievedChunk(BaseModel):
    """A retrieved knowledge base section or document with relevance scoring."""

    doc_id: str
    title: str
    domain: str
    system: str
    owner: str
    doc_type: str
    last_updated: str
    section_heading: str
    excerpt: str
    score: float = Field(ge=0.0, le=1.0)
    matched_terms: list[str] = Field(default_factory=list)


class RuleEvidence(BaseModel):
    """An ERP rule or historical fact grounded in a retrieved KB document."""

    doc_id: str = Field(description="Exact ID of the retrieved KB document, e.g. INV-POL-014")
    doc_title: str
    rule_summary: str = Field(description="Concise rule or historical finding from the document")
    relevance: str = Field(description="Why this rule constrains or shapes the requested change")


class ProposedLogicStep(BaseModel):
    """An implementation-ready design step grounded in ERP context."""

    step: int
    layer: str = Field(description="Architectural layer, e.g. Domain Service, ATP Engine, Audit Log")
    behavior: str = Field(description="Concrete technical/functional logic to implement")
    grounded_by: list[str] = Field(
        default_factory=list,
        description="List of KB doc IDs supporting this step",
    )


class ClarificationQuestion(BaseModel):
    """Missing business context or ambiguity requiring stakeholder resolution."""

    id: str
    question: str
    why_it_matters: str
    recommended_owner: str
    priority: Literal["Blocker", "High", "Medium"]


class AssumptionItem(BaseModel):
    """Explicit assumption made where the KB or request is silent."""

    assumption: str
    rationale: str
    risk_if_invalid: str


class AcceptanceCriterion(BaseModel):
    """Testable Given/When/Then acceptance criterion."""

    id: str
    scenario: str
    given: str
    when: str
    then: str


class RiskItem(BaseModel):
    """Operational, architectural, or business risk."""

    risk: str
    severity: Literal["Critical", "High", "Medium", "Low"]
    mitigation: str
    reference_doc_id: str | None = None


class ApprovalChecklistItem(BaseModel):
    """Human-in-the-loop governance and sign-off item."""

    gate: str
    approver_role: str
    verification_required: str
    blocking: bool = True


class ImplementationBrief(BaseModel):
    """Complete structured ERP Change Intelligence brief."""

    request_text: str
    readiness_verdict: Literal[
        "Needs Clarification Before Build",
        "Ready for Scoped Prototype",
        "High-Risk / CAB Review Required",
    ]
    executive_summary: str
    business_objective: str
    affected_erp_modules: list[str]
    relevant_rules_and_evidence: list[RuleEvidence]
    proposed_implementation_logic: list[ProposedLogicStep]
    missing_context_and_questions: list[ClarificationQuestion]
    assumptions: list[AssumptionItem]
    acceptance_criteria: list[AcceptanceCriterion]
    risk_assessment: list[RiskItem]
    human_approval_checklist: list[ApprovalChecklistItem]
    generation_mode: str = Field(
        default="Live LLM",
        description="Indicates whether output came from Live LLM or Grounded Offline Preview",
    )
    model_used: str = Field(default="N/A")

    def to_markdown(self) -> str:
        """Render the structured brief as clean, shareable engineering Markdown."""
        lines = [
            f"# ERP Change Intelligence Brief",
            f"",
            f"**Readiness Verdict:** {self.readiness_verdict}",
            f"**Generation Mode:** {self.generation_mode} (`{self.model_used}`)",
            f"**Affected ERP Modules:** {', '.join(self.affected_erp_modules)}",
            f"",
            f"## Change Request",
            f"> {self.request_text}",
            f"",
            f"## Executive Summary",
            f"{self.executive_summary}",
            f"",
            f"## Business Objective",
            f"{self.business_objective}",
            f"",
            f"## Relevant ERP Rules & Evidence",
        ]
        for item in self.relevant_rules_and_evidence:
            lines.append(
                f"- **[{item.doc_id}] {item.doc_title}**: {item.rule_summary} "
                f"*(Relevance: {item.relevance})*"
            )

        lines.extend(["", "## Proposed Implementation Logic"])
        for step in self.proposed_implementation_logic:
            refs = ", ".join(step.grounded_by) if step.grounded_by else "N/A"
            lines.append(
                f"{step.step}. **{step.layer}** — {step.behavior} *(Grounded by: {refs})*"
            )

        lines.extend(["", "## Missing Context & Clarification Questions"])
        for q in self.missing_context_and_questions:
            lines.append(
                f"- **[{q.priority}] {q.id}: {q.question}**  \n"
                f"  - *Why it matters:* {q.why_it_matters}  \n"
                f"  - *Owner:* {q.recommended_owner}"
            )

        lines.extend(["", "## Assumptions"])
        for a in self.assumptions:
            lines.append(
                f"- **{a.assumption}**  \n"
                f"  - *Rationale:* {a.rationale}  \n"
                f"  - *Risk if invalid:* {a.risk_if_invalid}"
            )

        lines.extend(["", "## Acceptance Criteria"])
        for ac in self.acceptance_criteria:
            lines.append(
                f"- **{ac.id} — {ac.scenario}**  \n"
                f"  - **Given:** {ac.given}  \n"
                f"  - **When:** {ac.when}  \n"
                f"  - **Then:** {ac.then}"
            )

        lines.extend(["", "## Risk Assessment"])
        for r in self.risk_assessment:
            ref = f" [{r.reference_doc_id}]" if r.reference_doc_id else ""
            lines.append(
                f"- **[{r.severity}]{ref} {r.risk}**  \n"
                f"  - *Mitigation:* {r.mitigation}"
            )

        lines.extend(["", "## Human Approval Checklist"])
        for item in self.human_approval_checklist:
            gate_type = "Blocking" if item.blocking else "Advisory"
            lines.append(
                f"- [ ] **{item.gate}** ({gate_type} — *{item.approver_role}*): "
                f"{item.verification_required}"
            )

        return "\n".join(lines)
