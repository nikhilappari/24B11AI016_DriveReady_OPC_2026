from __future__ import annotations

import os
from pathlib import Path
from streamlit.testing.v1 import AppTest


def test_supermarket_streamlit_app_renders_and_runs_scenario(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "sm_ui.db"
    monkeypatch.setenv("SUPERMARKET_DB_PATH", str(db_file))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    app_path = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(app_path, default_timeout=15)
    at.run()
    assert not at.exception
    assert at.session_state["staff_user"] is None

    # Sign in to Store Operations
    [t for t in at.text_input if t.key == "staff_login_user"][0].set_value("admin")
    [t for t in at.text_input if t.key == "staff_login_pass"][0].set_value("admin123")
    [b for b in at.button if "Sign In to Store Operations" in b.label][0].click().run()
    assert not at.exception
    assert at.session_state["staff_user"]["username"] == "admin"
    assert at.session_state["active_page"] == "POS & Billing"

    # Test +, -, custom quantity selector + Add Stock confirmation dialog on first displayed product
    qty_input = [n for n in at.number_input if (n.key or "").startswith("qty_")][0]
    first_sku = qty_input.key.removeprefix("qty_")
    inc_btn = [b for b in at.button if b.key == f"inc_{first_sku}"][0]
    dec_btn = [b for b in at.button if b.key == f"dec_{first_sku}"][0]
    inc_btn.click().run()
    inc_btn = [b for b in at.button if b.key == f"inc_{first_sku}"][0]
    inc_btn.click().run()
    assert at.session_state[f"qty_{first_sku}"] == 3
    dec_btn = [b for b in at.button if b.key == f"dec_{first_sku}"][0]
    dec_btn.click().run()
    assert at.session_state[f"qty_{first_sku}"] == 2

    qty_input = [n for n in at.number_input if n.key == f"qty_{first_sku}"][0]
    qty_input.set_value(10).run()
    add_btn = [b for b in at.button if b.key == f"addstock_{first_sku}"][0]
    add_btn.click().run()
    assert not at.exception
    assert at.session_state["pending_stock_add"]["qty"] == 10

    confirm_btn = [b for b in at.button if b.key == "confirm_add_stock_btn"][0]
    confirm_btn.click().run()
    assert not at.exception
    assert at.session_state["pending_stock_add"] is None
    assert at.session_state[f"qty_{first_sku}"] == 1  # resets to 1 after confirmed addition

    # Test real-time 3-product barcode scan-to-bill (with custom count) & automatic stock deduction
    for code, qty in [("8901001", 2), ("8901003", 1), ("8901004", 1)]:
        scan_box = [t for t in at.text_input if t.label == "Instant Barcode Scan-to-Bill"][0]
        scan_qty = [n for n in at.number_input if n.label == "Count"][0]
        submit_btn = [b for b in at.button if b.label == "Add to Bill"][0]
        scan_box.set_value(code)
        scan_qty.set_value(qty)
        submit_btn.click().run()
        assert not at.exception
    assert at.session_state["pos_cart"]["ATT-001"] == 2
    assert len(at.session_state["pos_cart"]) == 3

    checkout_btn = [b for b in at.button if "Complete Bill" in b.label][0]
    checkout_btn.click().run()
    assert not at.exception
    assert at.session_state["pos_cart"] == {}
    assert len(at.session_state["last_checkout"]["items"]) == 3

    # Switch to AI Supervisor via pill navigation button and click Low Stock
    sup_nav = [b for b in at.button if b.label == "AI Supervisor"][0]
    sup_nav.click().run()
    assert not at.exception
    assert at.session_state["active_page"] == "AI Supervisor"

    btn = [b for b in at.button if "Low Stock" in b.label][0]
    btn.click().run()
    assert not at.exception
    assert at.session_state["active_page"] == "AI Supervisor"
    assert os.path.exists(db_file)
