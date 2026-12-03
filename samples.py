"""Sample ERP change requests for instant interactive demos."""

SAMPLE_REQUESTS: dict[str, dict[str, str]] = {
    "Primary Demo: Block Sales Order Approval on Inventory Shortage": {
        "request": (
            "Prevent sales orders from being approved when requested quantities exceed "
            "available inventory."
        ),
        "context_note": (
            "Flagship demo scenario: purposefully vague change request that touches "
            "Net ATP policy, approval workflow gaps, partial delivery/backorder rules, "
            "multi-warehouse pools, and historical P1/P2 incidents."
        ),
    },
    "Scenario 2: Auto-Split Backorders Across Regional Warehouses": {
        "request": (
            "Automatically split backordered sales order lines across secondary regional "
            "warehouses whenever the primary plant is out of stock."
        ),
        "context_note": (
            "Tests cross-plant sourcing constraints (8% freight delta, VIP pool "
            "ring-fencing, consignment exclusions) and customer partial-delivery flags."
        ),
    },
    "Scenario 3: Enforce Margin & ATP Checks on Rush & EDI Orders": {
        "request": (
            "Require emergency rush orders and automated EDI orders to pass both "
            "inventory availability and margin checks before warehouse release."
        ),
        "context_note": (
            "Tests workflow bypass rules (ZRE, ZEDI), SLA budgets (<250ms p95 batch), "
            "and historical incident lessons."
        ),
    },
}

DEFAULT_REQUEST = SAMPLE_REQUESTS[
    "Primary Demo: Block Sales Order Approval on Inventory Shortage"
]["request"]
