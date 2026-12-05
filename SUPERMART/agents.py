from __future__ import annotations

import json
from typing import Any, Optional, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage

from database import SupermarketDB
from tools import build_supermarket_tools


class TeamState(TypedDict, total=False):
    message: str
    reply: str
    inventory_data: dict[str, Any]
    expiry_data: list[dict[str, Any]]
    sales_data: dict[str, Any]
    supplier_data: list[dict[str, Any]]
    purchase_order: dict[str, Any]
    approved: Optional[bool]
    report: str
    done: list[str]
    next: str
    trace: list[dict[str, Any]]
    steps_taken: int


def _llm_summarize(llm: Any, role_prompt: str, data: Any, user_message: str) -> Optional[str]:
    if llm is None:
        return None
    try:
        resp = llm.invoke(
            [
                SystemMessage(content=role_prompt),
                HumanMessage(
                    content=(
                        f"Owner request: {user_message}\n\n"
                        f"Verified database output (use ONLY these numbers, never invent figures):\n"
                        f"{json.dumps(data, indent=2)}"
                    )
                ),
            ]
        )
        return str(resp.content).strip()
    except Exception:
        return None


def make_inventory_agent(db: SupermarketDB, llm: Any = None):
    tools = build_supermarket_tools(db)

    def inventory_agent(state: TeamState) -> dict[str, Any]:
        raw = json.loads(tools["get_stock"].invoke({"query": "", "category": "All"}))
        low_items = [it for it in raw["items"] if it["is_low_stock"]]
        for it in low_items:
            it["shortfall"] = max(0, it["min_stock"] - it["stock_qty"])
            it["urgency"] = "Critical" if it["stock_qty"] <= it["min_stock"] * 0.5 else "Low"
        low_items.sort(key=lambda it: (it["stock_qty"] / max(1, it["min_stock"]), it["name"]))

        inv_data = {
            "total_skus": raw["count"],
            "low_stock_count": len(low_items),
            "low_stock_items": low_items,
            "all_items": raw["items"],
        }

        summary = _llm_summarize(
            llm,
            (
                "You are the Inventory Agent for a Smart Supermarket. Format a clear LOW STOCK ALERT using ONLY the verified database output. "
                "Present a markdown table sorted by urgency (most critical first) with columns: "
                "SKU | Product | Status | In Stock | Safety Level | Shortfall | Order Qty | Supplier. "
                "Include units for In Stock, Safety Level, and Order Qty (e.g. '5 packet'), and show Shortfall as '-10'."
            ),
            inv_data,
            state.get("message", ""),
        )
        if not summary:
            if not low_items:
                summary = "All supermarket products are currently above their safety stock levels."
            else:
                lines = [
                    f"**LOW STOCK ALERT — {len(low_items)} item(s) below safety level**\n",
                    "| SKU | Product | Status | In Stock | Safety Level | Shortfall | Order Qty | Supplier |",
                    "|---|---|---|---|---|---|---|---|",
                ]
                for it in low_items:
                    lines.append(
                        f"| `{it['sku']}` | {it['name']} | {it['urgency']} | "
                        f"{it['stock_qty']} {it['unit']} | {it['min_stock']} {it['unit']} | "
                        f"-{it['shortfall']} | {it['suggested_order']} {it['unit']} | {it['supplier_name']} |"
                    )
                lines.append("\n**Action:** Open **AI Supervisor → Restock PO** to prepare supplier purchase orders.")
                summary = "\n".join(lines)

        done = list(state.get("done", [])) + ["inventory"]
        trace = list(state.get("trace", [])) + [
            {"agent": "Inventory Agent", "tool": "get_stock", "low_stock_found": len(low_items)}
        ]
        return {
            "inventory_data": inv_data,
            "reply": summary,
            "done": done,
            "trace": trace,
            "steps_taken": state.get("steps_taken", 0) + 1,
        }

    return inventory_agent


