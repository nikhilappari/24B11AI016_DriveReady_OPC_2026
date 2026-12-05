from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from customer_agent import run_customer_agent
from database import SupermarketDB


def _make_db(tmp_path: Path) -> SupermarketDB:
    return SupermarketDB(str(tmp_path / "customer_test.db"))


def _set_inventory(db: SupermarketDB, sku: str, *, stock_qty: int | None = None, expiry_date: str | None = None) -> None:
    with db._connect() as conn:
        if stock_qty is not None:
            conn.execute("UPDATE inventory SET stock_qty = ? WHERE sku = ?", (stock_qty, sku))
        if expiry_date is not None:
            conn.execute("UPDATE inventory SET expiry_date = ? WHERE sku = ?", (expiry_date, sku))


def test_fresh_deals_exclude_expired_and_apply_discounts(tmp_path: Path) -> None:
    db = _make_db(tmp_path)
    today_iso = date.today().isoformat()
    expired_date = (date.today() - timedelta(days=1)).isoformat()
    _set_inventory(db, "BRD-004", expiry_date=expired_date)

    deals = db.get_fresh_deals()
    skus = {d["sku"] for d in deals}
    assert "BRD-004" not in skus
    assert len(deals) > 0
    for d in deals:
        assert d["expiry_date"] >= today_iso
        assert d["discount_pct"] > 0
        assert d["final_price"] < d["current_price"]
        assert d["available_qty"] > 0


def test_customer_agent_search_substitutes_budget_recipe_and_guard(tmp_path: Path) -> None:
    db = _make_db(tmp_path)
    cid = "CUST-AGENT1"
    db.ensure_customer(cid)

    # 1. Product search
    res_search = run_customer_agent("Do you have Aashirvaad Atta?", db, cid)
    assert "Aashirvaad" in res_search["reply"]
    assert "search_products" in [tc["tool"] for tc in res_search["tool_calls"]]

    # 2. Product unavailable -> same-category substitutes
    _set_inventory(db, "MLK-003", stock_qty=0)
    res_sub = run_customer_agent("I want Heritage Milk", db, cid)
    assert "recommend_substitutes" in [tc["tool"] for tc in res_sub["tool_calls"]]
    assert "out of stock" in res_sub["reply"].lower() or "unavailable" in res_sub["reply"].lower()

    # 3. Budget shopping (₹500 family groceries)
    res_budget = run_customer_agent("I have ₹500. Suggest groceries for my family.", db, cid)
    assert "build_recipe_basket" in [tc["tool"] for tc in res_budget["tool_calls"]]
    assert res_budget["suggested_basket"]
    total_budget = sum(item["line_total"] for item in res_budget["suggested_basket"])
    assert total_budget <= 500.0

    # 4. Recipe shopping (breakfast for 4 people)
    res_recipe = run_customer_agent("I want to prepare breakfast for four people.", db, cid)
    assert "build_recipe_basket" in [tc["tool"] for tc in res_recipe["tool_calls"]]
    assert res_recipe["suggested_basket"]

    # 5. Pickup order confirmation guard (must NOT create order without confirmation)
    db.manage_customer_cart(cid, "add", "ATT-001", 1)
    res_guard = run_customer_agent("Place my pickup order now", db, cid)
    assert "confirm" in res_guard["reply"].lower()
    assert len(db.get_customer_orders(customer_id=cid)) == 0


