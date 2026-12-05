# Supermart AI AGENT — Dual-Portal Multi-Agent Retail & Customer Shopping Platform

An end-to-end **Smart Supermarket Operations & Customer Shopping Assistant** built with **Streamlit**, **LangGraph**, **Groq (`ChatGroq`)**, **Pydantic**, **Plotly**, and **SQLite** (`supermarket.db`).

Both portals share a single live SQLite database so inventory, clearance deals, pickup orders, and sales stay synchronized in real time.

---

## Key Portals & Capabilities

### 1. Store Operations Portal (Back-Office)
- **POS & Billing:** Instant barcode/SKU scan-to-bill, live customer bill builder, automatic stock deduction, low-stock alerts, and **Pickup Orders (Click & Collect)** fulfillment (`Mark Ready`, `Complete Pickup`).
- **AI Supervisor Workforce (`supervisor.py`, `agents.py`, `team.py`):** Hub-and-spoke LangGraph `StateGraph(TeamState)` with `MemorySaver` checkpointer, `interrupt` human-in-the-loop approval, recursion guards, and 4 specialized agents:
  - **Inventory Agent:** Low-stock detection and reorder recommendations.
  - **Expiry Monitor:** Flags items expiring within 2 days and feeds Fresh Deals.
  - **Sales Analyst:** Daily revenue, top-selling/slow-moving SKUs, and peak-period breakdown.
  - **Procurement Agent:** Supplier checks and Purchase Order drafts (`pending_approval`).
- **Approvals:** Owner review queue to approve, reject, or receive Purchase Orders.
- **Inventory:** Live stock levels, expiry status, and controlled stock updates.
- **Analytics:** Interactive Plotly charts for revenue by category and time of day.
- **Activity Logs:** Full audit stream (`audit_log`) for POS bills, stock changes, PO approvals, and customer pickup orders.

### 2. Customer Storefront & AI Shopping Assistant (`customer_ui.py`, `customer_agent.py`)
- **Home:** Storefront overview, popular products, live Fresh Deals count, and cart indicator.
- **Products:** Live database catalog with search, category filter, price sorting, and stock status (excludes expired items).
- **AI Assistant:** LangGraph + Groq tool-calling shopping agent (with deterministic offline fallback) supporting 10 tools:
  - `search_products`, `check_stock`, `compare_products`, `recommend_substitutes`
  - `get_fresh_deals`, `build_recipe_basket` (meal & budget baskets), `manage_cart`, `calculate_cart_total`
  - `create_pickup_order` (requires explicit confirmation), `check_order_status`
- **Fresh Deals:** Approved clearance discounts (15%–25% off) on non-expired items expiring within 2 days.
- **Cart & Express Pickup Checkout:** Isolated per-customer carts, automatic Fresh Deal discounts, pre-filled account details, atomic stock reservation (`BEGIN IMMEDIATE`), and unique `PKP-` pickup token generation (`DEMO` simulated payment).
- **My Orders:** Track pickup status (`Awaiting Preparation` → `Ready for Pickup` → `Completed`) or cancel to release reserved stock.

---

## Separate Portal Authentication

Both portals have isolated login systems backed by PBKDF2-HMAC-SHA256 password hashing in SQLite (`staff_users` and `customers` tables):

- **Store Operations Login:**
  - `admin` / `admin123` (**Store Manager**)
  - `cashier` / `cashier123` (**Cashier**)
- **Customer Storefront Login:**
  - **Quick Demo Sign-In (Priya Sharma)** button, or Phone `9876543210` / Password `demo123`
  - **Create Account** tab to register a new shopper account

---

## Project Structure

```text
├── app.py                # Main Streamlit app, sidebar, separate auth, Store Operations UI
├── customer_ui.py        # Customer Storefront UI (Home, Products, AI Assistant, Deals, Orders, Cart)
├── customer_agent.py     # Customer AI Shopping Agent (LangGraph + 10 tools + offline fallback)
├── supervisor.py         # Back-office Supervisor router
├── agents.py             # Inventory, Expiry, Sales, and Procurement worker agents
├── team.py               # LangGraph hub-and-spoke TeamState workflow
├── tools.py              # Back-office agent tools
├── database.py           # SQLite persistence (SupermarketDB), auth, atomic POS & pickup transactions
├── schemas.py            # Pydantic models for products, POs, carts, pickup orders, audit logs
├── data/                 # CSV seed files (products, inventory, suppliers, sales)
├── assets/               # Supermart logos & icons
├── tests/
│   ├── test_supermarket.py  # Back-office multi-agent & POS tests
│   ├── test_ui.py           # Store Operations Streamlit AppTest
│   └── test_customer.py     # Customer Storefront, agent, auth & pickup lifecycle tests
├── requirements.txt
└── start.ps1
```

---

## Setup & Run Locally

1. **Create/activate virtual environment and install dependencies:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. **(Optional) Configure Groq API key** in `.env` for live LLM reasoning (the app also runs offline using its deterministic engine):
   ```env
   GROQ_API_KEY=your_groq_api_key_here
   ```

3. **Start the Streamlit server:**
   ```powershell
   .\.venv\Scripts\python.exe -m streamlit run app.py
   ```
   Open `http://localhost:8501` in your browser and use **Portal View** in the left sidebar to switch between **Store Operations** and **Customer Storefront**.

---

## Run Verification Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
