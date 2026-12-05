from __future__ import annotations

from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage

from agents import TeamState

VALID_ROUTES = {"inventory", "expiry", "sales", "procurement", "owner_approval", "FINISH"}


def _deterministic_route(message: str, done: list[str], state: TeamState) -> str:
    lower = message.lower()

    # Full daily briefing: run inventory -> expiry -> sales -> FINISH
    if any(k in lower for k in ["briefing", "full check", "daily check", "all agents", "overview", "morning"]):
        for step in ["inventory", "expiry", "sales"]:
            if step not in done:
                return step
        return "FINISH"

    # Procurement / restock workflow: inventory -> procurement -> owner_approval -> FINISH
    if any(k in lower for k in ["purchase order", "restock", "reorder", "procure", "order low", "buy stock", "po"]):
        if "inventory" not in done:
            return "inventory"
        if "procurement" not in done:
            return "procurement"
        po_count = (state.get("purchase_order") or {}).get("created_count", 0)
        if po_count > 0 and "owner_approval" not in done:
            return "owner_approval"
        return "FINISH"

    # Expiry check
    if any(k in lower for k in ["expir", "tomorrow", "perish", "spoil", "shelf life"]):
        return "expiry" if "expiry" not in done else "FINISH"

    # Sales analysis
    if any(k in lower for k in ["sale", "revenue", "best selling", "best-selling", "slow moving", "performance", "report"]):
        return "sales" if "sales" not in done else "FINISH"

    # Inventory / low stock default
    if any(k in lower for k in ["stock", "inventory", "shortage", "low", "atta", "rice", "milk"]):
        return "inventory" if "inventory" not in done else "FINISH"

    return "inventory" if "inventory" not in done else "FINISH"


def make_supervisor_node(llm: Any = None):
    """Create the central Supervisor hub node that routes between specialized agents."""

    def supervisor_node(state: TeamState) -> dict[str, Any]:
        done = list(state.get("done", []))
        steps_taken = state.get("steps_taken", 0)
        message = state.get("message", "")

        # Hard recursion safety guard
        if steps_taken >= 8:
            return {"next": "FINISH"}

        # After owner_approval, always finish
        if "owner_approval" in done:
            return {"next": "FINISH"}

        # Fast deterministic routing for clear intents and post-worker FINISH
        chosen = _deterministic_route(message, done, state)

        # Only invoke LLM router if initial intent is ambiguous (not matched by any domain keyword)
        lower = message.lower()
        clear_intent = any(
            k in lower
            for k in [
                "briefing", "full check", "daily check", "all agents", "overview", "morning",
                "purchase order", "restock", "reorder", "procure", "order low", "buy stock", "po",
                "expir", "tomorrow", "perish", "spoil", "shelf life",
                "sale", "revenue", "best selling", "best-selling", "slow moving", "performance", "report",
                "stock", "inventory", "shortage", "low", "atta", "rice", "milk",
            ]
        )
        if llm is not None and not done and not clear_intent:
            try:
                prompt = (
                    "You are the Supervisor of a Smart Supermarket AI Workforce.\n"
                    "Available workers:\n"
                    "- inventory: check stock levels and low-stock shortages\n"
                    "- expiry: check products expiring within 2 days\n"
                    "- sales: analyze today's sales, best-selling & slow-moving products\n"
                    "- procurement: draft supplier purchase orders (requires inventory check first)\n"
                    "- owner_approval: pause for owner approval after procurement creates POs\n"
                    "- FINISH: all required workers have finished\n\n"
                    f"Owner message: {message}\n"
                    f"Workers already completed: {done}\n"
                    "Reply with ONLY ONE word from: inventory, expiry, sales, procurement, owner_approval, FINISH."
                )
                resp = llm.invoke([SystemMessage(content=prompt), HumanMessage(content=message)])
                candidate = str(resp.content).strip().split()[0].strip(".,:;`").lower()
                if candidate == "finish":
                    candidate = "FINISH"
                if candidate in VALID_ROUTES and candidate not in done:
                    chosen = candidate
            except Exception:
                pass

        # Combine multi-agent replies cleanly when finishing a multi-step workflow
        updates: dict[str, Any] = {
            "next": chosen,
            "trace": list(state.get("trace", []))
            + [{"agent": "Supervisor", "decision": chosen, "done_so_far": done}],
        }

        if chosen == "FINISH" and len(done) > 1:
            sections: list[str] = []
            if "inventory" in done and state.get("inventory_data"):
                low_cnt = state["inventory_data"].get("low_stock_count", 0)
                sections.append(f"**Inventory:** {low_cnt} low-stock SKU(s) detected.")
            if "expiry" in done and state.get("expiry_data") is not None:
                exp_cnt = len(state["expiry_data"])
                sections.append(f"**Expiry:** {exp_cnt} item(s) expiring within 2 days.")
            if "sales" in done and state.get("sales_data"):
                tot = state["sales_data"].get("total_sales", 0)
                best = (state["sales_data"].get("best_selling") or {}).get("product_name", "N/A")
                sections.append(f"**Sales Today:** ₹{tot:,.2f} (Top seller: {best}).")
            if "procurement" in done and state.get("purchase_order"):
                po_cnt = state["purchase_order"].get("created_count", 0)
                status_note = (
                    "Approved by Owner"
                    if state.get("approved") is True
                    else ("Declined by Owner" if state.get("approved") is False else "Pending Owner Approval")
                )
                sections.append(f"**Procurement:** {po_cnt} Purchase Order(s) drafted — *{status_note}*.")
            if sections:
                updates["reply"] = "\n\n".join(sections) + (
                    f"\n\n---\n{state.get('reply', '')}" if state.get("reply") else ""
                )

        return updates

    return supervisor_node
