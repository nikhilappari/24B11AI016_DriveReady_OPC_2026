from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import tool

from database import SupermarketDB


def build_supermarket_tools(db: SupermarketDB) -> dict[str, Any]:
    """Create the Day-8 supermarket toolset bound to a SupermarketDB instance."""

    @tool
    def get_stock(query: str = "", category: str = "All") -> str:
        """Read product stock levels, minimum stock thresholds, and suggested order quantities."""
        items = db.get_stock(query=query, category=category)
        return json.dumps(
            {
                "count": len(items),
                "low_stock_count": sum(1 for i in items if i.is_low_stock),
                "items": [
                    {
                        "sku": i.sku,
                        "name": i.name,
                        "category": i.category,
                        "unit": i.unit,
                        "unit_price": i.unit_price,
                        "stock_qty": i.stock_qty,
                        "min_stock": i.min_stock,
                        "suggested_order": i.suggested_order,
                        "is_low_stock": i.is_low_stock,
                        "supplier_id": i.supplier_id,
                        "supplier_name": i.supplier_name,
                    }
                    for i in items
                ],
            }
        )

    @tool
    def update_stock(sku: str, delta: int, reason: str = "") -> str:
        """Adjust product stock quantity by delta (positive or negative) and log the change."""
        updated = db.update_stock(sku=sku, delta=delta, actor="Inventory Agent", reason=reason)
        return json.dumps(
            {
                "sku": updated.sku,
                "name": updated.name,
                "new_stock_qty": updated.stock_qty,
                "min_stock": updated.min_stock,
                "is_low_stock": updated.is_low_stock,
            }
        )

    @tool
    def check_expiry(within_days: int = 2) -> str:
        """Check products expiring within the given number of days (default 2 days)."""
        expiring = db.check_expiry(within_days=within_days)
        return json.dumps({"within_days": within_days, "count": len(expiring), "items": expiring})

    @tool
    def get_sales_data(days: int = 1) -> str:
        """Read sales records for the past N days (default 1 = today) and compute best/slow movers."""
        return json.dumps(db.get_sales_data(days=days))

    @tool
    def get_suppliers() -> str:
        """List all registered supermarket suppliers and their wholesale cost ratios."""
        sups = db.get_suppliers()
        return json.dumps([s.model_dump() for s in sups])

    @tool
    def create_purchase_order(items_json: str = "", notes: str = "") -> str:
        """Create pending-approval supplier Purchase Order(s). Leave items_json empty to auto-order all low-stock items."""
        parsed = json.loads(items_json) if items_json.strip() else None
        pos = db.create_purchase_order(items=parsed, notes=notes, actor="Procurement Agent")
        return json.dumps(
            {
                "created_count": len(pos),
                "purchase_orders": [po.model_dump() for po in pos],
            }
        )

    return {
        "get_stock": get_stock,
        "update_stock": update_stock,
        "check_expiry": check_expiry,
        "get_sales_data": get_sales_data,
        "get_suppliers": get_suppliers,
        "create_purchase_order": create_purchase_order,
    }
