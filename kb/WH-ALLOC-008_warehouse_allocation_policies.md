---
id: WH-ALLOC-008
title: Multi-Warehouse Allocation & Priority Policy
domain: Warehouse & Fulfillment
system: Core ERP (WM / Logistics)
owner: Regional Logistics & Fulfillment
last_updated: 2026-09-02
doc_type: Policy
tags: warehouse, allocation, plant, fallback, vip, channel reservation, consignment, stock
---

# WH-ALLOC-008: Multi-Warehouse Allocation & Priority Policy

## 1. Plant & Warehouse Selection Hierarchy
Each customer master record (`KNA1 / Customer_ShipTo`) is assigned a **Primary Delivering Plant**. When evaluating inventory availability for an order line:
1. Check `Net_ATP` at the **Primary Plant** (`Storage_Location` = `MAIN_PICK`).
2. If Primary Plant `Net_ATP < Requested_Qty`, evaluate **Secondary Regional DC** within the same sales region only if:
   - Customer flag `AllowCrossPlantSourcing = TRUE`, AND
   - Additional freight delta does not exceed **8%** of line net value (or order is Tier-1).
3. Consignment warehouses (`SLOC = CONS_*`) and Quarantine bins (`SLOC = QUAR_99`) are **strictly excluded** from general ATP pools.

## 2. Channel & Strategic Account Reservations
- **Dedicated Pool (`POOL_VIP_STRAT`)**: 15% of fast-moving SKU inventory in `PLANT_US_EAST` and `PLANT_EU_CENTRAL` is ring-fenced for Strategic Tier-1 accounts and EDI Auto-Replenishment contracts.
- Standard (`ZOR`) orders from Tier-2/Tier-3 customers MUST NOT consume `POOL_VIP_STRAT` inventory even if aggregate warehouse stock appears positive.

## 3. Substitution & Split-Line Policy
- Automatic SKU substitution is disabled unless `Material_Substitution_Profile` is enabled on the sales area (`VKORG / VTWEG`).
- An order line MAY be fulfilled across two storage locations within the same plant (`MAIN_PICK` + `OVERFLOW_02`), but cross-plant splitting of a single line item requires `AllowSplitLine = TRUE`.
