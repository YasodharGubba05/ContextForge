---
id: OTC-BO-005
title: Backorder & Partial Fulfillment Business Rules
domain: Order-to-Cash (OTC)
system: Core ERP (SD / Backorder Processing)
owner: Customer Operations & Supply Chain
last_updated: 2026-07-22
doc_type: Business Rule
tags: backorder, partial delivery, split shipment, shortage, inventory, sales order, cancellation
---

# OTC-BO-005: Backorder & Partial Fulfillment Business Rules

## 1. Handling Inventory Shortages on Sales Orders
When `Requested_Qty > Net_ATP` at order processing time, behavior depends on customer master attribute `AllowPartialDelivery` (`KNVV-KZTLF`):
- **Case A (`AllowPartialDelivery = TRUE`)**:
  - Confirm available quantity (`Confirmed_Qty = max(0, Net_ATP)`).
  - Place remaining shortage (`Requested_Qty - Confirmed_Qty`) into the **Backorder Queue (`BO_RESCHEDULE_QUEUE`)** with status `BACKORDER_PENDING`.
- **Case B (`AllowPartialDelivery = FALSE` — Complete Delivery Required)**:
  - Entire order or delivery group must be held until 100% of `Requested_Qty` is available.
  - Order must NOT be released to warehouse picking.

## 2. Backorder Re-evaluation & Aging
- `JOB_V_V2_RESCHEDULE` runs every 2 hours to reallocate newly received stock to `BACKORDER_PENDING` lines ranked by:
  1. Strategic Customer Tier (`Tier-1` > `Tier-2` > `Tier-3`)
  2. Promised Delivery Date (`RDD`)
  3. Order Creation Timestamp (FIFO)
- Backorders older than **30 calendar days** without confirmed inbound stock trigger an automated customer notification and require CSR confirmation before remaining active.

## 3. Drop-Ship & Make-to-Order (MTO) Exceptions
- Items with Procurement Type `MTO` (`ItemCategory = TAB / TAS`) are manufactured or drop-shipped against the sales order; **zero stock on hand at order approval is expected and valid** for `MTO` / `DROP_SHIP` lines.
- Blocking approval based purely on on-hand or warehouse ATP without filtering out `MTO` and `SERVICE` (`DIEN`) line items will falsely block valid orders.
