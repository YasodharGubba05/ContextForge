---
id: OTC-WF-021
title: Sales Order Approval Workflow & Status Transitions
domain: Order-to-Cash (OTC)
system: Core ERP (SD / Workflow Engine)
owner: Order Management & Finance Ops
last_updated: 2026-10-10
doc_type: Workflow Spec
tags: sales order, approval, workflow, status, credit check, rush order, edi, margin, zre, zor
---

# OTC-WF-021: Sales Order Approval Workflow & Status Transitions

## 1. Standard Order Lifecycle (`SO_STATUS`)
Sales orders progress through the following canonical states in `VBAK_EXT / OrderHeader`:
1. `DRAFT` — Created via UI, Portal, or EDI (`850`).
2. `PENDING_VALIDATION` — Basic master-data, pricing, and tax checks passed.
3. `PENDING_APPROVAL` — Routed for commercial approval based on credit exposure, discount threshold, or margin floor.
4. `APPROVED` — Commercial sign-off completed; eligible for warehouse release (`RELEASED_TO_WM`).
5. `HOLD_CREDIT` / `HOLD_MARGIN` / `HOLD_COMPLIANCE` — Blocking hold states preventing fulfillment.
6. `CANCELLED` — Closed without fulfillment.

## 2. Approval Routing Matrix
- **Auto-Approve (`SYSTEM_AUTO`)**: Order value `< $25,000`, customer credit status = `GREEN`, gross margin `>= 22%`, and `OrderType = ZOR`.
- **Regional Sales Manager (`ROLE_RSM`)**: Order value `$25,000 - $150,000` OR margin `15% - 21.9%`.
- **VP Finance / Deal Desk (`ROLE_FIN_VP`)**: Order value `> $150,000` OR margin `< 15%`.

## 3. Order Type Exceptions
- **`ZOR` (Standard Sales Order)**: Follows standard approval routing.
- **`ZRE` (Rush / Emergency Order)**: Allowed to bypass `ROLE_RSM` commercial SLA queue if flagged `EmergencyOverride = TRUE` by Account Director; historically **also bypassed ATP soft warnings**.
- **`ZSO` (Consignment Fill-Up)**: Moves stock to customer consignment location; uses consignment replenishment rules, not standard revenue order approval.
- **`ZEDI` (Automated EDI Channel)**: Auto-approved in batch job `JOB_EDI_ORDER_RELEASE` every 15 minutes when customer is on Auto-Ship contract.

## 4. Known Workflow Gap
Approval handlers (`ApproveOrderCommand` and `BatchApproveOrdersJob`) currently transition status from `PENDING_APPROVAL -> APPROVED` without verifying whether inventory availability changed between order creation and approval (often 4 to 48 hours later).
