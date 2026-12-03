---
id: INV-POL-014
title: Inventory Validation & Available-to-Promise (ATP) Policy
domain: Inventory Management
system: Core ERP (MM / ATP Engine)
owner: Global Supply Chain Ops
last_updated: 2026-08-15
doc_type: Policy
tags: inventory, atp, available quantity, validation, safety stock, reservations, quality hold
---

# INV-POL-014: Inventory Validation & Available-to-Promise (ATP) Policy

## 1. Definition of Available Inventory (Net ATP)
Physical on-hand stock (`StockOnHand`) MUST NOT be used directly for commercial commitments. Commercial order checks must evaluate **Net Available-to-Promise (`Net_ATP`)**, calculated per `(Material_ID, Plant_ID, Storage_Location)` as:

`Net_ATP = Unrestricted_OnHand - Hard_Reserved_Qty - Quality_Inspection_Hold - Safety_Stock_Buffer + Confirmed_Inbound_Within_LeadTime`

- **Unrestricted_OnHand**: Physical inventory in pickable storage bins excluding blocked/damaged stock.
- **Hard_Reserved_Qty**: Quantities already committed to released sales orders, confirmed stock transport orders (STOs), or production staging.
- **Quality_Inspection_Hold**: Batches in `QI_HOLD` status awaiting QA release (cannot be promised unless explicitly overridden by QA Manager).
- **Safety_Stock_Buffer**: Minimum buffer configured at material-plant level (`MARC-EISBE`). Exception: Channel-priority Tier-1 orders may dip into up to 50% of safety stock only with Regional Ops approval.
- **Confirmed_Inbound_Within_LeadTime**: Purchase orders or plant transfers with `ASN_CONFIRMED` status arriving within the ATP horizon (default: 3 business days).

## 2. Soft Check vs. Hard Check Rules
- **Order Entry (Draft / Cart)**: Performs a *Soft ATP Check* (informational warning only; does not create a hard reservation).
- **Order Release / Fulfillment**: Performs a *Hard ATP Check* and writes a `RESERVATION_LOCK` record in the `ATP_RESERVATION_LEDGER`.
- **Policy Gap Note**: Current validation at *Order Approval* (`CREDIT_CHECK -> APPROVED`) only verifies credit limit and gross margin; it does **not** currently invoke `ATP_CHECK_SERVICE` unless configured per order type.

## 3. Concurrency & Locking Window
- Soft reservations expire after **15 minutes** for interactive sessions.
- Batch approval jobs MUST acquire a pessimistic or optimistic row lock (`VERSION_NO` check on `ATP_POOL`) per `(Material_ID, Plant_ID)` to avoid overselling when multiple orders are approved concurrently.
