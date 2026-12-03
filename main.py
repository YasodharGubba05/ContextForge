"""ERP Change Intelligence — Streamlit Application.

Inspired by Dodge AI's contextual ERP engineering workflow: retrieves fragmented
enterprise policies, workflows, historical incidents, and dev standards before
generating a grounded, implementation-ready brief with explicit gaps and human
approval gates.
"""

from __future__ import annotations

import html
from pathlib import Path

from dotenv import load_dotenv
import streamlit as st

from analyzer import (
    DEFAULT_GROQ_BASE_URL,
    DEFAULT_GROQ_MODEL,
    DEFAULT_OPENAI_MODEL,
    analyze_change_request_with_llm,
    generate_grounded_preview_brief,
    resolve_llm_config,
)
from models import ImplementationBrief, RetrievedChunk
from retriever import ERPKnowledgeRetriever
from samples import DEFAULT_REQUEST, SAMPLE_REQUESTS

load_dotenv()

KB_DIR = Path(__file__).parent / "kb"

st.set_page_config(
    page_title="ERP Change Intelligence",
    page_icon="⚙️",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
            max-width: 1440px;
        }
        .eci-header {
            background: linear-gradient(135deg, #0f172a 0%, #1e293b 65%, #172554 100%);
            border: 1px solid #334155;
            border-radius: 12px;
            padding: 1.25rem 1.5rem;
            margin-bottom: 1.1rem;
            color: #f8fafc;
        }
        .eci-header-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 0.75rem;
        }
        .eci-title {
            font-size: 1.55rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            margin: 0;
            color: #ffffff;
        }
        .eci-subtitle {
            font-size: 0.92rem;
            color: #cbd5e1;
            margin-top: 0.35rem;
            margin-bottom: 0;
        }
        .eci-badge {
            display: inline-block;
            padding: 0.22rem 0.65rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            letter-spacing: 0.02em;
        }
        .badge-live {
            background: rgba(16, 185, 129, 0.18);
            color: #6ee7b7;
            border: 1px solid rgba(16, 185, 129, 0.45);
        }
        .badge-preview {
            background: rgba(245, 158, 11, 0.18);
            color: #fcd34d;
            border: 1px solid rgba(245, 158, 11, 0.45);
        }
        .eci-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 10px;
            padding: 1rem 1.15rem;
            margin-bottom: 0.85rem;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        }
        .eci-card-dark {
            background: #f8fafc;
            border: 1px solid #cbd5e1;
            border-radius: 10px;
            padding: 0.95rem 1.1rem;
            margin-bottom: 0.8rem;
        }
        .eci-section-label {
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #475569;
            margin-bottom: 0.35rem;
        }
        .doc-pill {
            display: inline-block;
            background: #eff6ff;
            color: #1d4ed8;
            border: 1px solid #bfdbfe;
            border-radius: 6px;
            padding: 0.12rem 0.45rem;
            font-size: 0.75rem;
            font-weight: 600;
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            margin-right: 0.35rem;
        }
        .sev-critical {
            background: #fef2f2;
            color: #b91c1c;
            border: 1px solid #fecaca;
        }
        .sev-high {
            background: #fff7ed;
            color: #c2410c;
            border: 1px solid #fed7aa;
        }
        .sev-medium {
            background: #fefce8;
            color: #a16207;
            border: 1px solid #fef08a;
        }
        .sev-low {
            background: #f0fdf4;
            color: #15803d;
            border: 1px solid #bbf7d0;
        }
        .verdict-banner {
            border-radius: 8px;
            padding: 0.75rem 1rem;
            margin-bottom: 0.9rem;
            border-left: 4px solid #d97706;
            background: #fffbeb;
            color: #78350f;
        }
        .verdict-ready {
            border-left-color: #059669;
            background: #ecfdf5;
            color: #065f46;
        }
        .verdict-cab {
            border-left-color: #dc2626;
            background: #fef2f2;
            color: #991b1b;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_resource
def get_retriever() -> ERPKnowledgeRetriever:
    return ERPKnowledgeRetriever(KB_DIR)


def _severity_badge_html(label: str) -> str:
    norm = label.strip().lower()
    if norm in ("critical", "blocker"):
        cls = "sev-critical"
    elif norm == "high":
        cls = "sev-high"
    elif norm == "medium":
        cls = "sev-medium"
    else:
        cls = "sev-low"
    return f'<span class="eci-badge {cls}">{html.escape(label)}</span>'


def _render_sidebar(retriever: ERPKnowledgeRetriever) -> tuple[dict[str, str], int, float, bool]:
    with st.sidebar:
        st.markdown("### ⚙️ Engine Configuration")
        provider_choice = st.selectbox(
            "LLM Provider",
            options=["Groq (Recommended)", "OpenAI-Compatible"],
            index=0,
        )
        provider_key = "groq" if provider_choice.startswith("Groq") else "openai"

        env_cfg = resolve_llm_config(provider=provider_key)
        default_model = (
            DEFAULT_GROQ_MODEL if provider_key == "groq" else DEFAULT_OPENAI_MODEL
        )
        if env_cfg["model"] and env_cfg["provider"] == provider_key:
            default_model = env_cfg["model"]

        api_key = st.text_input(
            "API Key",
            value=env_cfg["api_key"],
            type="password",
            help="Reads GROQ_API_KEY or OPENAI_API_KEY from .env automatically. Leave blank for Grounded Offline Preview.",
        )
        model_name = st.text_input("Model", value=default_model)
        base_url = st.text_input(
            "Base URL",
            value=DEFAULT_GROQ_BASE_URL if provider_key == "groq" else env_cfg["base_url"],
        )
        force_offline = st.toggle(
            "Force Grounded Offline Preview",
            value=False,
            help="Synthesizes the brief deterministically from retrieved KB docs without calling an external LLM.",
        )

        st.divider()
        st.markdown("### 🔎 Retrieval Controls")
        top_k = st.slider("Max Context Documents", min_value=2, max_value=8, value=6)
        min_score = st.slider(
            "Min Relevance Score", min_value=0.05, max_value=0.50, value=0.20, step=0.05
        )

        st.divider()
        st.markdown(f"### 📚 ERP Knowledge Base ({len(retriever.documents)} docs)")
        st.caption(
            "Synthetic enterprise landscape covering policies, workflows, incident post-mortems, and engineering standards."
        )
        for doc in retriever.documents:
            with st.expander(f"`{doc.doc_id}` · {doc.domain}"):
                st.markdown(f"**{doc.title}**")
                st.caption(
                    f"System: {doc.system} | Owner: {doc.owner} | Updated: {doc.last_updated}"
                )
                st.markdown(doc.content)

    cfg = {
        "provider": provider_key,
        "api_key": api_key.strip(),
        "base_url": base_url.strip(),
        "model": model_name.strip(),
    }
    return cfg, top_k, min_score, force_offline


def _render_retrieved_context_panel(chunks: list[RetrievedChunk]) -> None:
    st.markdown("#### 🔍 Retrieved ERP Context")
    if not chunks:
        st.warning(
            "No knowledge base documents met the relevance threshold. Try lowering the threshold or broadening the request."
        )
        return

    st.caption(
        f"Top {len(chunks)} source documents ranked by hybrid TF-IDF + ERP domain term matching."
    )
    for chunk in chunks:
        pct = int(round(chunk.score * 100))
        matched = ", ".join(chunk.matched_terms) if chunk.matched_terms else "semantic overlap"
        with st.container(border=True):
            top_row = st.columns([3, 1])
            with top_row[0]:
                st.markdown(
                    f'<span class="doc-pill">{html.escape(chunk.doc_id)}</span> '
                    f"**{html.escape(chunk.title)}**",
                    unsafe_allow_html=True,
                )
            with top_row[1]:
                st.markdown(
                    f"<div style='text-align:right;font-weight:700;color:#1d4ed8;'>{pct}% match</div>",
                    unsafe_allow_html=True,
                )

            st.progress(min(max(chunk.score, 0.0), 1.0))
            st.caption(
                f"{chunk.doc_type} · {chunk.domain} · Owner: {chunk.owner} · Updated: {chunk.last_updated}"
            )
            st.caption(f"Matched terms: `{matched}`")
            with st.expander(f"Inspect retrieved excerpt ({chunk.section_heading})"):
                st.markdown(chunk.excerpt)


def _render_implementation_brief_panel(brief: ImplementationBrief) -> None:
    st.markdown("#### 📋 Generated Implementation Brief")

    verdict_cls = "verdict-banner"
    if brief.readiness_verdict == "Ready for Scoped Prototype":
        verdict_cls += " verdict-ready"
    elif brief.readiness_verdict == "High-Risk / CAB Review Required":
        verdict_cls += " verdict-cab"

    st.markdown(
        f"""
        <div class="{verdict_cls}">
            <div style="font-size:0.74rem;font-weight:700;text-transform:uppercase;letter-spacing:0.05em;">
                Readiness Verdict
            </div>
            <div style="font-size:1.08rem;font-weight:700;margin-top:0.15rem;">
                {html.escape(brief.readiness_verdict)}
            </div>
            <div style="font-size:0.9rem;margin-top:0.3rem;">
                {html.escape(brief.executive_summary)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.container(border=True):
        st.markdown('<div class="eci-section-label">Business Objective & Scope</div>', unsafe_allow_html=True)
        st.write(brief.business_objective)
        modules_html = " ".join(
            f'<span class="doc-pill">{html.escape(m)}</span>'
            for m in brief.affected_erp_modules
        )
        st.markdown(f"**Affected ERP Modules:** {modules_html}", unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown('<div class="eci-section-label">Relevant ERP Rules & Grounded Evidence</div>', unsafe_allow_html=True)
        if not brief.relevant_rules_and_evidence:
            st.info("No grounded ERP rules were cited from the retrieved documents.")
        for rule in brief.relevant_rules_and_evidence:
            st.markdown(
                f'<span class="doc-pill">{html.escape(rule.doc_id)}</span> '
                f"**{html.escape(rule.doc_title)}**",
                unsafe_allow_html=True,
            )
            st.markdown(f"- **Rule / Finding:** {rule.rule_summary}")
            st.caption(f"Relevance: {rule.relevance}")

    with st.container(border=True):
        st.markdown('<div class="eci-section-label">Proposed Implementation Logic</div>', unsafe_allow_html=True)
        for step in brief.proposed_implementation_logic:
            refs = " ".join(
                f'<span class="doc-pill">{html.escape(d)}</span>' for d in step.grounded_by
            )
            st.markdown(
                f"**Step {step.step} — {html.escape(step.layer)}** {refs}",
                unsafe_allow_html=True,
            )
            st.write(step.behavior)

    with st.container(border=True):
        st.markdown('<div class="eci-section-label">Acceptance Criteria (Testable Gates)</div>', unsafe_allow_html=True)
        for ac in brief.acceptance_criteria:
            st.markdown(f"**{ac.id}: {ac.scenario}**")
            st.markdown(
                f"- **Given:** {ac.given}\n"
                f"- **When:** {ac.when}\n"
                f"- **Then:** {ac.then}"
            )


def _render_missing_info_panel(brief: ImplementationBrief) -> None:
    st.markdown("#### ❓ Missing Context & Clarification Panel")

    with st.container(border=True):
        st.markdown(
            '<div class="eci-section-label">Unresolved Business & System Questions</div>',
            unsafe_allow_html=True,
        )
        if not brief.missing_context_and_questions:
            st.success("No unresolved context gaps identified.")
        for q in brief.missing_context_and_questions:
            badge = _severity_badge_html(q.priority)
            st.markdown(
                f"**{html.escape(q.id)}:** {html.escape(q.question)} {badge}",
                unsafe_allow_html=True,
            )
            st.caption(
                f"Why it matters: {q.why_it_matters} · Recommended Owner: {q.recommended_owner}"
            )
            st.divider()

    with st.container(border=True):
        st.markdown(
            '<div class="eci-section-label">Explicit Working Assumptions (Unverified)</div>',
            unsafe_allow_html=True,
        )
        for idx, item in enumerate(brief.assumptions, start=1):
            st.markdown(f"**A-{idx}: {item.assumption}**")
            st.caption(f"Rationale: {item.rationale}")
            st.caption(f"Risk if invalid: {item.risk_if_invalid}")


def _render_risk_and_approval_panel(brief: ImplementationBrief) -> None:
    st.markdown("#### 🛡️ Risk Assessment & Human Approval Panel")

    with st.container(border=True):
        st.markdown('<div class="eci-section-label">Identified Operational & Technical Risks</div>', unsafe_allow_html=True)
        for risk in brief.risk_assessment:
            badge = _severity_badge_html(risk.severity)
            ref_pill = (
                f' <span class="doc-pill">{html.escape(risk.reference_doc_id)}</span>'
                if risk.reference_doc_id
                else ""
            )
            st.markdown(
                f"{badge}{ref_pill} **{html.escape(risk.risk)}**",
                unsafe_allow_html=True,
            )
            st.caption(f"Mitigation: {risk.mitigation}")

    with st.container(border=True):
        st.markdown(
            '<div class="eci-section-label">Human-in-the-Loop Approval Checklist</div>',
            unsafe_allow_html=True,
        )
        st.caption(
            "High-impact ERP changes remain gated behind functional, inventory, and CAB sign-off."
        )
        approved_count = 0
        total_gates = len(brief.human_approval_checklist)
        for idx, gate in enumerate(brief.human_approval_checklist):
            gate_label = (
                f"**{gate.gate}** ({gate.approver_role})"
                + (" · `[Blocking]`" if gate.blocking else " · `[Advisory]`")
            )
            checked = st.checkbox(
                gate_label,
                key=f"approval_gate_{idx}_{hash(brief.request_text)}",
                help=gate.verification_required,
            )
            st.caption(f"Verify: {gate.verification_required}")
            if checked:
                approved_count += 1

        if total_gates > 0:
            if approved_count == total_gates:
                st.success(f"All {total_gates}/{total_gates} governance gates signed off.")
            else:
                st.info(f"Sign-off progress: {approved_count}/{total_gates} gates verified.")

    st.download_button(
        label="⬇️ Export Brief as Markdown",
        data=brief.to_markdown(),
        file_name="erp_change_intelligence_brief.md",
        mime="text/markdown",
        use_container_width=True,
    )


def _run_analysis(
    request_text: str,
    retriever: ERPKnowledgeRetriever,
    cfg: dict[str, str],
    top_k: int,
    min_score: float,
    force_offline: bool,
) -> tuple[list[RetrievedChunk], ImplementationBrief, str | None]:
    chunks = retriever.retrieve(request_text, top_k=top_k, min_score=min_score)
    warning_msg: str | None = None

    if not force_offline and cfg["api_key"]:
        try:
            provider_label = "Groq" if cfg["provider"] == "groq" else "OpenAI-Compatible"
            brief = analyze_change_request_with_llm(
                request_text=request_text,
                retrieved_chunks=chunks,
                api_key=cfg["api_key"],
                base_url=cfg["base_url"],
                model=cfg["model"],
                provider_label=provider_label,
            )
            return chunks, brief, None
        except Exception as exc:
            warning_msg = (
                f"Live LLM call failed ({exc}). Falling back to Grounded Offline Preview."
            )

    brief = generate_grounded_preview_brief(request_text, chunks)
    return chunks, brief, warning_msg


def _on_preset_change() -> None:
    preset = st.session_state["selected_preset"]
    st.session_state["request_input"] = SAMPLE_REQUESTS[preset]["request"]


def _on_reset_demo() -> None:
    first_preset = list(SAMPLE_REQUESTS.keys())[0]
    st.session_state["selected_preset"] = first_preset
    st.session_state["request_input"] = DEFAULT_REQUEST
    st.session_state.pop("analysis_result", None)


def main() -> None:
    _inject_custom_css()
    retriever = get_retriever()
    cfg, top_k, min_score, force_offline = _render_sidebar(retriever)

    live_ready = bool(cfg["api_key"]) and not force_offline
    mode_badge = (
        f'<span class="eci-badge badge-live">LIVE LLM · {html.escape(cfg["model"])}</span>'
        if live_ready
        else '<span class="eci-badge badge-preview">GROUNDED OFFLINE PREVIEW · Add API Key in Sidebar for Live LLM</span>'
    )

    st.markdown(
        f"""
        <div class="eci-header">
            <div class="eci-header-top">
                <div>
                    <h1 class="eci-title">ERP Change Intelligence</h1>
                    <p class="eci-subtitle">
                        Contextual pre-implementation analysis for enterprise ERP changes — grounded in business policies, workflows, incident history, and engineering standards.
                    </p>
                </div>
                <div>{mode_badge}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if "request_input" not in st.session_state:
        st.session_state["request_input"] = DEFAULT_REQUEST

    # Input Workspace
    with st.container(border=True):
        preset_col, note_col = st.columns([1.2, 1.8])
        with preset_col:
            selected_preset = st.selectbox(
                "Load Demo Scenario",
                options=list(SAMPLE_REQUESTS.keys()),
                index=0,
                key="selected_preset",
                on_change=_on_preset_change,
            )
        with note_col:
            st.markdown("<div style='height:1.65rem'></div>", unsafe_allow_html=True)
            st.caption(SAMPLE_REQUESTS[selected_preset]["context_note"])

        request_text = st.text_area(
            "ERP Change Request",
            key="request_input",
            height=95,
            placeholder="Describe the requested ERP behavior change...",
        )

        btn_col1, btn_col2, _ = st.columns([1.2, 1.1, 3.7])
        with btn_col1:
            generate_clicked = st.button(
                "⚡ Generate Brief", type="primary", use_container_width=True
            )
        with btn_col2:
            st.button(
                "↺ Primary Demo",
                use_container_width=True,
                on_click=_on_reset_demo,
            )

    # Auto-run primary demo on first load so the app immediately showcases results
    if generate_clicked or "analysis_result" not in st.session_state:
        if not request_text.strip():
            st.error("Please enter an ERP change request before generating a brief.")
            return
        with st.spinner("Retrieving ERP context and synthesizing implementation brief..."):
            chunks, brief, warn = _run_analysis(
                request_text=request_text,
                retriever=retriever,
                cfg=cfg,
                top_k=top_k,
                min_score=min_score,
                force_offline=force_offline,
            )
            st.session_state["analysis_result"] = {
                "chunks": chunks,
                "brief": brief,
                "warning": warn,
            }

    result = st.session_state["analysis_result"]
    chunks: list[RetrievedChunk] = result["chunks"]
    brief: ImplementationBrief = result["brief"]
    warn: str | None = result["warning"]

    if warn:
        st.warning(warn)

    # Top KPI Strip
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Sources Retrieved", len(chunks))
    k2.metric("Rules Cited", len(brief.relevant_rules_and_evidence))
    k3.metric("Open Clarifications", len(brief.missing_context_and_questions))
    k4.metric("Identified Risks", len(brief.risk_assessment))
    k5.metric("Approval Gates", len(brief.human_approval_checklist))

    st.divider()

    # Row 1: Retrieved Context Panel + Generated Implementation Brief
    col_ctx, col_brief = st.columns([1.05, 1.65], gap="large")
    with col_ctx:
        _render_retrieved_context_panel(chunks)
    with col_brief:
        _render_implementation_brief_panel(brief)

    st.divider()

    # Row 2: Missing Information Panel + Risk & Approval Panel
    col_missing, col_risk = st.columns([1.0, 1.0], gap="large")
    with col_missing:
        _render_missing_info_panel(brief)
    with col_risk:
        _render_risk_and_approval_panel(brief)


if __name__ == "__main__":
    main()
