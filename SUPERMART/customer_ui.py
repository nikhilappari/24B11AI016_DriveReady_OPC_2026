from __future__ import annotations

import json
import os
import uuid
from datetime import date
from typing import Any, Callable

import streamlit as st

from customer_agent import run_customer_agent
from database import SupermarketDB


def _ensure_customer_session(db: SupermarketDB) -> str:
    if "customer_id" not in st.session_state:
        cid = f"CUST-{uuid.uuid4().hex[:8].upper()}"
        st.session_state.customer_id = cid
        db.ensure_customer(cid)
    if "cust_page" not in st.session_state:
        st.session_state.cust_page = "Home"
    if "cust_messages" not in st.session_state:
        st.session_state.cust_messages = [
            {
                "role": "assistant",
                "content": (
                    "Hi! I'm your **Supermart AI Shopping Assistant**. Ask me to find products, check live stock, "
                    "recommend substitutes, build a meal or budget basket, check **Today's Fresh Deals**, or place a **Pickup Order**."
                ),
                "tool_calls": [],
                "suggested_basket": [],
            }
        ]
    return st.session_state.customer_id


def _run_customer_chat(prompt: str, db: SupermarketDB, customer_id: str, model_name: str) -> None:
    st.session_state.cust_messages.append({"role": "user", "content": prompt, "tool_calls": [], "suggested_basket": []})
    api_key = os.environ.get("GROQ_API_KEY", "").strip() or None
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in st.session_state.cust_messages[:-1]
    ]
    with st.spinner("Finding products and checking live stock..."):
        res = run_customer_agent(
            user_message=prompt,
            db=db,
            customer_id=customer_id,
            groq_api_key=api_key,
            model_name=model_name,
            history=history,
        )
    st.session_state.cust_messages.append(
        {
            "role": "assistant",
            "content": res["reply"],
            "tool_calls": res.get("tool_calls", []),
            "suggested_basket": res.get("suggested_basket", []),
        }
    )


