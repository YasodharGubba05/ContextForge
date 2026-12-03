---
id: FIN-GL-019
title: Revenue Recognition & General Ledger Period-End Posting Rules
domain: Finance & Controlling (FI/CO)
system: Core ERP (FI-GL / RAR)
owner: Corporate Accounting
last_updated: 2026-06-15
doc_type: Policy
tags: finance, general ledger, revenue recognition, asc606, period close, billing, journal entry
---

# FIN-GL-019: Revenue Recognition & General Ledger Period-End Posting Rules

## 1. Recognition Trigger (ASC 606)
- Standard physical product revenue is recognized at **Goods Issue / Transfer of Control** (`PGI_POSTED`), not at sales order creation or commercial approval.
- Deferred revenue accounts (`GL-24100`) are cleared upon invoice generation (`VF01`) and matched against COGS (`GL-50100`).

## 2. Period-End Close Cutoff
- Posting periods (`OB52`) close at 18:00 UTC on business day 2 of the following month.
- Manual journal entries exceeding `$50,000` require Dual-Control Controller approval.