def test_isolated_carts_and_atomic_pickup_order_lifecycle(tmp_path: Path) -> None:
    db = _make_db(tmp_path)
    c1, c2 = "CUST-ONE", "CUST-TWO"
    db.ensure_customer(c1)
    db.ensure_customer(c2)

    db.manage_customer_cart(c1, "add", "ATT-001", 2)
    db.manage_customer_cart(c2, "add", "RIC-002", 1)

    cart1 = db.get_customer_cart(c1)
    cart2 = db.get_customer_cart(c2)
    assert [i.sku for i in cart1["items"]] == ["ATT-001"]
    assert [i.sku for i in cart2["items"]] == ["RIC-002"]

    before_stock = db.get_by_barcode_or_sku("ATT-001").stock_qty
    order = db.create_pickup_order(
        customer_id=c1,
        customer_name="Asha Rao",
        customer_phone="9876543210",
        pickup_slot="6:00 PM - 7:00 PM",
    )
    assert order.pickup_token.startswith("PKP-")
    assert "DEMO" in order.payment_status
    assert order.status == "Awaiting Preparation"
    assert db.get_by_barcode_or_sku("ATT-001").stock_qty == before_stock - 2
    assert db.get_customer_cart(c1)["item_count"] == 0

    # Lookup by pickup token
    found = db.get_customer_orders(token_or_id=order.pickup_token)
    assert len(found) == 1
    assert found[0].order_id == order.order_id

    # Mark Ready -> Complete Pickup (records sale without double-deducting stock)
    ready = db.update_pickup_order_status(order.order_id, "Ready for Pickup", actor="Cashier")
    assert ready.status == "Ready for Pickup"

    completed = db.update_pickup_order_status(order.order_id, "Completed", period="Evening", actor="Cashier")
    assert completed.status == "Completed"
    assert "DEMO_PAID" in completed.payment_status
    assert db.get_by_barcode_or_sku("ATT-001").stock_qty == before_stock - 2

    # Insufficient stock protection on second order
    _set_inventory(db, "RIC-002", stock_qty=1)
    db.manage_customer_cart(c2, "update", "RIC-002", 1)
    _set_inventory(db, "RIC-002", stock_qty=0)
    with pytest.raises(ValueError, match="Insufficient stock"):
        db.create_pickup_order(c2, "Ravi Kumar", "9123456789")

    # Cancellation restores reserved stock
    _set_inventory(db, "TEA-009", stock_qty=10)
    db.manage_customer_cart(c1, "add", "TEA-009", 3)
    o_cancel = db.create_pickup_order(c1, "Asha Rao", "9876543210")
    assert db.get_by_barcode_or_sku("TEA-009").stock_qty == 7
    cancelled = db.update_pickup_order_status(o_cancel.order_id, "Cancelled", actor="Customer")
    assert cancelled.status == "Cancelled"
    assert db.get_by_barcode_or_sku("TEA-009").stock_qty == 10


def test_separate_staff_and_customer_auth_isolation(tmp_path: Path) -> None:
    db = _make_db(tmp_path)

    # Staff auth
    assert db.authenticate_staff("admin", "wrong") is None
    staff = db.authenticate_staff("admin", "admin123")
    assert staff is not None and staff["role"] == "Store Manager"
    assert db.authenticate_customer("admin", "admin123") is None

    # Customer registration & auth
    reg = db.register_customer("Meera Nair", "9000112233", "pass123")
    assert reg["customer_id"].startswith("CUST-")
    assert db.authenticate_customer("9000112233", "wrong") is None
    cust = db.authenticate_customer("9000112233", "pass123")
    assert cust is not None and cust["name"] == "Meera Nair"
    assert db.authenticate_staff("9000112233", "pass123") is None

    # Demo customer
    demo = db.authenticate_customer("9876543210", "demo123")
    assert demo is not None and demo["name"] == "Priya Sharma"


def test_customer_storefront_ui_flow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "sm_cust_ui.db"
    monkeypatch.setenv("SUPERMARKET_DB_PATH", str(db_file))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    app_path = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(app_path, default_timeout=15)
    at.run()
    assert not at.exception

    # Switch Portal View to Customer Storefront -> requires separate customer login
    portal_radio = [r for r in at.radio if r.key == "portal_mode"][0]
    portal_radio.set_value("Customer Storefront").run()
    assert not at.exception
    assert at.session_state["customer_user"] is None

    # Sign in as Demo Customer
    [b for b in at.button if b.key == "cust_demo_login_btn"][0].click().run()
    assert not at.exception
    assert at.session_state["customer_user"]["name"] == "Priya Sharma"
    assert at.session_state["cust_page"] == "Home"

    # Navigate to Products and add first available item to cart
    prod_btn = [b for b in at.button if b.key == "cnav_Products"][0]
    prod_btn.click().run()
    assert not at.exception
    assert at.session_state["cust_page"] == "Products"

    add_btns = [b for b in at.button if (b.key or "").startswith("cprod_add_") and not b.disabled]
    assert len(add_btns) > 0
    add_btns[0].click().run()
    assert not at.exception

    # Navigate to Cart and place pickup order
    cart_btn = [b for b in at.button if b.key == "cnav_Cart"][0]
    cart_btn.click().run()
    assert not at.exception
    assert at.session_state["cust_page"] == "Cart"

    name_in = [t for t in at.text_input if t.label == "Your Name"][0]
    phone_in = [t for t in at.text_input if t.label == "Phone Number"][0]
    confirm_chk = [c for c in at.checkbox if "confirm this pickup order" in c.label][0]
    name_in.set_value("Test Shopper")
    phone_in.set_value("9998887776")
    confirm_chk.check()
    place_btn = [b for b in at.button if "Confirm & Place Pickup Order" in b.label][0]
    place_btn.click().run()
    assert not at.exception
    assert at.session_state["cust_page"] == "My Orders"
    assert any("PKP-" in s.value for s in at.success)