def render_customer_storefront(
    db: SupermarketDB,
    all_products: list[Any],
    deals: list[dict[str, Any]],
    logo_b64: str,
    groq_model: str,
    bump_version_fn: Callable[[], None],
) -> None:
    """Render the customer-facing Supermart AI Storefront & Shopping Assistant."""
    customer_id = _ensure_customer_session(db)
    cart = db.get_customer_cart(customer_id)
    cart_count = cart["item_count"]
    today_iso = date.today().isoformat()
    active_products = [p for p in all_products if p.expiry_date >= today_iso]
    deal_map = {d["sku"]: d for d in deals}

    # Clean Ecommerce Header
    logo_img = (
        f'<img src="data:image/png;base64,{logo_b64}" alt="Supermart" style="height:48px;width:auto;display:block;">'
        if logo_b64
        else '<div style="font-size:26px;font-weight:700;color:#0F172A;">Supermart</div>'
    )
    st.markdown(
        f"""
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:14px;
                    background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:18px 24px;margin-bottom:18px;
                    box-shadow:0 1px 3px rgba(15,23,42,0.05);">
            <div>
                {logo_img}
                <div style="font-size:15px;color:#475569;margin-top:4px;">Fresh Groceries · AI Shopping Assistant · Express Store Pickup</div>
            </div>
            <div style="display:flex;gap:10px;align-items:center;">
                <span style="background:#ECFDF5;color:#065F46;border:1px solid #A7F3D0;padding:6px 14px;border-radius:999px;font-size:14px;font-weight:600;">
                    {len(deals)} Fresh Deals Live
                </span>
                <span style="background:#EFF6FF;color:#1E3A8A;border:1px solid #BFDBFE;padding:6px 14px;border-radius:999px;font-size:14px;font-weight:600;">
                    Cart: {cart_count} item(s) · ₹{cart['total_amount']:,.0f}
                </span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Customer Navigation Bar
    cust_nav = [
        ("Home", ":material/home:"),
        ("Products", ":material/storefront:"),
        ("AI Assistant", ":material/smart_toy:"),
        ("Fresh Deals", ":material/local_offer:"),
        ("My Orders", ":material/receipt_long:"),
        (f"Cart ({cart_count})", ":material/shopping_cart:"),
    ]
    with st.container(key="saas_nav_bar"):
        cols = st.columns(len(cust_nav))
        for col, (lbl, ico) in zip(cols, cust_nav):
            base_key = "Cart" if lbl.startswith("Cart") else lbl
            is_active = st.session_state.cust_page == base_key
            if col.button(
                lbl,
                key=f"cnav_{base_key}",
                icon=ico,
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                st.session_state.cust_page = base_key
                st.rerun()

    page = st.session_state.cust_page
    if st.session_state.get("cust_notice"):
        st.success(st.session_state.pop("cust_notice"), icon=":material/check_circle:")
    if st.session_state.get("cust_error"):
        st.error(st.session_state.pop("cust_error"), icon=":material/error:")

    # --- HOME ---
    if page == "Home":
        c_hero1, c_hero2 = st.columns([1.6, 1], vertical_alignment="center")
        with c_hero1:
            st.subheader("Shop Smarter with Supermart AI")
            st.write("Search live store inventory, get meal or budget baskets, grab near-expiry discounts, and reserve your order for express counter pickup.")
            with st.form("home_ai_form", clear_on_submit=True, border=False):
                hc1, hc2 = st.columns([4, 1])
                hq = hc1.text_input("Ask AI", placeholder="Try: 'Breakfast for 4 people' or 'Groceries under ₹500'...", label_visibility="collapsed")
                hsub = hc2.form_submit_button("Ask AI", type="primary", use_container_width=True)
            if hsub and hq.strip():
                _run_customer_chat(hq.strip(), db, customer_id, groq_model)
                st.session_state.cust_page = "AI Assistant"
                st.rerun()
        with c_hero2:
            with st.container(border=True):
                st.markdown("**Quick AI Shopping Prompts**")
                if st.button("Breakfast for 4 people", use_container_width=True):
                    _run_customer_chat("I want to prepare breakfast for four people.", db, customer_id, groq_model)
                    st.session_state.cust_page = "AI Assistant"
                    st.rerun()
                if st.button("Family groceries under ₹500", use_container_width=True):
                    _run_customer_chat("I have ₹500. Suggest groceries for my family.", db, customer_id, groq_model)
                    st.session_state.cust_page = "AI Assistant"
                    st.rerun()
                if st.button("Today's Fresh Deals", use_container_width=True):
                    st.session_state.cust_page = "Fresh Deals"
                    st.rerun()

        st.subheader("Popular & Recommended Products")
        p_cols = st.columns(4)
        for idx, p in enumerate([x for x in active_products if x.stock_qty > 0][:4]):
            with p_cols[idx]:
                with st.container(border=True):
                    st.markdown(f"**{p.name}**")
                    st.caption(f"{p.category} · `{p.sku}`")
                    deal = deal_map.get(p.sku)
                    if deal:
                        st.markdown(f"~~₹{p.unit_price:,.2f}~~ **₹{deal['final_price']:,.2f}** ({int(deal['discount_pct'])}% off)")
                    else:
                        st.markdown(f"**₹{p.unit_price:,.2f}** / {p.unit}")
                    st.caption(f"{p.stock_qty} {p.unit} available")
                    if st.button("Add to Cart", key=f"home_add_{p.sku}", type="primary", use_container_width=True):
                        try:
                            db.manage_customer_cart(customer_id, "add", p.sku, 1)
                            st.session_state.cust_notice = f"Added 1 {p.unit} of {p.name} to cart."
                            st.rerun()
                        except ValueError as err:
                            st.session_state.cust_error = str(err)
                            st.rerun()

    # --- PRODUCTS ---
    elif page == "Products":
        st.subheader("Live Supermarket Catalog")
        f1, f2, f3 = st.columns([2, 1, 1])
        q = f1.text_input("Search products", placeholder="Search Atta, Milk, Tea, Rice...")
        cats = ["All"] + sorted({p.category for p in active_products})
        cat = f2.selectbox("Category", cats)
        sort_by = f3.selectbox("Sort by", ["Name (A-Z)", "Price: Low to High", "Price: High to Low"])

        items = active_products
        if q.strip():
            toks = q.strip().lower().split()
            items = [p for p in items if all(t in f"{p.sku} {p.name} {p.category}".lower() for t in toks)]
        if cat != "All":
            items = [p for p in items if p.category == cat]
        if sort_by == "Price: Low to High":
            items = sorted(items, key=lambda p: p.unit_price)
        elif sort_by == "Price: High to Low":
            items = sorted(items, key=lambda p: p.unit_price, reverse=True)

        cols = st.columns(3)
        for idx, p in enumerate(items):
            with cols[idx % 3]:
                with st.container(border=True):
                    st.markdown(f"**{p.name}**")
                    st.caption(f"`{p.sku}` · {p.category}")
                    deal = deal_map.get(p.sku)
                    if deal:
                        st.markdown(f"~~₹{p.unit_price:,.2f}~~ **₹{deal['final_price']:,.2f}** / {p.unit} · **{int(deal['discount_pct'])}% Off**")
                    else:
                        st.markdown(f"**₹{p.unit_price:,.2f}** / {p.unit}")
                    st.caption(f"{'In Stock' if p.stock_qty > 0 else 'Out of Stock'} ({p.stock_qty} {p.unit})")
                    c_q, c_b = st.columns([1, 1.6])
                    add_q = c_q.number_input("Qty", min_value=1, max_value=max(1, p.stock_qty), value=1, key=f"cprod_q_{p.sku}", label_visibility="collapsed")
                    if c_b.button("Add to Cart", key=f"cprod_add_{p.sku}", type="primary", disabled=(p.stock_qty <= 0), use_container_width=True):
                        try:
                            db.manage_customer_cart(customer_id, "add", p.sku, int(add_q))
                            st.session_state.cust_notice = f"Added {add_q} {p.unit} of {p.name} to cart."
                            st.rerun()
                        except ValueError as err:
                            st.session_state.cust_error = str(err)
                            st.rerun()

    # --- AI ASSISTANT ---
    elif page == "AI Assistant":
        st.subheader("Supermart AI Shopping Assistant")
        qb1, qb2, qb3, qb4 = st.columns(4)
        if qb1.button("Find Red Label Tea", use_container_width=True):
            _run_customer_chat("Do you have Red Label Tea 500g?", db, customer_id, groq_model)
            st.rerun()
        if qb2.button("₹500 Family Groceries", use_container_width=True):
            _run_customer_chat("I have ₹500. Suggest groceries for my family.", db, customer_id, groq_model)
            st.rerun()
        if qb3.button("Breakfast for 4", use_container_width=True):
            _run_customer_chat("I want to prepare breakfast for four people.", db, customer_id, groq_model)
            st.rerun()
        if qb4.button("Today's Discounts", use_container_width=True):
            _run_customer_chat("What discounts are available today?", db, customer_id, groq_model)
            st.rerun()

        for idx, m in enumerate(st.session_state.cust_messages):
            with st.chat_message(m["role"]):
                st.markdown(m["content"])
                if m.get("suggested_basket"):
                    if st.button("Add Suggested Basket to Cart", key=f"add_basket_{idx}", type="primary"):
                        added = 0
                        for bi in m["suggested_basket"]:
                            try:
                                db.manage_customer_cart(customer_id, "add", bi["sku"], int(bi["qty"]))
                                added += 1
                            except ValueError:
                                pass
                        st.session_state.cust_notice = f"Added {added} suggested item(s) to your cart."
                        st.rerun()
                if m.get("tool_calls"):
                    with st.expander(f"Tools Used ({len(m['tool_calls'])})"):
                        st.code(json.dumps(m["tool_calls"], indent=2, default=str), language="json")

        with st.form("cust_ai_form", clear_on_submit=True, border=False):
            ca1, ca2 = st.columns([5, 1], vertical_alignment="center")
            c_prompt = ca1.text_input(
                "Ask Shopping Assistant",
                placeholder="Ask about products, substitutes, recipes, ₹500 budget baskets, or pickup orders...",
                label_visibility="collapsed",
            )
            c_send = ca2.form_submit_button("Send", icon=":material/send:", type="primary", use_container_width=True)
        if c_send and c_prompt.strip():
            _run_customer_chat(c_prompt.strip(), db, customer_id, groq_model)
            st.rerun()

    # --- FRESH DEALS ---
    elif page == "Fresh Deals":
        st.subheader("Today's Fresh Deals (Approved Clearance Offers)")
        if not deals:
            st.info("No clearance deals active right now.")
        else:
            dcols = st.columns(3)
            for idx, d in enumerate(deals):
                with dcols[idx % 3]:
                    with st.container(border=True):
                        st.markdown(f"**{d['name']}**")
                        st.caption(f"`{d['sku']}` · {d['urgency']} (Exp: {d['expiry_date']})")
                        st.markdown(f"~~₹{d['current_price']:,.2f}~~ → **₹{d['final_price']:,.2f}** / {d['unit']} (**{int(d['discount_pct'])}% OFF**)")
                        st.caption(f"Available: {d['available_qty']} {d['unit']}")
                        if st.button("Add Deal to Cart", key=f"deal_add_{d['sku']}", type="primary", use_container_width=True):
                            try:
                                db.manage_customer_cart(customer_id, "add", d["sku"], 1)
                                st.session_state.cust_notice = f"Added {d['name']} at ₹{d['final_price']:,.2f} to cart."
                                st.rerun()
                            except ValueError as err:
                                st.session_state.cust_error = str(err)
                                st.rerun()

    # --- MY ORDERS ---
    elif page == "My Orders":
        st.subheader("My Pickup Orders")
        orders = db.get_customer_orders(customer_id=customer_id)
        if not orders:
            st.info("You haven't placed any pickup orders yet. Add items to your Cart to place one!")
        for o in orders:
            with st.expander(f"Order {o.order_id} · Token: {o.pickup_token} · ₹{o.total_amount:,.2f} · {o.status}", expanded=True):
                st.caption(f"Pickup Slot: {o.pickup_slot} | Payment: {o.payment_status} | Placed: {o.created_at}")
                for it in o.items:
                    st.write(f"- `{it.sku}` {it.product_name}: **{it.qty} {it.unit}** × ₹{it.final_unit_price:,.2f} = **₹{it.line_total:,.2f}**")
                if o.status in {"Awaiting Preparation", "Ready for Pickup"}:
                    if st.button("Cancel Order & Release Stock", key=f"cancel_ord_{o.order_id}"):
                        db.update_pickup_order_status(o.order_id, "Cancelled", actor="Customer")
                        bump_version_fn()
                        st.session_state.cust_notice = f"Order {o.order_id} cancelled and reserved stock restored."
                        st.rerun()

    # --- CART ---
    elif page == "Cart":
        st.subheader("Your Shopping Cart & Express Pickup Checkout")
        if not cart["items"]:
            st.info("Your cart is empty. Browse **Products**, **Fresh Deals**, or ask the **AI Assistant**.")
        else:
            c_left, c_right = st.columns([1.6, 1])
            with c_left:
                for it in cart["items"]:
                    with st.container(border=True):
                        r1, r2, r3, r4, r5 = st.columns([2.4, 0.5, 0.5, 0.5, 1.0], vertical_alignment="center")
                        r1.markdown(f"**{it.product_name}**  \n₹{it.final_unit_price:,.2f} / {it.unit} ({it.available_stock} left)")
                        if r2.button("−", key=f"cc_dec_{it.sku}", use_container_width=True):
                            db.manage_customer_cart(customer_id, "update", it.sku, it.qty - 1)
                            st.rerun()
                        r3.markdown(f"<div style='text-align:center;font-weight:700;'>{it.qty}</div>", unsafe_allow_html=True)
                        if r4.button("+", key=f"cc_inc_{it.sku}", use_container_width=True):
                            try:
                                db.manage_customer_cart(customer_id, "update", it.sku, it.qty + 1)
                            except ValueError as err:
                                st.session_state.cust_error = str(err)
                            st.rerun()
                        r5.markdown(f"**₹{it.line_total:,.2f}**")

            with c_right:
                with st.container(border=True):
                    st.markdown("### Order Summary")
                    st.write(f"**Subtotal:** ₹{cart['subtotal']:,.2f}")
                    if cart["discount_total"] > 0:
                        st.write(f"**Fresh Deal Savings:** -₹{cart['discount_total']:,.2f}")
                    st.markdown(f"### Total Payable: ₹{cart['total_amount']:,.2f}")
                    st.caption("Payment Mode: **DEMO (Simulated Pay at Pickup Counter)**")
                    cu_info = st.session_state.get("customer_user") or {}
                    with st.form("pickup_checkout_form"):
                        cname = st.text_input("Your Name", value=cu_info.get("name", ""), placeholder="e.g., Priya Sharma")
                        cphone = st.text_input("Phone Number", value=cu_info.get("phone", ""), placeholder="e.g., +91-98480-12345")
                        cslot = st.selectbox("Pickup Time Slot", ["5:00 PM - 6:00 PM", "6:00 PM - 7:00 PM", "7:00 PM - 8:00 PM", "Tomorrow Morning"])
                        confirm_chk = st.checkbox("I confirm this pickup order and want to reserve stock")
                        place_btn = st.form_submit_button("Confirm & Place Pickup Order", type="primary", use_container_width=True)
                    if place_btn:
                        if not confirm_chk:
                            st.error("Please tick the confirmation checkbox before placing the order.")
                        else:
                            try:
                                order = db.create_pickup_order(
                                    customer_id=customer_id,
                                    customer_name=cname,
                                    customer_phone=cphone,
                                    pickup_slot=cslot,
                                    payment_mode="DEMO_PAY_AT_COUNTER",
                                )
                                bump_version_fn()
                                st.session_state.cust_notice = (
                                    f"Order Confirmed! Order ID: {order.order_id} | Pickup Token: {order.pickup_token} "
                                    f"(Show this token at the counter)."
                                )
                                st.session_state.cust_page = "My Orders"
                                st.rerun()
                            except ValueError as err:
                                st.error(str(err))
