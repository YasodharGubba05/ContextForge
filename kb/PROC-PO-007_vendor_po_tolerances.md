---
id: PROC-PO-007
title: Vendor Purchase Order Price & Quantity Tolerance Rules
domain: Procure-to-Pay (P2P)
system: Core ERP (MM-PUR)
owner: Strategic Sourcing & Accounts Payable
last_updated: 2026-05-19
doc_type: Policy
tags: procurement, purchase order, vendor, invoice, tolerance, three-way match, ap
---

# PROC-PO-007: Vendor Purchase Order Price & Quantity Tolerance Rules

## 1. Three-Way Match Tolerances (`PO` / `GR` / `IR`)
- Vendor invoices are auto-posted (`MIRO`) if price variance is within `+/- 2%` or `$50` (whichever is lower) and quantity variance does not exceed `+5%` over Goods Receipt (`MIGO`).
- Variances outside tolerance place the invoice on **Payment Block (`R`)** pending Buyer review.

## 2. Blanket Purchase Orders
- Blanket POs for indirect MRO spend auto-close 90 days after validity end date unless renewed by Sourcing Lead.
