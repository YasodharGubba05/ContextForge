---
id: INC-HIST-412
title: Historical Incident Tickets & Post-Mortems (OTC & ATP)
domain: Production Support & SRE
system: Core ERP (OTC / ATP / WM)
owner: Enterprise ERP Sustainment Team
last_updated: 2026-11-01
doc_type: Incident History
tags: incident, postmortem, race condition, oversell, rush order, batch approval, edi, vip
---

# INC-HIST-412: Historical Incident Tickets & Post-Mortems (OTC & ATP)

## INC-2024-0891 — Double-Allocation Oversell During Morning Batch Approval
- **Severity**: P1 (Customer SLA Breach — $184,000 backorder penalty)
- **Root Cause**: `BatchApproveOrdersJob` and interactive Regional Sales Manager UI approvals executed simultaneously without row-level locking on `ATP_POOL`. Three sales orders totaling 1,400 units of SKU `MAT-8842` were approved against the same 600 available units within a 9-second window.
- **Lesson Learned**: Any inventory check executed during order approval MUST either perform atomic compare-and-reserve (`SELECT ... FOR UPDATE` or optimistic `VERSION_NO` lock) OR re-run `ATP_CHECK_SERVICE` inside the same database transaction that transitions `SO_STATUS` to `APPROVED`.

## INC-2025-0114 — Rush Orders (`ZRE`) Creating Negative ATP & Warehouse Pick Failures
- **Severity**: P2 (142 failed warehouse wave picks in `PLANT_US_EAST`)
- **Root Cause**: An engineer added an availability check only to the interactive UI `Approve` button. Automated `ZRE` Rush Orders and `JOB_EDI_ORDER_RELEASE` bypassed the UI handler and called `OrderStatusService.SetApproved()` directly, resulting in negative `Net_ATP` and blocked shipping docks.
- **Lesson Learned**: Validation MUST live in the domain service / workflow transition layer (`OrderApprovalService`), never solely in the UI controller.

## INC-2025-0302 — Rigid Hard-Blocking Starved Multi-Line B2B Orders
- **Severity**: P2 (40% drop in automated EDI order throughput for 18 hours)
- **Root Cause**: A hotfix rejected entire sales orders with `HTTP 400 / Hard Error` whenever any single line had `Net_ATP < Requested_Qty`, breaking orders that had `AllowPartialDelivery = TRUE` and falsely blocking `MTO` / `SERVICE` line items that naturally carry zero warehouse stock.
- **Lesson Learned**: Never apply blanket hard-blocks without checking `ItemCategory` (`STOCK` vs `MTO`/`SERVICE`), customer `AllowPartialDelivery` policy, and whether the order should enter a `HOLD_INVENTORY` state vs. outright rejection.
