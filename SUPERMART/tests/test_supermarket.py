from __future__ import annotations

from langgraph.types import Command

from database import SupermarketDB
from team import build_supermarket_team, run_supermarket_request


def test_day8_01_supervisor_routing(tmp_path) -> None:
    db = SupermarketDB(tmp_path / "sm1.db")
    res = run_supermarket_request("Check which products are running low.", db, thread_id="t1")
    assert "inventory" in res["done"]
    assert res["inventory_data"]["low_stock_count"] >= 4


def test_day8_02_low_stock_detection(tmp_path) -> None:
    db = SupermarketDB(tmp_path / "sm2.db")
    res = run_supermarket_request("Show low stock items", db, thread_id="t2")
    low_skus = {it["sku"] for it in res["inventory_data"]["low_stock_items"]}
    assert "ATT-001" in low_skus  # Aashirvaad Atta (5 < 15)
    assert "RIC-002" in low_skus  # Rice Bags (8 < 20)


def test_day8_03_expiry_monitoring(tmp_path) -> None:
    db = SupermarketDB(tmp_path / "sm3.db")
    res = run_supermarket_request("Check products expiring tomorrow.", db, thread_id="t3")
    assert "expiry" in res["done"]
    exp_skus = {it["sku"] for it in res["expiry_data"]}
    assert "MLK-003" in exp_skus  # Heritage Milk expires tomorrow


def test_day8_04_sales_analysis(tmp_path) -> None:
    db = SupermarketDB(tmp_path / "sm4.db")
    res = run_supermarket_request("Show me today's sales performance.", db, thread_id="t4")
    assert "sales" in res["done"]
    assert res["sales_data"]["best_selling"]["sku"] == "MLK-003"
    assert res["sales_data"]["slow_moving"]["sku"] == "CRN-006"
    assert res["sales_data"]["highest_period"] == "Evening"


def test_day8_05_and_06_procurement_and_owner_interrupt(tmp_path) -> None:
    db = SupermarketDB(tmp_path / "sm5.db")
    team = build_supermarket_team(db, use_interrupt=True)
    config = {"configurable": {"thread_id": "t5-interrupt"}, "recursion_limit": 15}

    # Invoking procurement hits owner_approval interrupt
    interrupted = team.invoke(
        {"message": "Prepare a purchase order for low-stock products.", "done": [], "trace": [], "steps_taken": 0},
        config=config,
    )
    assert "__interrupt__" in interrupted
    assert len(db.get_purchase_orders(status="pending_approval")) >= 1

    # Resume with Owner Approval = True
    resumed = team.invoke(Command(resume=True), config=config)
    assert resumed["approved"] is True
    assert len(db.get_purchase_orders(status="approved")) >= 1


def test_day8_07_recursion_guard_and_realtime_pos(tmp_path) -> None:
    db = SupermarketDB(tmp_path / "sm7.db")
    before_sales = db.get_sales_data(days=1)["total_sales"]
    db.record_sale("ATT-001", qty=2, period="Evening")
    after_sales = db.get_sales_data(days=1)["total_sales"]
    assert after_sales > before_sales

    res = run_supermarket_request("Run full daily supermarket briefing across all agents.", db, thread_id="t7")
    assert res["done"] == ["inventory", "expiry", "sales"]
    assert res["steps_taken"] <= 8
