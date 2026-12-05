from __future__ import annotations

import json
import re
from datetime import date
from typing import Annotated, Any, Optional, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_groq import ChatGroq
from langgraph.graph import START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from database import SupermarketDB

CUSTOMER_SYSTEM_PROMPT = """You are Supermart AI, a friendly and accurate Customer Shopping Assistant for Supermart (Rajahmundry).

STRICT RULES:
1. Never invent product prices, stock quantities, or discounts. Always call your tools to check live database data.
2. Never recommend expired products.
3. Never expose supplier names, supplier contacts, wholesale costs, or internal store operations.
4. Never expose another customer's order details.
5. Never place a pickup order without explicit customer confirmation (confirmed=True) and customer name + phone.
6. If a product is unavailable or has insufficient stock, use `recommend_substitutes` to suggest same-category alternatives.
7. Be concise, helpful, and format prices in INR (₹)."""


class CustomerAgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def _public_product_dict(p: Any) -> dict[str, Any]:
    today_iso = date.today().isoformat()
    is_expired = p.expiry_date < today_iso
    return {
        "sku": p.sku,
        "barcode": p.barcode,
        "name": p.name,
        "category": p.category,
        "unit": p.unit,
        "price_inr": p.unit_price,
        "available_qty": 0 if is_expired else p.stock_qty,
        "in_stock": (not is_expired) and p.stock_qty > 0,
        "expiry_date": p.expiry_date,
    }


