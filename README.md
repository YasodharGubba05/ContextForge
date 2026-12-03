# ContextForge — ERP Change Intelligence

> **Turn vague enterprise ERP change requests into grounded, implementation-ready engineering briefs before a single line of code is written.**

ContextForge is a proof-of-work prototype inspired by [Dodge AI](https://getdodge.ai/), exploring how autonomous ERP engineering workflows unify fragmented enterprise knowledge—business policies, approval workflows, warehouse rules, historical incident post-mortems, and engineering standards—into a structured pre-implementation brief with explicit gap detection and human sign-off gates.

---

## Why ContextForge?

Enterprise ERP changes rarely fail because of syntax. They fail because critical operational context is scattered across documents, tickets, and tribal knowledge.

Consider a seemingly straightforward request:

> *"Prevent sales orders from being approved when requested quantities exceed available inventory."*

Without unified ERP context, a developer can easily:
- Check raw physical `StockOnHand` instead of **`Net_ATP`** (`INV-POL-014`)
- Wire validation only into the UI button, leaving **`ZRE` Rush Orders** and **`JOB_EDI_ORDER_RELEASE`** unguarded (`OTC-WF-021`, `INC-2025-0114`)
- Introduce **double-allocation race conditions** during concurrent batch approvals (`INC-2024-0891`)
- Falsely block **`MTO` / `SERVICE`** lines or break **`AllowPartialDelivery`** B2B orders (`OTC-BO-005`, `INC-2025-0302`)

**ContextForge** solves this before development starts by acting as a contextual reasoning and governance gate.

---

## Key Capabilities

- **Unified Context Retrieval (`retriever.py`)**: Hybrid TF-IDF + ERP domain-synonym retriever over a structured synthetic ERP knowledge base (`kb/`), surfacing relevant policies, workflows, incident post-mortems, and engineering standards with transparent match scores and matched keywords.
- **Zero-Hallucination Grounding (`analyzer.py`, `models.py`)**: Enforces strict Pydantic output schemas (`ImplementationBrief`) and strips any `doc_id` citation not present in retrieved context.
- **Ambiguity & Gap Detection**: Separates verified ERP rules from **Missing Context & Clarification Questions** (tagged `Blocker` / `High` / `Medium` with recommended stakeholder owners) and explicit **Assumptions**.
- **Risk & Human-in-the-Loop Governance**: Links proposed logic to historical P1/P2 incidents, mandates feature-flagged rollout (`ZCFG_FEATURE_FLAGS`), and provides an interactive **Human Approval Checklist** plus one-click Markdown brief export.
- **Dual Execution Modes**:
  - **Live LLM Mode**: Supports **Groq** (`llama-3.3-70b-versatile`) or any **OpenAI-compatible** endpoint.
  - **Grounded Offline Preview**: Deterministic context synthesizer so the entire end-to-end workflow runs out of the box even without an API key.

---

## Architecture

```text
ERP Change Request
       │
       ▼
ERPKnowledgeRetriever (retriever.py)
  ├─ Parses Markdown + metadata frontmatter from kb/
  ├─ Hybrid TF-IDF + ERP domain-term expansion
  └─ Ranks source documents with relevance scores & excerpts
       │
       ▼
Change Analyzer (analyzer.py + models.py)
  ├─ Live LLM Mode (Groq / OpenAI-compatible JSON schema + doc_id guard)
  └─ Grounded Offline Preview (deterministic fallback when no API key is set)
       │
       ▼
Enterprise Workbench UI (main.py · Streamlit)
  ├─ Retrieved Context Panel (relevance bars, matched terms, excerpts)
  ├─ Implementation Brief (objective, cited rules, logic steps, acceptance criteria)
  ├─ Missing Context & Assumptions Panel
  └─ Risk & Human Approval Checklist + Markdown Export
```

---

## Synthetic ERP Knowledge Base (`kb/`)

| Doc ID | Domain | Coverage |
| :--- | :--- | :--- |
| `INV-POL-014` | Inventory Management | `Net_ATP` formula, safety stock buffers, QI holds, and concurrency locks |
| `WH-ALLOC-008` | Warehouse & Fulfillment | Plant hierarchy, 8% cross-plant freight cap, `POOL_VIP_STRAT` ring-fencing |
| `OTC-WF-021` | Order-to-Cash | `SO_STATUS` lifecycle, `ZOR`/`ZRE`/`ZEDI`/`ZSO` routing, known approval gap |
| `OTC-BO-005` | Backorder Rules | `AllowPartialDelivery`, backorder queue priority, `MTO`/`SERVICE` exemptions |
| `INC-HIST-412` | Production SRE | Post-mortems (`INC-2024-0891`, `INC-2025-0114`, `INC-2025-0302`) |
| `DEV-STD-003` | ERP Engineering | Workflow layer enforcement, `ZCFG_FEATURE_FLAGS`, audit logs, `<250 ms` SLA |
| `FIN-GL-019` | Finance (Control) | Revenue recognition rules (validates retrieval discrimination) |
| `PROC-PO-007` | Procurement (Control) | PO 3-way match tolerances (validates retrieval discrimination) |

---

## Quick Start

### 1. Clone & Install
```bash
git clone https://github.com/YasodharGubba05/ContextForge.git
cd ContextForge
pip install -r requirements.txt
```

### 2. Configure Environment *(Optional for Live LLM)*
```bash
cp .env.example .env
# Add GROQ_API_KEY (recommended) or OPENAI_API_KEY in .env
```
> Without an API key, ContextForge automatically runs in **Grounded Offline Preview** mode. You can also enter a Groq or OpenAI-compatible API key directly in the sidebar at runtime.

### 3. Launch the App
```bash
streamlit run main.py
```

### 4. Run Tests
```bash
pytest -v
```

---

## 2-Minute Demo Walkthrough

1. Launch `streamlit run main.py` — the flagship scenario (*"Prevent sales orders from being approved when requested quantities exceed available inventory."*) loads automatically.
2. Inspect the **Retrieved ERP Context** panel: `INV-POL-014`, `OTC-BO-005`, `INC-HIST-412`, `OTC-WF-021`, `WH-ALLOC-008`, and `DEV-STD-003` surface at the top, while off-domain Finance/Procurement docs are filtered out.
3. Review the **Generated Implementation Brief**: architectural placement in `OrderApprovalService`, atomic `ATP_POOL` locking, `MTO`/`SERVICE` filtering, `ZCFG_FEATURE_FLAGS` shadow mode, and Given/When/Then acceptance criteria.
4. Check the **Missing Context & Clarification Panel**: surfaces unresolved blockers (`Net_ATP` vs. physical stock, `HOLD_INVENTORY` vs. hard reject, `ZRE` rush order scope).
5. Verify the **Risk & Human Approval Panel**: links directly to historical P1/P2 incidents, provides interactive sign-off gates, and exports the full brief as Markdown.

---

## Project Structure

```text
ContextForge/
├── kb/                  # Synthetic ERP policies, workflows, incidents, and dev standards
├── tests/               # Automated retrieval, grounding, and Streamlit AppTest suite
├── analyzer.py          # Groq / OpenAI-compatible analyzer + grounded offline preview
├── main.py              # Streamlit enterprise workbench UI
├── models.py            # Pydantic schemas and Markdown exporter
├── retriever.py         # Hybrid TF-IDF + ERP-keyword context retriever
├── samples.py           # Preset ERP change requests for instant demos
├── pytest.ini
├── requirements.txt
└── .env.example
```
