---
id: DEV-STD-003
title: ERP Development, Transport & Change Governance Guidelines
domain: ERP Engineering & Architecture
system: Enterprise Core ERP Platform
owner: ERP Platform Architecture & CAB
last_updated: 2026-09-28
doc_type: Engineering Standard
tags: guidelines, governance, feature flag, audit log, testing, cab, approval, concurrency, performance
---

# DEV-STD-003: ERP Development, Transport & Change Governance Guidelines

## 1. Architectural Placement & Single Enforcement Point
- Business rules affecting order state transitions (`VBAK_EXT.SO_STATUS`) MUST be implemented in the domain workflow layer (`OrderApprovalService` / User-Exit `USEREXIT_APPROVAL_CHECK`), never solely in frontend/UI handlers.
- Validation logic must be **idempotent** and safe under retry/batch execution.

## 2. Feature Toggles & Safe Rollout
- All high-impact Order-to-Cash validation changes MUST be guarded by a configuration table / feature flag (`ZCFG_FEATURE_FLAGS`, e.g., `ENFORCE_ATP_ON_APPROVAL`) scoped by `SalesOrg` and `OrderType` to enable canary rollout and instant rollback without code transport.
- Shadow / Dry-Run mode (`LOG_ONLY`) should be supported for at least 5 business days on production traffic before enabling hard blocking, unless waived by VP Operations.

## 3. Auditability & Explainability
- Every blocked or held approval MUST write a structured audit entry to `ZLOG_APPROVAL_EVENTS` containing: `Order_ID`, `Line_No`, `Material_ID`, `Plant_ID`, `Requested_Qty`, `Net_ATP_At_Check`, `Blocking_Reason_Code`, `Actor_ID`, and `Timestamp_UTC`.
- Approvers and CSRs must receive an actionable reason message showing shortfall quantity and alternative plant availability (if permitted).

## 4. Performance & SLA Budget
- Order approval validation MUST complete within **< 250 ms p95** for orders up to 50 line items; batch jobs (`BatchApproveOrdersJob`, `JOB_EDI_ORDER_RELEASE`) must evaluate ATP in bulk (`CheckATPBatch`) rather than N+1 per-line DB queries.

## 5. Mandatory Sign-Off & Testing Gates
- Any change capable of blocking revenue-generating sales orders requires:
  1. Automated unit + integration tests covering standard (`ZOR`), rush (`ZRE`), EDI (`ZEDI`), `MTO`/`SERVICE`, partial-delivery, and concurrent approval race conditions.
  2. Sign-off from **Order Management Functional Owner**, **Supply Chain Inventory Lead**, and **Change Advisory Board (CAB)**.