def build_customer_tools(db: SupermarketDB, customer_id: str) -> list[Any]:
    """Build the 10 customer-facing tools bound to SupermarketDB and isolated to customer_id."""

    @tool
    def search_products(query: str) -> str:
        """Search supermarket products by name, SKU, barcode, or category."""
        matches = db.get_stock(query=query)
        today_iso = date.today().isoformat()
        active = [_public_product_dict(p) for p in matches if p.expiry_date >= today_iso]
        return json.dumps({"count": len(active), "products": active[:10]})

    @tool
    def check_stock(product_id: str) -> str:
        """Check live stock availability and selling price for a product SKU, barcode, or name."""
        prod = db.get_by_barcode_or_sku(product_id)
        if not prod:
            matches = db.get_stock(query=product_id)
            prod = matches[0] if matches else None
        if not prod:
            return json.dumps({"found": False, "message": f"Product '{product_id}' not found."})
        return json.dumps({"found": True, "product": _public_product_dict(prod)})

    @tool
    def compare_products(product_ids: str) -> str:
        """Compare multiple products (comma-separated SKUs or names) by price, category, unit, and availability."""
        keys = [k.strip() for k in product_ids.split(",") if k.strip()]
        compared: list[dict[str, Any]] = []
        for k in keys:
            prod = db.get_by_barcode_or_sku(k)
            if not prod:
                m = db.get_stock(query=k)
                prod = m[0] if m else None
            if prod:
                compared.append(_public_product_dict(prod))
        return json.dumps({"count": len(compared), "comparison": compared})

    @tool
    def recommend_substitutes(product_id: str) -> str:
        """Find in-stock, non-expired alternatives in the same category for an unavailable or low-stock product."""
        target = db.get_by_barcode_or_sku(product_id)
        if not target:
            m = db.get_stock(query=product_id)
            target = m[0] if m else None
        if not target:
            return json.dumps({"found": False, "substitutes": []})

        today_iso = date.today().isoformat()
        same_cat = [
            _public_product_dict(p)
            for p in db.get_stock(category=target.category)
            if p.sku != target.sku and p.stock_qty > 0 and p.expiry_date >= today_iso
        ]
        same_cat.sort(key=lambda x: abs(x["price_inr"] - target.unit_price))
        return json.dumps(
            {
                "requested": _public_product_dict(target),
                "substitutes": same_cat[:4],
            }
        )

    @tool
    def get_fresh_deals() -> str:
        """Get approved clearance discounts for non-expired items expiring within 2 days."""
        deals = db.get_fresh_deals()
        return json.dumps({"count": len(deals), "deals": deals})

    @tool
    def build_recipe_basket(meal: str, people: int = 4, budget: float = 500.0) -> str:
        """Build a live, in-stock ingredient or grocery basket for a meal/need within the customer's budget."""
        lower = meal.lower()
        all_items = [p for p in db.get_stock() if p.stock_qty > 0 and p.expiry_date >= date.today().isoformat()]
        by_sku = {p.sku: p for p in all_items}

        if any(k in lower for k in ["breakfast", "morning", "toast", "egg"]):
            candidate_skus = ["BRD-004", "EGG-011", "MLK-003", "BTR-016", "CRN-006", "BAN-026"]
        elif any(k in lower for k in ["tea", "chai", "coffee"]):
            candidate_skus = ["TEA-009", "MLK-003", "SUG-013", "BIS-010", "COF-018"]
        elif any(k in lower for k in ["snack", "party", "evening"]):
            candidate_skus = ["NOD-021", "CHP-022", "BIS-010", "CHO-023", "JUC-019"]
        elif any(k in lower for k in ["lunch", "dinner", "curry", "dal", "rice"]):
            candidate_skus = ["DAL-008", "OIL-007", "ONI-024", "POT-025", "VEG-012", "SLT-014", "ATT-001"]
        else:
            # Family groceries / general budget basket
            candidate_skus = ["MLK-003", "BRD-004", "ATT-001", "OIL-007", "DAL-008", "SUG-013", "SLT-014", "ONI-024", "POT-025"]

        basket: list[dict[str, Any]] = []
        running_total = 0.0
        for sku in candidate_skus:
            p = by_sku.get(sku)
            if not p:
                continue
            qty = 2 if (sku == "MLK-003" and people >= 4 and p.stock_qty >= 2) else 1
            cost = round(p.unit_price * qty, 2)
            if running_total + cost <= budget:
                running_total = round(running_total + cost, 2)
                basket.append(
                    {
                        "sku": p.sku,
                        "name": p.name,
                        "category": p.category,
                        "unit": p.unit,
                        "qty": qty,
                        "unit_price": p.unit_price,
                        "line_total": cost,
                    }
                )

        # If budget is tight and nothing fit, pick cheapest in-stock items under budget
        if not basket:
            for p in sorted(all_items, key=lambda x: x.unit_price):
                if running_total + p.unit_price <= budget:
                    running_total = round(running_total + p.unit_price, 2)
                    basket.append(
                        {
                            "sku": p.sku,
                            "name": p.name,
                            "category": p.category,
                            "unit": p.unit,
                            "qty": 1,
                            "unit_price": p.unit_price,
                            "line_total": p.unit_price,
                        }
                    )

        return json.dumps(
            {
                "meal": meal,
                "people": people,
                "budget_inr": budget,
                "basket_total_inr": running_total,
                "remaining_budget_inr": round(budget - running_total, 2),
                "items": basket,
            }
        )

    @tool
    def manage_cart(action: str, product_id: str = "", quantity: int = 1) -> str:
        """Add, update, remove, clear, or view items in this customer's shopping cart."""
        try:
            cart = db.manage_customer_cart(customer_id=customer_id, action=action, sku_or_name=product_id, qty=quantity)
            return json.dumps(
                {
                    "ok": True,
                    "item_count": cart["item_count"],
                    "subtotal_inr": cart["subtotal"],
                    "discount_inr": cart["discount_total"],
                    "total_inr": cart["total_amount"],
                    "items": [i.model_dump() for i in cart["items"]],
                }
            )
        except ValueError as err:
            return json.dumps({"ok": False, "error": str(err)})

    @tool
    def calculate_cart_total() -> str:
        """Calculate subtotal, approved fresh-deal discounts, and final payable amount for this customer's cart."""
        cart = db.get_customer_cart(customer_id)
        return json.dumps(
            {
                "item_count": cart["item_count"],
                "subtotal_inr": cart["subtotal"],
                "discount_inr": cart["discount_total"],
                "total_inr": cart["total_amount"],
                "items": [i.model_dump() for i in cart["items"]],
            }
        )

    @tool
    def create_pickup_order(
        customer_name: str = "",
        customer_phone: str = "",
        pickup_slot: str = "6:00 PM - 7:00 PM",
        confirmed: bool = False,
    ) -> str:
        """Create a store pickup order from the customer's cart. NEVER set confirmed=True unless the customer explicitly confirmed."""
        cart = db.get_customer_cart(customer_id)
        if not cart["items"]:
            return json.dumps({"created": False, "error": "Cart is empty. Add items before placing an order."})
        if not confirmed or not customer_name.strip() or not customer_phone.strip():
            return json.dumps(
                {
                    "created": False,
                    "needs_confirmation": True,
                    "summary": {
                        "items": [i.model_dump() for i in cart["items"]],
                        "total_inr": cart["total_amount"],
                        "pickup_slot": pickup_slot,
                    },
                    "message": "Please confirm the order summary and provide your name and phone number to reserve stock.",
                }
            )
        try:
            order = db.create_pickup_order(
                customer_id=customer_id,
                customer_name=customer_name,
                customer_phone=customer_phone,
                pickup_slot=pickup_slot,
            )
            return json.dumps({"created": True, "order": order.model_dump()})
        except ValueError as err:
            return json.dumps({"created": False, "error": str(err)})

    @tool
    def check_order_status(order_id: str) -> str:
        """Check status of a pickup order belonging to this customer by Order ID or Pickup Token."""
        orders = db.get_customer_orders(customer_id=customer_id, token_or_id=order_id)
        if not orders:
            return json.dumps({"found": False, "message": f"No order found for '{order_id}' under your account."})
        return json.dumps({"found": True, "order": orders[0].model_dump()})

    return [
        search_products,
        check_stock,
        compare_products,
        recommend_substitutes,
        get_fresh_deals,
        build_recipe_basket,
        manage_cart,
        calculate_cart_total,
        create_pickup_order,
        check_order_status,
    ]