def make_expiry_agent(db: SupermarketDB, llm: Any = None):
    tools = build_supermarket_tools(db)

    def expiry_agent(state: TeamState) -> dict[str, Any]:
        raw = json.loads(tools["check_expiry"].invoke({"within_days": 2}))
        exp_items = raw["items"]

        summary = _llm_summarize(
            llm,
            "You are the Expiry Monitoring Agent for a Smart Supermarket. Format an EXPIRY ALERT using ONLY the verified database output.",
            raw,
            state.get("message", ""),
        )
        if not summary:
            if not exp_items:
                summary = "No products are expiring within the next 2 days."
            else:
                lines = ["**EXPIRY ALERT!**\n"]
                for idx, it in enumerate(exp_items, 1):
                    lines.append(
                        f"{idx}. **{it['name']}** (`{it['sku']}`)\n"
                        f"   - Quantity: **{it['stock_qty']} {it['unit']}**\n"
                        f"   - Expiry: **{it['urgency']}** ({it['expiry_date']})"
                    )
                lines.append("\n**Action Required:** Prioritize checking, discounting, or clearing these products.")
                summary = "\n".join(lines)

        done = list(state.get("done", [])) + ["expiry"]
        trace = list(state.get("trace", [])) + [
            {"agent": "Expiry Agent", "tool": "check_expiry", "expiring_found": len(exp_items)}
        ]
        return {
            "expiry_data": exp_items,
            "reply": summary,
            "done": done,
            "trace": trace,
            "steps_taken": state.get("steps_taken", 0) + 1,
        }

    return expiry_agent


def make_sales_agent(db: SupermarketDB, llm: Any = None):
    tools = build_supermarket_tools(db)

    def sales_agent(state: TeamState) -> dict[str, Any]:
        sales = json.loads(tools["get_sales_data"].invoke({"days": 1}))

        summary = _llm_summarize(
            llm,
            "You are the Sales Analysis Agent for a Smart Supermarket. Format a DAILY SALES REPORT using ONLY the verified sales data.",
            sales,
            state.get("message", ""),
        )
        if not summary:
            best = sales.get("best_selling")
            slow = sales.get("slow_moving")
            best_txt = f"{best['product_name']} ({best['qty_sold']} units, ₹{best['revenue']:,.2f})" if best else "N/A"
            slow_txt = f"{slow['product_name']} ({slow['qty_sold']} units, ₹{slow['revenue']:,.2f})" if slow else "N/A"
            summary = (
                f"**DAILY SALES REPORT**\n\n"
                f"- **Total Sales Today:** ₹{sales['total_sales']:,.2f} ({sales['total_units']} units)\n"
                f"- **Best Selling Product:** {best_txt}\n"
                f"- **Slow Moving Product:** {slow_txt}\n"
                f"- **Highest Sales Period:** {sales['highest_period']}\n\n"
                f"**Business Insight:** {best['product_name'] if best else 'Top item'} generated the highest volume, peaking in the {sales['highest_period']}."
            )

        done = list(state.get("done", [])) + ["sales"]
        trace = list(state.get("trace", [])) + [
            {"agent": "Sales Agent", "tool": "get_sales_data", "total_sales": sales["total_sales"]}
        ]
        return {
            "sales_data": sales,
            "report": summary,
            "reply": summary,
            "done": done,
            "trace": trace,
            "steps_taken": state.get("steps_taken", 0) + 1,
        }

    return sales_agent


def make_procurement_agent(db: SupermarketDB, llm: Any = None):
    tools = build_supermarket_tools(db)

    def procurement_agent(state: TeamState) -> dict[str, Any]:
        suppliers = json.loads(tools["get_suppliers"].invoke({}))
        po_res = json.loads(
            tools["create_purchase_order"].invoke(
                {"items_json": "", "notes": f"Supervisor request: {state.get('message', '')}"}
            )
        )
        created_pos = po_res.get("purchase_orders", [])
        po_summary = {
            "created_count": po_res.get("created_count", 0),
            "purchase_orders": created_pos,
        }

        if not created_pos:
            reply = "All products are sufficiently stocked. No purchase order is required."
        else:
            lines = [f"**PROCUREMENT PROPOSAL (Pending Owner Approval)**\n"]
            for po in created_pos:
                lines.append(f"- **PO #{po['id']}** → **{po['supplier_name']}** | Total: **₹{po['total_cost']:,.2f}**")
                for it in po["items"]:
                    lines.append(f"  - `{it['sku']}` {it['product_name']}: **{it['qty']} {it['unit']}** @ ₹{it['unit_cost']:,.2f}")
            lines.append("\n**Approval Required:** Approve or decline these POs in the **Owner Approval** panel before placing orders.")
            reply = "\n".join(lines)

        done = list(state.get("done", [])) + ["procurement"]
        trace = list(state.get("trace", [])) + [
            {
                "agent": "Procurement Agent",
                "tools": ["get_suppliers", "create_purchase_order"],
                "pos_created": len(created_pos),
            }
        ]
        return {
            "supplier_data": suppliers,
            "purchase_order": po_summary,
            "approved": None,
            "reply": reply,
            "done": done,
            "trace": trace,
            "steps_taken": state.get("steps_taken", 0) + 1,
        }

    return procurement_agent
