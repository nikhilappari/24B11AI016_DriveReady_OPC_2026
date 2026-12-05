from __future__ import annotations

import csv
import hashlib
import hmac
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from schemas import (
    ApprovedOffer,
    AuditLogEntry,
    CustomerCartItem,
    CustomerRecord,
    InventoryItem,
    PickupOrder,
    PickupOrderItem,
    PurchaseOrder,
    PurchaseOrderItem,
    SaleRecord,
    SupplierRecord,
)

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"
DEFAULT_DB_PATH = BASE_DIR / "supermarket.db"


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class SupermarketDB:
    """SQLite persistence layer for Smart Supermarket AI, seeded from data/*.csv."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH, data_dir: Path = DATA_DIR) -> None:
        self.db_path = Path(db_path)
        self.data_dir = data_dir
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_if_empty()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS suppliers (
                    supplier_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    contact_person TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    city TEXT NOT NULL,
                    category_focus TEXT NOT NULL,
                    cost_ratio REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS products (
                    sku TEXT PRIMARY KEY,
                    barcode TEXT NOT NULL DEFAULT '',
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    unit_price REAL NOT NULL,
                    supplier_id TEXT NOT NULL,
                    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
                );

                CREATE TABLE IF NOT EXISTS inventory (
                    sku TEXT PRIMARY KEY,
                    stock_qty INTEGER NOT NULL,
                    min_stock INTEGER NOT NULL,
                    suggested_order INTEGER NOT NULL,
                    expiry_date TEXT NOT NULL,
                    FOREIGN KEY (sku) REFERENCES products(sku) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS sales (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sale_date TEXT NOT NULL,
                    period TEXT NOT NULL,
                    sku TEXT NOT NULL,
                    qty_sold INTEGER NOT NULL,
                    revenue REAL NOT NULL,
                    FOREIGN KEY (sku) REFERENCES products(sku)
                );

                CREATE TABLE IF NOT EXISTS purchase_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    supplier_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    total_cost REAL NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    approved_at TEXT,
                    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
                );

                CREATE TABLE IF NOT EXISTS purchase_order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    po_id INTEGER NOT NULL,
                    sku TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    qty INTEGER NOT NULL,
                    unit_cost REAL NOT NULL,
                    line_total REAL NOT NULL,
                    FOREIGN KEY (po_id) REFERENCES purchase_orders(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS customers (
                    customer_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    phone TEXT NOT NULL DEFAULT '',
                    password_hash TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS staff_users (
                    username TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approved_offers (
                    sku TEXT PRIMARY KEY,
                    discount_pct REAL NOT NULL,
                    reason TEXT NOT NULL,
                    valid_until TEXT NOT NULL,
                    FOREIGN KEY (sku) REFERENCES products(sku) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS customer_carts (
                    cart_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL UNIQUE,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS cart_items (
                    cart_id TEXT NOT NULL,
                    sku TEXT NOT NULL,
                    qty INTEGER NOT NULL,
                    PRIMARY KEY (cart_id, sku),
                    FOREIGN KEY (cart_id) REFERENCES customer_carts(cart_id) ON DELETE CASCADE,
                    FOREIGN KEY (sku) REFERENCES products(sku) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS pickup_orders (
                    order_id TEXT PRIMARY KEY,
                    pickup_token TEXT NOT NULL UNIQUE,
                    customer_id TEXT NOT NULL,
                    customer_name TEXT NOT NULL,
                    customer_phone TEXT NOT NULL,
                    pickup_slot TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payment_status TEXT NOT NULL,
                    subtotal REAL NOT NULL,
                    discount_total REAL NOT NULL,
                    total_amount REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
                );

                CREATE TABLE IF NOT EXISTS pickup_order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id TEXT NOT NULL,
                    sku TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    qty INTEGER NOT NULL,
                    unit_price REAL NOT NULL,
                    discount_pct REAL NOT NULL,
                    final_unit_price REAL NOT NULL,
                    line_total REAL NOT NULL,
                    FOREIGN KEY (order_id) REFERENCES pickup_orders(order_id) ON DELETE CASCADE
                );
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(customers)").fetchall()}
            if "password_hash" not in cols:
                conn.execute("ALTER TABLE customers ADD COLUMN password_hash TEXT NOT NULL DEFAULT ''")
            self._seed_default_accounts(conn)

    @staticmethod
    def _hash_password(password: str, salt: str | None = None) -> str:
        s = salt or uuid.uuid4().hex[:16]
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), s.encode("utf-8"), 100_000).hex()
        return f"{s}${dk}"

    @staticmethod
    def _verify_password(password: str, stored_hash: str) -> bool:
        if "$" not in stored_hash:
            return False
        s, expected = stored_hash.split("$", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), s.encode("utf-8"), 100_000).hex()
        return hmac.compare_digest(dk, expected)

    def _seed_default_accounts(self, conn: sqlite3.Connection) -> None:
        now = _now_iso()
        if conn.execute("SELECT COUNT(*) FROM staff_users").fetchone()[0] == 0:
            for uname, fname, role, pwd in [
                ("admin", "Store Owner", "Store Manager", "admin123"),
                ("cashier", "POS Counter Cashier", "Cashier", "cashier123"),
            ]:
                conn.execute(
                    "INSERT INTO staff_users (username, full_name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                    (uname, fname, role, self._hash_password(pwd), now),
                )
        demo_cust = conn.execute("SELECT customer_id, password_hash FROM customers WHERE phone = '9876543210'").fetchone()
        if not demo_cust:
            demo_cid = "CUST-DEMO01"
            if conn.execute("SELECT 1 FROM customers WHERE customer_id = ?", (demo_cid,)).fetchone():
                demo_cid = "CUST-DEMO-PRIYA"
            conn.execute(
                "INSERT OR IGNORE INTO customers (customer_id, name, phone, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (demo_cid, "Priya Sharma", "9876543210", self._hash_password("demo123"), now),
            )
        elif not demo_cust["password_hash"]:
            conn.execute(
                "UPDATE customers SET password_hash = ? WHERE customer_id = ?",
                (self._hash_password("demo123"), demo_cust["customer_id"]),
            )

    def _seed_if_empty(self) -> None:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            count = conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0]
            if count > 0:
                return

            with open(self.data_dir / "suppliers.csv", newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO suppliers (supplier_id, name, contact_person, phone, city, category_focus, cost_ratio)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            row["supplier_id"],
                            row["name"],
                            row["contact_person"],
                            row["phone"],
                            row["city"],
                            row["category_focus"],
                            float(row["cost_ratio"]),
                        ),
                    )

            price_map: dict[str, float] = {}
            with open(self.data_dir / "products.csv", newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    price = float(row["unit_price"])
                    price_map[row["sku"]] = price
                    conn.execute(
                        """
                        INSERT INTO products (sku, barcode, name, category, unit, unit_price, supplier_id)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (row["sku"], row.get("barcode", ""), row["name"], row["category"], row["unit"], price, row["supplier_id"]),
                    )

            today = date.today()
            with open(self.data_dir / "inventory.csv", newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    exp = (today + timedelta(days=int(row["days_to_expiry"]))).isoformat()
                    conn.execute(
                        """
                        INSERT INTO inventory (sku, stock_qty, min_stock, suggested_order, expiry_date)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            row["sku"],
                            int(row["stock_qty"]),
                            int(row["min_stock"]),
                            int(row["suggested_order"]),
                            exp,
                        ),
                    )

            with open(self.data_dir / "sales.csv", newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    sdate = (today - timedelta(days=int(row["days_ago"]))).isoformat()
                    qty = int(row["qty_sold"])
                    sku = row["sku"]
                    rev = round(qty * price_map[sku], 2)
                    conn.execute(
                        "INSERT INTO sales (sale_date, period, sku, qty_sold, revenue) VALUES (?, ?, ?, ?, ?)",
                        (sdate, row["period"], sku, qty, rev),
                    )

            self._log(
                conn,
                "System",
                "SEED_SUPERMARKET",
                "Loaded supermarket catalog, inventory, suppliers, and sales from data/*.csv.",
            )

    def reset_demo_data(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                DELETE FROM pickup_order_items;
                DELETE FROM pickup_orders;
                DELETE FROM cart_items;
                DELETE FROM customer_carts;
                DELETE FROM approved_offers;
                DELETE FROM customers;
                DELETE FROM purchase_order_items;
                DELETE FROM purchase_orders;
                DELETE FROM sales;
                DELETE FROM inventory;
                DELETE FROM products;
                DELETE FROM suppliers;
                DELETE FROM audit_log;
                DELETE FROM sqlite_sequence;
                """
            )
        self._seed_if_empty()

    def _log(self, conn: sqlite3.Connection, actor: str, action: str, details: str) -> None:
        ts = _now_iso()
        conn.execute(
            "INSERT INTO audit_log (timestamp, actor, action, details) VALUES (?, ?, ?, ?)",
            (ts, actor, action, details),
        )
        log_file = LOGS_DIR / "supermarket_audit.log"
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {actor} | {action} | {details}\n")

    def get_stock(self, query: str = "", category: Optional[str] = None) -> list[InventoryItem]:
        sql = """
            SELECT p.sku, p.barcode, p.name, p.category, p.unit, p.unit_price, p.supplier_id,
                   s.name AS supplier_name,
                   i.stock_qty, i.min_stock, i.suggested_order, i.expiry_date
            FROM products p
            JOIN inventory i ON p.sku = i.sku
            JOIN suppliers s ON p.supplier_id = s.supplier_id
            WHERE 1=1
        """
        params: list[object] = []
        if query.strip():
            for tok in query.strip().split():
                sql += " AND (LOWER(p.sku) LIKE ? OR LOWER(p.barcode) LIKE ? OR LOWER(p.name) LIKE ? OR LOWER(p.category) LIKE ?)"
                like = f"%{tok.lower()}%"
                params.extend([like, like, like, like])
        if category and category != "All":
            sql += " AND LOWER(p.category) = ?"
            params.append(category.lower())
        sql += " ORDER BY p.category, p.name"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [InventoryItem(**dict(r)) for r in rows]

    def get_by_barcode_or_sku(self, code: str) -> Optional[InventoryItem]:
        """Look up a product by exact barcode or SKU."""
        key = code.strip().upper()
        if not key:
            return None
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT p.sku, p.barcode, p.name, p.category, p.unit, p.unit_price, p.supplier_id,
                       s.name AS supplier_name,
                       i.stock_qty, i.min_stock, i.suggested_order, i.expiry_date
                FROM products p
                JOIN inventory i ON p.sku = i.sku
                JOIN suppliers s ON p.supplier_id = s.supplier_id
                WHERE UPPER(p.barcode) = ? OR UPPER(p.sku) = ?
                """,
                (key, key),
            ).fetchone()
            return InventoryItem(**dict(row)) if row else None

    def get_low_stock_items(self) -> list[InventoryItem]:
        return [item for item in self.get_stock() if item.is_low_stock]

    def update_stock(
        self,
        sku: str,
        delta: int,
        actor: str = "Inventory Agent",
        reason: str = "",
        new_expiry_date: Optional[str] = None,
    ) -> InventoryItem:
        with self._connect() as conn:
            row = conn.execute("SELECT stock_qty FROM inventory WHERE UPPER(sku) = ?", (sku.upper(),)).fetchone()
            if not row:
                raise ValueError(f"Unknown SKU: {sku}")
            new_qty = int(row["stock_qty"]) + delta
            if new_qty < 0:
                raise ValueError(f"Cannot reduce stock of {sku} below 0 (current: {row['stock_qty']}, delta: {delta}).")
            if new_expiry_date:
                conn.execute(
                    "UPDATE inventory SET stock_qty = ?, expiry_date = ? WHERE UPPER(sku) = ?",
                    (new_qty, new_expiry_date, sku.upper()),
                )
            else:
                conn.execute("UPDATE inventory SET stock_qty = ? WHERE UPPER(sku) = ?", (new_qty, sku.upper()))
            exp_note = f" (Expiry → {new_expiry_date})" if new_expiry_date else ""
            self._log(
                conn,
                actor,
                "UPDATE_STOCK",
                f"Updated {sku.upper()} stock by {delta:+d} → {new_qty}{exp_note}. {reason}".strip(),
            )
        items = self.get_stock(query=sku)
        return items[0]

    def check_expiry(self, within_days: int = 2) -> list[dict[str, Any]]:
        today = date.today()
        cutoff = (today + timedelta(days=within_days)).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT p.sku, p.name, p.category, p.unit, i.stock_qty, i.expiry_date
                FROM products p
                JOIN inventory i ON p.sku = i.sku
                WHERE i.expiry_date <= ? AND i.stock_qty > 0
                ORDER BY i.expiry_date ASC, p.name
                """,
                (cutoff,),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for r in rows:
            exp_date = date.fromisoformat(r["expiry_date"])
            days_left = (exp_date - today).days
            if days_left < 0:
                urgency = "EXPIRED"
            elif days_left == 0:
                urgency = "Expires Today"
            elif days_left == 1:
                urgency = "Expires Tomorrow"
            else:
                urgency = f"Expires in {days_left} days"
            results.append(
                {
                    "sku": r["sku"],
                    "name": r["name"],
                    "category": r["category"],
                    "unit": r["unit"],
                    "stock_qty": r["stock_qty"],
                    "expiry_date": r["expiry_date"],
                    "days_left": days_left,
                    "urgency": urgency,
                }
            )
        return results

    def get_sales_data(self, days: int = 1) -> dict[str, Any]:
        today = date.today()
        start_date = (today - timedelta(days=max(0, days - 1))).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT s.id, s.sale_date, s.period, s.sku, p.name AS product_name, s.qty_sold, s.revenue
                FROM sales s
                JOIN products p ON s.sku = p.sku
                WHERE s.sale_date >= ?
                ORDER BY s.sale_date DESC, s.id DESC
                """,
                (start_date,),
            ).fetchall()

        records = [SaleRecord(**dict(r)) for r in rows]
        total_sales = round(sum(r.revenue for r in records), 2)
        total_units = sum(r.qty_sold for r in records)

        by_product: dict[str, dict[str, Any]] = {}
        by_period: dict[str, float] = {"Morning": 0.0, "Afternoon": 0.0, "Evening": 0.0}
        for r in records:
            entry = by_product.setdefault(
                r.sku,
                {"sku": r.sku, "product_name": r.product_name, "qty_sold": 0, "revenue": 0.0},
            )
            entry["qty_sold"] += r.qty_sold
            entry["revenue"] = round(entry["revenue"] + r.revenue, 2)
            by_period[r.period] = round(by_period.get(r.period, 0.0) + r.revenue, 2)

        ranked_qty = sorted(by_product.values(), key=lambda x: x["qty_sold"], reverse=True)
        best_selling = ranked_qty[0] if ranked_qty else None
        slow_moving = ranked_qty[-1] if ranked_qty else None
        highest_period = max(by_period.items(), key=lambda x: x[1])[0] if any(by_period.values()) else "N/A"

        return {
            "days": days,
            "total_sales": total_sales,
            "total_units": total_units,
            "best_selling": best_selling,
            "slow_moving": slow_moving,
            "highest_period": highest_period,
            "by_product": ranked_qty,
            "by_period": by_period,
        }

    def record_sale(self, sku: str, qty: int, period: str = "Evening", actor: str = "Real-Time POS") -> dict[str, Any]:
        if qty <= 0:
            raise ValueError("Sale quantity must be positive.")
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT p.sku, p.name, p.unit_price, i.stock_qty
                FROM products p
                JOIN inventory i ON p.sku = i.sku
                WHERE UPPER(p.sku) = ?
                """,
                (sku.upper(),),
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown SKU: {sku}")
            if int(row["stock_qty"]) < qty:
                raise ValueError(f"Insufficient stock for {row['name']} (available: {row['stock_qty']}, requested: {qty}).")
            revenue = round(qty * float(row["unit_price"]), 2)
            today_iso = date.today().isoformat()
            conn.execute("UPDATE inventory SET stock_qty = stock_qty - ? WHERE sku = ?", (qty, row["sku"]))
            conn.execute(
                "INSERT INTO sales (sale_date, period, sku, qty_sold, revenue) VALUES (?, ?, ?, ?, ?)",
                (today_iso, period, row["sku"], qty, revenue),
            )
            self._log(
                conn,
                actor,
                "POS_SALE",
                f"Sold {qty}x {row['name']} ({row['sku']}) in {period} for ₹{revenue:,.2f}.",
            )
        return {"sku": row["sku"], "name": row["name"], "qty": qty, "revenue": revenue, "period": period}

    def record_bill(
        self,
        items: list[dict[str, Any]],
        period: str = "Evening",
        actor: str = "Billing Counter POS",
    ) -> dict[str, Any]:
        """Atomically process a multi-item POS checkout, deduct stock, and flag low-stock items."""
        if not items:
            raise ValueError("Cart is empty.")
        today_iso = date.today().isoformat()
        total_amount = 0.0
        sold_lines: list[dict[str, Any]] = []
        newly_low: list[dict[str, Any]] = []

        with self._connect() as conn:
            for it in items:
                sku = str(it["sku"]).upper()
                qty = int(it["qty"])
                if qty <= 0:
                    raise ValueError(f"Quantity must be positive for {sku}.")
                row = conn.execute(
                    """
                    SELECT p.sku, p.name, p.unit_price, i.stock_qty, i.min_stock
                    FROM products p
                    JOIN inventory i ON p.sku = i.sku
                    WHERE UPPER(p.sku) = ?
                    """,
                    (sku,),
                ).fetchone()
                if not row:
                    raise ValueError(f"Unknown SKU: {sku}")
                avail = int(row["stock_qty"])
                if avail < qty:
                    raise ValueError(f"Insufficient stock for {row['name']} (available: {avail}, requested: {qty}).")

                new_qty = avail - qty
                rev = round(qty * float(row["unit_price"]), 2)
                total_amount = round(total_amount + rev, 2)

                conn.execute("UPDATE inventory SET stock_qty = ? WHERE sku = ?", (new_qty, row["sku"]))
                conn.execute(
                    "INSERT INTO sales (sale_date, period, sku, qty_sold, revenue) VALUES (?, ?, ?, ?, ?)",
                    (today_iso, period, row["sku"], qty, rev),
                )
                sold_lines.append({"sku": row["sku"], "name": row["name"], "qty": qty, "revenue": rev, "remaining": new_qty})
                if new_qty < int(row["min_stock"]):
                    newly_low.append({"sku": row["sku"], "name": row["name"], "remaining": new_qty, "min_stock": int(row["min_stock"])})

            summary = ", ".join(f"{l['qty']}x {l['sku']}" for l in sold_lines)
            self._log(conn, actor, "POS_BILL_CHECKOUT", f"Checked out bill ({summary}) — Total ₹{total_amount:,.2f}.")

        return {"total_amount": total_amount, "period": period, "items": sold_lines, "newly_low_stock": newly_low}

    def get_suppliers(self) -> list[SupplierRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM suppliers ORDER BY supplier_id").fetchall()
            return [SupplierRecord(**dict(r)) for r in rows]

    def create_purchase_order(
        self,
        items: Optional[list[dict[str, Any]]] = None,
        notes: str = "",
        actor: str = "Procurement Agent",
    ) -> list[PurchaseOrder]:
        with self._connect() as conn:
            sup_rows = conn.execute("SELECT * FROM suppliers").fetchall()
            sup_map = {r["supplier_id"]: dict(r) for r in sup_rows}

            grouped: dict[str, list[tuple[dict[str, Any], int]]] = {}
            if items is None:
                low_rows = conn.execute(
                    """
                    SELECT p.*, i.stock_qty, i.min_stock, i.suggested_order
                    FROM products p
                    JOIN inventory i ON p.sku = i.sku
                    WHERE i.stock_qty < i.min_stock
                    ORDER BY p.supplier_id, p.name
                    """
                ).fetchall()
                if not low_rows:
                    return []
                for r in low_rows:
                    d = dict(r)
                    grouped.setdefault(d["supplier_id"], []).append((d, int(d["suggested_order"])))
            else:
                if not items:
                    raise ValueError("Purchase order items cannot be empty.")
                for it in items:
                    sku = str(it["sku"]).upper()
                    qty = int(it["qty"])
                    if qty <= 0:
                        raise ValueError(f"Quantity must be > 0 for {sku}")
                    r = conn.execute("SELECT * FROM products WHERE UPPER(sku) = ?", (sku,)).fetchone()
                    if not r:
                        raise ValueError(f"Unknown SKU: {sku}")
                    d = dict(r)
                    grouped.setdefault(d["supplier_id"], []).append((d, qty))

            created: list[PurchaseOrder] = []
            created_at = _now_iso()
            for supplier_id, prod_list in grouped.items():
                ratio = float(sup_map[supplier_id]["cost_ratio"])
                total_cost = 0.0
                line_rows: list[tuple[str, str, str, int, float, float]] = []
                for prod, qty in prod_list:
                    unit_cost = round(float(prod["unit_price"]) * ratio, 2)
                    line_total = round(unit_cost * qty, 2)
                    total_cost += line_total
                    line_rows.append((prod["sku"], prod["name"], prod["unit"], qty, unit_cost, line_total))

                total_cost = round(total_cost, 2)
                cur = conn.execute(
                    """
                    INSERT INTO purchase_orders (supplier_id, status, total_cost, notes, created_at)
                    VALUES (?, 'pending_approval', ?, ?, ?)
                    """,
                    (supplier_id, total_cost, notes, created_at),
                )
                po_id = int(cur.lastrowid)
                for lr in line_rows:
                    conn.execute(
                        """
                        INSERT INTO purchase_order_items (po_id, sku, product_name, unit, qty, unit_cost, line_total)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (po_id, *lr),
                    )
                po = self._fetch_po(conn, po_id)
                created.append(po)
                self._log(
                    conn,
                    actor,
                    "DRAFT_PO",
                    f"Created PO #{po_id} to {po.supplier_name} ({len(po.items)} item(s), ₹{po.total_cost:,.2f}, pending owner approval).",
                )
            return created

    def _fetch_po(self, conn: sqlite3.Connection, po_id: int) -> PurchaseOrder:
        prow = conn.execute(
            """
            SELECT po.*, s.name AS supplier_name
            FROM purchase_orders po
            JOIN suppliers s ON po.supplier_id = s.supplier_id
            WHERE po.id = ?
            """,
            (po_id,),
        ).fetchone()
        if not prow:
            raise ValueError(f"Purchase Order #{po_id} not found.")
        irows = conn.execute("SELECT * FROM purchase_order_items WHERE po_id = ? ORDER BY id", (po_id,)).fetchall()
        data = dict(prow)
        data["items"] = [PurchaseOrderItem(**dict(r)) for r in irows]
        return PurchaseOrder(**data)

    def get_purchase_orders(self, status: Optional[str] = None) -> list[PurchaseOrder]:
        with self._connect() as conn:
            if status:
                rows = conn.execute("SELECT id FROM purchase_orders WHERE status = ? ORDER BY id DESC", (status,)).fetchall()
            else:
                rows = conn.execute("SELECT id FROM purchase_orders ORDER BY id DESC").fetchall()
            return [self._fetch_po(conn, r["id"]) for r in rows]

    def approve_purchase_order(self, po_id: int, actor: str = "Owner") -> PurchaseOrder:
        with self._connect() as conn:
            po = self._fetch_po(conn, po_id)
            if po.status != "pending_approval":
                raise ValueError(f"PO #{po_id} is '{po.status}', expected 'pending_approval'.")
            conn.execute(
                "UPDATE purchase_orders SET status = 'approved', approved_at = ? WHERE id = ?",
                (_now_iso(), po_id),
            )
            self._log(conn, actor, "APPROVE_PO", f"Owner approved PO #{po_id} ({po.supplier_name}, ₹{po.total_cost:,.2f}).")
            return self._fetch_po(conn, po_id)

    def reject_purchase_order(self, po_id: int, reason: str = "", actor: str = "Owner") -> PurchaseOrder:
        with self._connect() as conn:
            po = self._fetch_po(conn, po_id)
            if po.status != "pending_approval":
                raise ValueError(f"PO #{po_id} is already '{po.status}'.")
            conn.execute("UPDATE purchase_orders SET status = 'rejected' WHERE id = ?", (po_id,))
            self._log(conn, actor, "REJECT_PO", f"Owner declined PO #{po_id}. {reason}".strip())
            return self._fetch_po(conn, po_id)

    def receive_purchase_order(
        self,
        po_id: int,
        actor: str = "Owner",
        expiry_updates: Optional[dict[str, str]] = None,
    ) -> PurchaseOrder:
        with self._connect() as conn:
            po = self._fetch_po(conn, po_id)
            if po.status != "approved":
                raise ValueError(f"PO #{po_id} must be 'approved' before receiving goods.")
            for it in po.items:
                new_exp = (expiry_updates or {}).get(it.sku)
                if new_exp:
                    conn.execute(
                        "UPDATE inventory SET stock_qty = stock_qty + ?, expiry_date = ? WHERE sku = ?",
                        (it.qty, new_exp, it.sku),
                    )
                else:
                    conn.execute("UPDATE inventory SET stock_qty = stock_qty + ? WHERE sku = ?", (it.qty, it.sku))
            conn.execute("UPDATE purchase_orders SET status = 'received' WHERE id = ?", (po_id,))
            self._log(conn, actor, "RECEIVE_PO", f"Received goods for PO #{po_id}; stock & expiry updated.")
            return self._fetch_po(conn, po_id)

    def get_audit_log(self, limit: int = 100) -> list[AuditLogEntry]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [AuditLogEntry(**dict(r)) for r in rows]

    def get_dashboard_metrics(self) -> dict[str, Any]:
        today_iso = date.today().isoformat()
        cutoff = (date.today() + timedelta(days=2)).isoformat()
        with self._connect() as conn:
            total_skus, low_stock_count, expiring_count = conn.execute(
                """
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN stock_qty < min_stock THEN 1 ELSE 0 END),
                    SUM(CASE WHEN expiry_date <= ? AND stock_qty > 0 THEN 1 ELSE 0 END)
                FROM inventory
                """,
                (cutoff,),
            ).fetchone()
            today_sales = conn.execute(
                "SELECT COALESCE(SUM(revenue), 0) FROM sales WHERE sale_date = ?",
                (today_iso,),
            ).fetchone()[0]
            pending_pos = conn.execute(
                "SELECT COUNT(*) FROM purchase_orders WHERE status = 'pending_approval'"
            ).fetchone()[0]
        return {
            "total_skus": int(total_skus or 0),
            "low_stock_count": int(low_stock_count or 0),
            "expiring_count": int(expiring_count or 0),
            "today_sales": round(float(today_sales or 0.0), 2),
            "pending_pos": int(pending_pos or 0),
        }

    # --- Customer Storefront, Fresh Deals, Cart & Pickup Orders ---

    def ensure_customer(self, customer_id: str, name: str = "Guest Shopper", phone: str = "") -> CustomerRecord:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
            if row:
                return CustomerRecord(**dict(row))
            now = _now_iso()
            conn.execute(
                "INSERT INTO customers (customer_id, name, phone, created_at) VALUES (?, ?, ?, ?)",
                (customer_id, name, phone, now),
            )
            return CustomerRecord(customer_id=customer_id, name=name, phone=phone, created_at=now)

    def get_fresh_deals(self) -> list[dict[str, Any]]:
        """Return approved clearance deals for non-expired products expiring within 2 days."""
        today_iso = date.today().isoformat()
        expiring = self.check_expiry(within_days=2)
        deals: list[dict[str, Any]] = []
        with self._connect() as conn:
            conn.execute("DELETE FROM approved_offers WHERE valid_until < ?", (today_iso,))
            for e in expiring:
                if e["days_left"] < 0 or e["stock_qty"] <= 0:
                    continue
                discount_pct = 25.0 if e["days_left"] == 0 else (20.0 if e["days_left"] == 1 else 15.0)
                prod = conn.execute(
                    "SELECT sku, barcode, name, category, unit, unit_price FROM products WHERE sku = ?",
                    (e["sku"],),
                ).fetchone()
                if not prod:
                    continue
                orig_price = float(prod["unit_price"])
                final_price = round(orig_price * (1.0 - discount_pct / 100.0), 2)
                conn.execute(
                    """
                    INSERT INTO approved_offers (sku, discount_pct, reason, valid_until)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(sku) DO UPDATE SET
                        discount_pct = excluded.discount_pct,
                        reason = excluded.reason,
                        valid_until = excluded.valid_until
                    """,
                    (e["sku"], discount_pct, e["urgency"], e["expiry_date"]),
                )
                deals.append(
                    {
                        "sku": prod["sku"],
                        "barcode": prod["barcode"],
                        "name": prod["name"],
                        "category": prod["category"],
                        "unit": prod["unit"],
                        "expiry_date": e["expiry_date"],
                        "urgency": e["urgency"],
                        "current_price": orig_price,
                        "discount_pct": discount_pct,
                        "final_price": final_price,
                        "available_qty": e["stock_qty"],
                    }
                )
        return deals

    def _offer_map(self, conn: sqlite3.Connection) -> dict[str, float]:
        today_iso = date.today().isoformat()
        rows = conn.execute(
            "SELECT sku, discount_pct FROM approved_offers WHERE valid_until >= ?",
            (today_iso,),
        ).fetchall()
        return {r["sku"]: float(r["discount_pct"]) for r in rows}

    def _get_or_create_cart_id(self, conn: sqlite3.Connection, customer_id: str) -> str:
        row = conn.execute("SELECT customer_id FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
        if not row:
            conn.execute(
                "INSERT INTO customers (customer_id, name, phone, created_at) VALUES (?, 'Guest Shopper', '', ?)",
                (customer_id, _now_iso()),
            )
        crow = conn.execute("SELECT cart_id FROM customer_carts WHERE customer_id = ?", (customer_id,)).fetchone()
        if crow:
            return str(crow["cart_id"])
        cart_id = f"CART-{uuid.uuid4().hex[:8].upper()}"
        conn.execute(
            "INSERT INTO customer_carts (cart_id, customer_id, updated_at) VALUES (?, ?, ?)",
            (cart_id, customer_id, _now_iso()),
        )
        return cart_id

    def get_customer_cart(self, customer_id: str) -> dict[str, Any]:
        self.get_fresh_deals()
        with self._connect() as conn:
            cart_id = self._get_or_create_cart_id(conn, customer_id)
            offers = self._offer_map(conn)
            rows = conn.execute(
                """
                SELECT ci.sku, ci.qty, p.barcode, p.name, p.category, p.unit, p.unit_price, i.stock_qty
                FROM cart_items ci
                JOIN products p ON ci.sku = p.sku
                JOIN inventory i ON ci.sku = i.sku
                WHERE ci.cart_id = ?
                ORDER BY p.name
                """,
                (cart_id,),
            ).fetchall()

        items: list[CustomerCartItem] = []
        subtotal = 0.0
        final_total = 0.0
        for r in rows:
            disc = offers.get(r["sku"], 0.0)
            unit_p = float(r["unit_price"])
            final_u = round(unit_p * (1.0 - disc / 100.0), 2)
            qty = int(r["qty"])
            line_sub = round(unit_p * qty, 2)
            line_fin = round(final_u * qty, 2)
            subtotal = round(subtotal + line_sub, 2)
            final_total = round(final_total + line_fin, 2)
            items.append(
                CustomerCartItem(
                    sku=r["sku"],
                    barcode=r["barcode"],
                    product_name=r["name"],
                    category=r["category"],
                    unit=r["unit"],
                    qty=qty,
                    unit_price=unit_p,
                    discount_pct=disc,
                    final_unit_price=final_u,
                    line_total=line_fin,
                    available_stock=int(r["stock_qty"]),
                )
            )
        return {
            "customer_id": customer_id,
            "items": items,
            "item_count": sum(i.qty for i in items),
            "subtotal": subtotal,
            "discount_total": round(subtotal - final_total, 2),
            "total_amount": final_total,
        }

    def manage_customer_cart(
        self,
        customer_id: str,
        action: str,
        sku_or_name: str = "",
        qty: int = 1,
    ) -> dict[str, Any]:
        act = action.strip().lower()
        if act == "view":
            return self.get_customer_cart(customer_id)
        if act == "clear":
            with self._connect() as conn:
                cart_id = self._get_or_create_cart_id(conn, customer_id)
                conn.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_id,))
            return self.get_customer_cart(customer_id)

        prod = self.get_by_barcode_or_sku(sku_or_name)
        if not prod:
            matches = self.get_stock(query=sku_or_name)
            prod = matches[0] if matches else None
        if not prod:
            raise ValueError(f"Product '{sku_or_name}' not found.")

        today_iso = date.today().isoformat()
        if prod.expiry_date < today_iso:
            raise ValueError(f"{prod.name} is expired and cannot be added to cart.")

        with self._connect() as conn:
            cart_id = self._get_or_create_cart_id(conn, customer_id)
            if act == "remove":
                conn.execute("DELETE FROM cart_items WHERE cart_id = ? AND sku = ?", (cart_id, prod.sku))
            elif act in {"add", "update"}:
                if qty <= 0:
                    conn.execute("DELETE FROM cart_items WHERE cart_id = ? AND sku = ?", (cart_id, prod.sku))
                else:
                    existing = conn.execute(
                        "SELECT qty FROM cart_items WHERE cart_id = ? AND sku = ?",
                        (cart_id, prod.sku),
                    ).fetchone()
                    target_qty = (int(existing["qty"]) + qty) if (act == "add" and existing) else qty
                    if target_qty > prod.stock_qty:
                        raise ValueError(
                            f"Insufficient stock for {prod.name} (available: {prod.stock_qty}, requested: {target_qty})."
                        )
                    conn.execute(
                        """
                        INSERT INTO cart_items (cart_id, sku, qty) VALUES (?, ?, ?)
                        ON CONFLICT(cart_id, sku) DO UPDATE SET qty = excluded.qty
                        """,
                        (cart_id, prod.sku, target_qty),
                    )
            else:
                raise ValueError(f"Unsupported cart action: {action}")
            conn.execute("UPDATE customer_carts SET updated_at = ? WHERE cart_id = ?", (_now_iso(), cart_id))
        return self.get_customer_cart(customer_id)

    def create_pickup_order(
        self,
        customer_id: str,
        customer_name: str,
        customer_phone: str,
        pickup_slot: str = "6:00 PM - 7:00 PM",
        payment_mode: str = "DEMO_PAY_AT_COUNTER",
    ) -> PickupOrder:
        """Atomically validate cart stock, reserve inventory, and create a pickup order."""
        if not customer_name.strip() or not customer_phone.strip():
            raise ValueError("Customer name and phone number are required for pickup orders.")

        self.get_fresh_deals()
        today_iso = date.today().isoformat()
        now = _now_iso()

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            self._get_or_create_cart_id(conn, customer_id)
            conn.execute(
                "UPDATE customers SET name = ?, phone = ? WHERE customer_id = ?",
                (customer_name.strip(), customer_phone.strip(), customer_id),
            )
            crow = conn.execute("SELECT cart_id FROM customer_carts WHERE customer_id = ?", (customer_id,)).fetchone()
            cart_id = str(crow["cart_id"])

            rows = conn.execute(
                """
                SELECT ci.sku, ci.qty, p.name, p.unit, p.unit_price, i.stock_qty, i.expiry_date
                FROM cart_items ci
                JOIN products p ON ci.sku = p.sku
                JOIN inventory i ON ci.sku = i.sku
                WHERE ci.cart_id = ?
                """,
                (cart_id,),
            ).fetchall()
            if not rows:
                raise ValueError("Your shopping cart is empty.")

            offers = self._offer_map(conn)
            subtotal = 0.0
            total_amount = 0.0
            order_lines: list[tuple[str, str, str, int, float, float, float, float]] = []

            for r in rows:
                avail = int(r["stock_qty"])
                qty = int(r["qty"])
                if r["expiry_date"] < today_iso:
                    raise ValueError(f"{r['name']} has expired and cannot be ordered.")
                if avail < qty:
                    raise ValueError(f"Insufficient stock for {r['name']} (available: {avail}, requested: {qty}).")

                disc = offers.get(r["sku"], 0.0)
                unit_p = float(r["unit_price"])
                final_u = round(unit_p * (1.0 - disc / 100.0), 2)
                line_sub = round(unit_p * qty, 2)
                line_tot = round(final_u * qty, 2)
                subtotal = round(subtotal + line_sub, 2)
                total_amount = round(total_amount + line_tot, 2)
                order_lines.append((r["sku"], r["name"], r["unit"], qty, unit_p, disc, final_u, line_tot))

            # Reserve stock atomically
            for sku, _, _, qty, *_ in order_lines:
                conn.execute("UPDATE inventory SET stock_qty = stock_qty - ? WHERE sku = ?", (qty, sku))

            order_id = f"ORD-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
            pickup_token = f"PKP-{uuid.uuid4().hex[:4].upper()}"
            discount_total = round(subtotal - total_amount, 2)

            conn.execute(
                """
                INSERT INTO pickup_orders (
                    order_id, pickup_token, customer_id, customer_name, customer_phone,
                    pickup_slot, status, payment_status, subtotal, discount_total, total_amount,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'Awaiting Preparation', ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    pickup_token,
                    customer_id,
                    customer_name.strip(),
                    customer_phone.strip(),
                    pickup_slot,
                    payment_mode,
                    subtotal,
                    discount_total,
                    total_amount,
                    now,
                    now,
                ),
            )
            for ol in order_lines:
                conn.execute(
                    """
                    INSERT INTO pickup_order_items (
                        order_id, sku, product_name, unit, qty, unit_price,
                        discount_pct, final_unit_price, line_total
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (order_id, *ol),
                )

            conn.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_id,))
            self._log(
                conn,
                f"Customer:{customer_name.strip()}",
                "CUSTOMER_PICKUP_ORDER",
                f"Placed pickup order {order_id} (Token: {pickup_token}, {len(order_lines)} item(s), ₹{total_amount:,.2f}, stock reserved).",
            )
            return self._fetch_pickup_order(conn, order_id)

    def _fetch_pickup_order(self, conn: sqlite3.Connection, order_id: str) -> PickupOrder:
        orow = conn.execute("SELECT * FROM pickup_orders WHERE order_id = ?", (order_id,)).fetchone()
        if not orow:
            raise ValueError(f"Order '{order_id}' not found.")
        irows = conn.execute("SELECT * FROM pickup_order_items WHERE order_id = ? ORDER BY id", (order_id,)).fetchall()
        data = dict(orow)
        data["items"] = [PickupOrderItem(**dict(r)) for r in irows]
        return PickupOrder(**data)

    def get_customer_orders(
        self,
        customer_id: Optional[str] = None,
        token_or_id: Optional[str] = None,
    ) -> list[PickupOrder]:
        with self._connect() as conn:
            sql = "SELECT order_id FROM pickup_orders WHERE 1=1"
            params: list[object] = []
            if customer_id is not None:
                sql += " AND customer_id = ?"
                params.append(customer_id)
            if token_or_id and token_or_id.strip():
                key = token_or_id.strip().upper()
                sql += " AND (UPPER(order_id) = ? OR UPPER(pickup_token) = ?)"
                params.extend([key, key])
            sql += " ORDER BY created_at DESC"
            rows = conn.execute(sql, params).fetchall()
            return [self._fetch_pickup_order(conn, r["order_id"]) for r in rows]

    def update_pickup_order_status(
        self,
        order_id: str,
        new_status: str,
        period: str = "Evening",
        actor: str = "Store Staff",
    ) -> PickupOrder:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            order = self._fetch_pickup_order(conn, order_id)
            if order.status in {"Completed", "Cancelled"}:
                raise ValueError(f"Order {order_id} is already '{order.status}'.")

            now = _now_iso()
            if new_status == "Cancelled":
                for it in order.items:
                    conn.execute("UPDATE inventory SET stock_qty = stock_qty + ? WHERE sku = ?", (it.qty, it.sku))
                conn.execute(
                    "UPDATE pickup_orders SET status = 'Cancelled', payment_status = 'DEMO_REFUNDED', updated_at = ? WHERE order_id = ?",
                    (now, order_id),
                )
                self._log(conn, actor, "CANCEL_PICKUP_ORDER", f"Cancelled {order_id}; reserved stock restored.")
            elif new_status == "Completed":
                today_iso = date.today().isoformat()
                for it in order.items:
                    conn.execute(
                        "INSERT INTO sales (sale_date, period, sku, qty_sold, revenue) VALUES (?, ?, ?, ?, ?)",
                        (today_iso, period, it.sku, it.qty, it.line_total),
                    )
                conn.execute(
                    "UPDATE pickup_orders SET status = 'Completed', payment_status = 'DEMO_PAID (Simulated)', updated_at = ? WHERE order_id = ?",
                    (now, order_id),
                )
                self._log(conn, actor, "COMPLETE_PICKUP_ORDER", f"Completed pickup order {order_id} (Token: {order.pickup_token}) for ₹{order.total_amount:,.2f}.")
            elif new_status == "Ready for Pickup":
                conn.execute(
                    "UPDATE pickup_orders SET status = 'Ready for Pickup', updated_at = ? WHERE order_id = ?",
                    (now, order_id),
                )
                self._log(conn, actor, "READY_PICKUP_ORDER", f"Order {order_id} marked Ready for Pickup.")
            else:
                raise ValueError(f"Unsupported pickup order status: {new_status}")

            return self._fetch_pickup_order(conn, order_id)

    def authenticate_staff(self, username: str, password: str) -> Optional[dict[str, str]]:
        uname = username.strip().lower()
        if not uname or not password:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT username, full_name, role, password_hash FROM staff_users WHERE LOWER(username) = ?",
                (uname,),
            ).fetchone()
        if not row or not self._verify_password(password, row["password_hash"]):
            return None
        return {"username": row["username"], "full_name": row["full_name"], "role": row["role"]}

    def register_customer(self, name: str, phone: str, password: str) -> dict[str, str]:
        clean_name = name.strip()
        clean_phone = phone.strip()
        if not clean_name:
            raise ValueError("Full name is required.")
        if not clean_phone or len(clean_phone) < 6:
            raise ValueError("Valid phone number is required.")
        if len(password) < 4:
            raise ValueError("Password must be at least 4 characters.")
        with self._connect() as conn:
            existing = conn.execute("SELECT customer_id FROM customers WHERE phone = ?", (clean_phone,)).fetchone()
            if existing:
                raise ValueError("An account with this phone number already exists. Please sign in.")
            cid = f"CUST-{uuid.uuid4().hex[:8].upper()}"
            conn.execute(
                "INSERT INTO customers (customer_id, name, phone, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (cid, clean_name, clean_phone, self._hash_password(password), _now_iso()),
            )
            self._log(conn, "Customer Portal", "CUSTOMER_REGISTER", f"Registered customer {cid} ({clean_name}).")
        return {"customer_id": cid, "name": clean_name, "phone": clean_phone}

    def authenticate_customer(self, phone: str, password: str) -> Optional[dict[str, str]]:
        clean_phone = phone.strip()
        if not clean_phone or not password:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT customer_id, name, phone, password_hash FROM customers WHERE phone = ?",
                (clean_phone,),
            ).fetchone()
        if not row or not row["password_hash"] or not self._verify_password(password, row["password_hash"]):
            return None
        return {"customer_id": row["customer_id"], "name": row["name"], "phone": row["phone"]}