def build_customer_langgraph(
    db: SupermarketDB,
    customer_id: str,
    groq_api_key: str,
    model_name: str = "openai/gpt-oss-120b",
):
    tools = build_customer_tools(db, customer_id)
    llm = ChatGroq(api_key=groq_api_key, model=model_name, temperature=0.1).bind_tools(tools)

    def agent_node(state: CustomerAgentState) -> dict[str, list[BaseMessage]]:
        msgs = [SystemMessage(content=CUSTOMER_SYSTEM_PROMPT), *state["messages"]]
        return {"messages": [llm.invoke(msgs)]}

    graph = StateGraph(CustomerAgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")
    return graph.compile()


def _extract_suggested_basket(tool_outputs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for tc in tool_outputs:
        if tc.get("tool") == "build_recipe_basket" and isinstance(tc.get("output"), dict):
            return tc["output"].get("items", [])
    return []


def _run_guided_customer_agent(user_message: str, db: SupermarketDB, customer_id: str) -> dict[str, Any]:
    """Deterministic fallback when no Groq key is configured or offline."""
    tools = {t.name: t for t in build_customer_tools(db, customer_id)}
    lower = user_message.lower()
    trace: list[dict[str, Any]] = []

    # 1. Order status check
    tok_match = re.search(r"\b(ORD-[A-Z0-9\-]+|PKP-[A-Z0-9]+)\b", user_message, re.I)
    if tok_match or "order status" in lower or "my order" in lower:
        code = tok_match.group(1) if tok_match else ""
        if code:
            res = json.loads(tools["check_order_status"].invoke({"order_id": code}))
            trace.append({"tool": "check_order_status", "args": {"order_id": code}, "output": res})
            if not res["found"]:
                return {"reply": res["message"], "tool_calls": trace, "suggested_basket": []}
            o = res["order"]
            return {
                "reply": f"**Order `{o['order_id']}`** (Token: **`{o['pickup_token']}`**) — Status: **{o['status']}** | Total: **₹{o['total_amount']:,.2f}** | Slot: {o['pickup_slot']}",
                "tool_calls": trace,
                "suggested_basket": [],
            }

    # 2. Fresh deals
    if any(k in lower for k in ["deal", "discount", "offer", "clearance", "expir", "save"]):
        res = json.loads(tools["get_fresh_deals"].invoke({}))
        trace.append({"tool": "get_fresh_deals", "args": {}, "output": res})
        deals = res.get("deals", [])
        if not deals:
            return {"reply": "No clearance deals are active right now.", "tool_calls": trace, "suggested_basket": []}
        lines = ["**Today's Fresh Deals (Approved Clearance Discounts):**\n"]
        for d in deals:
            lines.append(
                f"- **{d['name']}** (`{d['sku']}`) — ~~₹{d['current_price']:,.2f}~~ **₹{d['final_price']:,.2f}** "
                f"({int(d['discount_pct'])}% off · {d['urgency']} · {d['available_qty']} {d['unit']} left)"
            )
        return {"reply": "\n".join(lines), "tool_calls": trace, "suggested_basket": []}

    # 3. Budget / Recipe shopping
    budget_match = re.search(r"(?:₹|rs\.?|inr)?\s*(\d{2,5})", lower)
    people_match = re.search(r"(\d+)\s*(?:people|persons|members|family)", lower)
    if any(k in lower for k in ["budget", "breakfast", "recipe", "meal", "groceries", "family", "suggest", "tea", "chai", "dinner", "lunch"]):
        budget = float(budget_match.group(1)) if budget_match else 500.0
        people = int(people_match.group(1)) if people_match else 4
        res = json.loads(tools["build_recipe_basket"].invoke({"meal": user_message, "people": people, "budget": budget}))
        trace.append({"tool": "build_recipe_basket", "args": {"meal": user_message, "people": people, "budget": budget}, "output": res})
        items = res.get("items", [])
        lines = [f"**Suggested Basket (Budget: ₹{budget:,.0f} · For {people} people):**\n"]
        for it in items:
            lines.append(f"- `{it['sku']}` **{it['name']}** × {it['qty']} {it['unit']} — **₹{it['line_total']:,.2f}**")
        lines.append(f"\n**Basket Total:** ₹{res['basket_total_inr']:,.2f} (Remaining: ₹{res['remaining_budget_inr']:,.2f})")
        lines.append("\nClick **Add Suggested Basket to Cart** below if you'd like to add these items!")
        return {"reply": "\n".join(lines), "tool_calls": trace, "suggested_basket": items}

    # 4. Pickup order intent (add requested items if specified, then summarize cart & ask for confirmation)
    item_matches = re.findall(r"(\d+)\s*(?:packets?|loaves?|loaf|packs?|kg|bottles?|jars?|boxes?|cans?|trays?|dozens?)?\s*(?:of\s+)?([a-zA-Z\s]+?)(?=\band\b|,|\bfor\b|\bpickup\b|$)", lower)
    if ("pickup" in lower or "pick up" in lower or ("place" in lower and "order" in lower)) and (
        item_matches or any(k in lower for k in ["place", "confirm", "checkout", "now", "cart"])
    ):
        added_lines: list[str] = []
        for qty_s, phrase in item_matches:
            q = int(qty_s)
            clean_p = re.sub(r"\b(want|need|buy|two|one|order|pickup|at|pm|am)\b", " ", phrase).strip()
            if not clean_p:
                continue
            search_r = json.loads(tools["search_products"].invoke({"query": clean_p}))
            trace.append({"tool": "search_products", "args": {"query": clean_p}, "output": search_r})
            if search_r["products"]:
                prod = search_r["products"][0]
                m_res = json.loads(tools["manage_cart"].invoke({"action": "add", "product_id": prod["sku"], "quantity": q}))
                trace.append({"tool": "manage_cart", "args": {"action": "add", "sku": prod["sku"], "qty": q}, "output": m_res})
                if m_res.get("ok"):
                    added_lines.append(f"- **{prod['name']}** × {q} {prod['unit']}")
                else:
                    sub_r = json.loads(tools["recommend_substitutes"].invoke({"product_id": prod["sku"]}))
                    trace.append({"tool": "recommend_substitutes", "args": {"product_id": prod["sku"]}, "output": sub_r})
                    added_lines.append(f"- ⚠️ {m_res.get('error')}")

        tot_r = json.loads(tools["calculate_cart_total"].invoke({}))
        trace.append({"tool": "calculate_cart_total", "args": {}, "output": tot_r})
        conf_r = json.loads(tools["create_pickup_order"].invoke({"confirmed": False}))
        trace.append({"tool": "create_pickup_order", "args": {"confirmed": False}, "output": conf_r})

        reply = (
            "**Pickup Order Summary (Confirmation Required):**\n\n"
            + ("\n".join(added_lines) if added_lines else "")
            + f"\n\n**Payable Total:** ₹{tot_r['total_inr']:,.2f}\n"
            + "Open the **Cart** tab to enter your name, phone, and pickup slot and click **Confirm & Place Pickup Order**."
        )
        return {"reply": reply, "tool_calls": trace, "suggested_basket": []}

    # 5. Product search / availability / substitute check
    cleaned = re.sub(r"[^\w\s]", " ", lower)
    cleaned = re.sub(r"\b(do|you|have|is|are|available|in|stock|find|search|i|want|need|price|of|for|the|me|check|please)\b", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    search_r = json.loads(tools["search_products"].invoke({"query": cleaned}))
    trace.append({"tool": "search_products", "args": {"query": cleaned}, "output": search_r})
    prods = search_r.get("products", [])
    if not prods:
        return {
            "reply": f"I couldn't find an active product matching `{cleaned or user_message}`. Try searching for Atta, Milk, Tea, Rice, Bread, or ask for **Today's Fresh Deals**.",
            "tool_calls": trace,
            "suggested_basket": [],
        }

    top = prods[0]
    if not top["in_stock"]:
        sub_r = json.loads(tools["recommend_substitutes"].invoke({"product_id": top["sku"]}))
        trace.append({"tool": "recommend_substitutes", "args": {"product_id": top["sku"]}, "output": sub_r})
        subs = sub_r.get("substitutes", [])
        sub_txt = "\n".join(
            f"- **{s['name']}** (`{s['sku']}`) — ₹{s['price_inr']:,.2f}/{s['unit']} ({s['available_qty']} in stock)"
            for s in subs
        )
        return {
            "reply": f"**{top['name']}** is currently out of stock. Here are in-stock alternatives in **{top['category']}**:\n\n{sub_txt}",
            "tool_calls": trace,
            "suggested_basket": [],
        }

    lines = [
        f"- **{p['name']}** (`{p['sku']}`) — **₹{p['price_inr']:,.2f}** / {p['unit']} · **{p['available_qty']} in stock**"
        for p in prods[:5]
    ]
    return {"reply": "Here is what we have in stock:\n\n" + "\n".join(lines), "tool_calls": trace, "suggested_basket": []}


def run_customer_agent(
    user_message: str,
    db: SupermarketDB,
    customer_id: str,
    groq_api_key: Optional[str] = None,
    model_name: str = "openai/gpt-oss-120b",
    history: Optional[list[dict[str, str]]] = None,
) -> dict[str, Any]:
    """Run a customer request through LangGraph+Groq (or deterministic fallback if no key)."""
    if not groq_api_key or not groq_api_key.strip():
        return _run_guided_customer_agent(user_message, db, customer_id)

    try:
        compiled = build_customer_langgraph(
            db=db,
            customer_id=customer_id,
            groq_api_key=groq_api_key.strip(),
            model_name=model_name,
        )
        msgs: list[BaseMessage] = []
        for turn in history or []:
            if turn["role"] == "user":
                msgs.append(HumanMessage(content=turn["content"]))
            elif turn["role"] == "assistant":
                msgs.append(AIMessage(content=turn["content"]))
        msgs.append(HumanMessage(content=user_message))

        result = compiled.invoke({"messages": msgs}, config={"recursion_limit": 12})
        out_msgs: list[BaseMessage] = result["messages"]

        tool_calls: list[dict[str, Any]] = []
        for m in out_msgs[len(msgs) :]:
            if isinstance(m, AIMessage) and getattr(m, "tool_calls", None):
                for tc in m.tool_calls:
                    tool_calls.append({"tool": tc["name"], "args": tc["args"], "output": None})
            elif getattr(m, "type", "") == "tool" and tool_calls:
                try:
                    parsed_out = json.loads(str(m.content))
                except Exception:
                    parsed_out = str(m.content)
                for tc in reversed(tool_calls):
                    if tc["output"] is None:
                        tc["output"] = parsed_out
                        break

        reply = ""
        for m in reversed(out_msgs):
            if isinstance(m, AIMessage) and m.content:
                reply = str(m.content)
                break

        return {
            "reply": reply or "How else can I help you shop today?",
            "tool_calls": tool_calls,
            "suggested_basket": _extract_suggested_basket(tool_calls),
        }
    except Exception:
        return _run_guided_customer_agent(user_message, db, customer_id)
