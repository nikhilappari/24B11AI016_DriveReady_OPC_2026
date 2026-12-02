# Day-8: AI Workforce with a Supervisor 🛒🤖

**Course:** AI Agents Workshop (Level 3: Multi-Agent Systems)  
**Session:** Day 8 (Session 3 of 3) · Offline Lab  
**Student:** MOHAN VENKATA NIKHIL APPARI  
**Roll Number:** 24B11AI016   
**Custom Business Project:** **Smart Supermarket – AI-Powered Business Operations System**  
**Model Provider:** Groq (`openai/gpt-oss-120b`) / Google Gemini (`gemini-2.5-flash`)  
**Frameworks:** LangGraph (`StateGraph`, `START`, `END`, `interrupt`, `Command`, `GraphRecursionError`), SQLite, Pydantic, Streamlit

---

## 📌 Executive Summary

Day 8 focuses on building a **Supervisor-Managed AI Workforce** for supermarket management.

Instead of using one chatbot for every task, the system contains multiple specialized AI agents. Each agent has a specific responsibility, and a central Supervisor decides which agent should handle each request.

The system aims to reduce manual work, prevent stock shortages, monitor product expiry dates, and help supermarket owners make better business decisions.

### Main Features

1. **Inventory Management:** Monitors available stock and identifies products that need restocking.
2. **Expiry Monitoring:** Identifies products approaching their expiry dates and alerts supermarket owners.
3. **Sales Analysis:** Analyzes sales records to identify best-selling and slow-moving products.
4. **Procurement Management:** Suggests purchase quantities and prepares supplier purchase orders.
5. **Supervisor Agent:** Understands requests and assigns tasks to the appropriate specialized agent.
6. **Human Approval:** Requires owner approval before confirming purchase orders or other important business actions.

---

## 🃏 Task 1: Role Cards – Supermarket AI Workforce

| Role Card | Inventory Agent | Expiry Agent | Sales Agent | Procurement Agent |
|---|---|---|---|---|
| **Job** | Monitor product stock | Monitor product expiry | Analyze sales | Manage restocking |
| **Tools** | `get_stock`, `update_stock` | `check_expiry` | `get_sales_data` | `get_suppliers`, `create_purchase_order` |
| **Reads** | Product database | Expiry records | Sales database | Inventory and supplier data |
| **Writes** | Stock alerts | Expiry alerts | Sales reports | Purchase orders |
| **Needs Approval?** | No | No | No | Yes, before placing orders |
| **Never** | Invent stock quantities | Ignore expired products | Invent sales figures | Place unauthorized orders |

### 1. Inventory Agent 📦

Responsibilities:
- Check available product quantities.
- Identify products with low stock.
- Compare current stock against minimum stock levels.
- Recommend restocking quantities.
- Notify the owner about stock shortages.

**Example:**

Aashirvaad Atta:
- Available Stock: 5 packets
- Minimum Required Stock: 15 packets
- Suggested Purchase: 30 packets

The agent identifies the shortage and sends a notification to the owner.

### 2. Expiry Monitoring Agent ⏳

Responsibilities:
- Monitor product expiry dates.
- Identify products expiring within the next 2 days.
- Generate expiry alerts.
- Help staff prioritize products nearing expiry.

**Example:**

Milk Packets:
- Available Quantity: 20
- Expiry: Tomorrow

The agent immediately alerts the supermarket owner to take appropriate action.

### 3. Sales Analysis Agent 📊

Responsibilities:
- Analyze daily and monthly sales.
- Identify best-selling products.
- Identify slow-moving products.
- Compare sales performance.
- Generate business insights.

**Example:**

The agent analyzes the sales database and identifies:
- Best-selling product: Milk
- Slow-moving product: Cornflakes
- Highest sales period: Evening

It provides these insights to help the owner make better decisions.

### 4. Procurement Agent 🚚

Responsibilities:
- Identify products that need restocking.
- Check available suppliers.
- Compare supplier prices.
- Calculate suggested purchase quantities.
- Generate purchase orders.

**Important:** The procurement agent cannot place an order without supermarket owner approval.

---

## 📜 Task 2: Shared-State Contract (`TeamState`)

All agents communicate through a common state.

Example:

```python
class TeamState(TypedDict, total=False):
    message: str
    reply: str
    inventory_data: dict
    expiry_data: list
    sales_data: dict
    supplier_data: list
    purchase_order: dict
    approved: bool
    report: str
    done: list
    next: str
```

| State Key | Written By | Read By |
|---|---|---|
| `message` | App | Supervisor |
| `reply` | Agents | App |
| `inventory_data` | Inventory Agent | Supervisor, Procurement |
| `expiry_data` | Expiry Agent | Supervisor |
| `sales_data` | Sales Agent | Supervisor |
| `supplier_data` | Procurement Agent | Supervisor |
| `purchase_order` | Procurement Agent | Owner Approval |
| `approved` | Owner Approval | Procurement |
| `report` | Sales Agent | App |
| `done` | Each Agent | Supervisor |
| `next` | Supervisor | Routing Edge |

---

## 🏗️ Task 3: Supervisor Hub-and-Spoke Architecture

The Supervisor acts as the central decision-maker.

```text
                     +---------+
                     |  START  |
                     +----+----+
                          |
                          v
                  +---------------+
                  |  SUPERVISOR   |
                  +-------+-------+
                          |
             +------------+------------+
             |            |            |
             v            v            v
       +-----------+ +----------+ +----------+
       | INVENTORY | |  EXPIRY  | |  SALES   |
       |   AGENT   | |  AGENT   | |  AGENT   |
       +-----+-----+ +-----+----+ +-----+----+
             |             |            |
             +-------------+------------+
                           |
                           v
                     SUPERVISOR
                           |
                           v
                   +---------------+
                   |  PROCUREMENT  |
                   |     AGENT     |
                   +-------+-------+
                           |
                           v
                   +---------------+
                   | OWNER APPROVAL|
                   |   (Interrupt) |
                   +-------+-------+
                           |
                     +-----+-----+
                     |           |
                    YES          NO
                     |           |
                     v           v
                CREATE PO     DECLINE
                     |           |
                     +-----+-----+
                           |
                           v
                       SUPERVISOR
                           |
                           v
                          END
```

### How the Supervisor Works

1. Receives a request from the supermarket owner.
2. Understands the request.
3. Selects the appropriate specialized agent.
4. Collects the agent's output.
5. Decides whether another agent needs to be involved.
6. Returns the final result to the owner.

---

## 💥 Task 4: Real-World Business Scenarios

### Scenario 1: Low Stock Detection

**Owner:** "Check which products are running low."

**Workflow:**

Supervisor → Inventory Agent → Database → Supervisor → Owner

**Output:**

```text
LOW STOCK ALERT!

1. Aashirvaad Atta
   Current Stock: 5
   Minimum Stock: 15
   Suggested Order: 30

2. Rice Bags
   Current Stock: 8
   Minimum Stock: 20
   Suggested Order: 25

Action: Restocking Recommended.
```

### Scenario 2: Product Expiry Alert

**Owner:** "Check products expiring tomorrow."

**Workflow:**

Supervisor → Expiry Agent → Database → Supervisor → Owner

**Output:**

```text
EXPIRY ALERT!

Product: Milk
Quantity: 20 Packets
Expiry: Tomorrow

Action Required:
Prioritize checking these products.
```

### Scenario 3: Sales Analysis

**Owner:** "Show me today's sales performance."

**Workflow:**

Supervisor → Sales Agent → Sales Database → Supervisor → Owner

**Output:**

```text
DAILY SALES REPORT

Total Sales: ₹15,000

Best Selling Product: Milk
Slow Moving Product: Cornflakes

Business Insight:
Milk has generated the highest sales
among today's recorded products.
```

### Scenario 4: Automatic Restocking Recommendation

**Owner:** "Prepare a purchase order for low-stock products."

**Workflow:**

Supervisor → Inventory Agent → Procurement Agent → Owner Approval

The procurement agent:
1. Checks low-stock products.
2. Identifies suitable suppliers.
3. Calculates purchase quantities.
4. Generates a purchase order.
5. Requests owner approval.

Only after approval can the system proceed with the purchase-order action.

---

## 🧪 Task 5: Multi-Agent Verification

| Test ID | Scenario | Expected Behavior | Result |
|---|---|---|---|
| DAY8-01 | Supervisor Routing | Correct agent selection | Pending |
| DAY8-02 | Low Stock Detection | Generate stock alerts | Pending |
| DAY8-03 | Expiry Monitoring | Identify products nearing expiry | Pending |
| DAY8-04 | Sales Analysis | Generate sales insights | Pending |
| DAY8-05 | Purchase Order | Generate restocking order | Pending |
| DAY8-06 | Owner Approval | Approve or reject purchase order | Pending |
| DAY8-07 | Error Handling | Prevent infinite agent loops | Pending |

---

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core programming language |
| LangGraph | Multi-agent workflow orchestration |
| Groq / Gemini | LLM and agent reasoning |
| Pydantic | Structured data validation |
| SQLite | Product, inventory, sales and supplier database |
| Streamlit | Supermarket management dashboard |
| ChromaDB | Optional semantic search for business documents |

---

## 📂 Project Architecture

```text
Smart_Supermarket_AI/
│
├── app.py
│
├── agents.py
│
├── supervisor.py
│
├── team.py
│
├── tools.py
│
├── database.py
│
├── schemas.py
│
├── data/
│   ├── products.csv
│   ├── inventory.csv
│   ├── suppliers.csv
│   └── sales.csv
│
├── logs/
│
├── .env
│
├── .gitignore
│
├── requirements.txt
│
└── README.md
```

---

## 🔐 Safety and Human Approval

The system follows important business safety rules:

- Agents must use actual database records instead of inventing information.
- Inventory quantities must be verified before generating purchase recommendations.
- Expired products must be flagged for appropriate action.
- Purchase orders require owner approval.
- Agents cannot independently perform unauthorized financial transactions.
- Errors and agent activities should be recorded in audit logs.
- Recursion limits prevent agents from entering infinite execution loops.

---

## 🎯 Expected Business Impact

| Business Problem | AI Agent Solution |
|---|---|
| Products running out of stock | Inventory monitoring and alerts |
| Products expiring unnoticed | Expiry monitoring |
| Difficulty understanding sales | Automated sales reports |
| Manual supplier coordination | Procurement assistance |
| Time-consuming management | Supervisor-based automation |
| Unauthorized purchases | Human approval mechanism |

---

## 🚀 Future Enhancements

- WhatsApp notifications for supermarket owners.
- Barcode-based product identification.
- Automatic sales data collection from billing systems.
- Demand forecasting using Machine Learning.
- Supplier price comparison.
- Daily and monthly business reports.
- Voice-based supermarket management.
- Multiple supermarket branch management.

---

## 💡 Project Vision

**"Transform traditional supermarket management into an intelligent, automated and AI-powered business ecosystem."**

The goal is not simply to build an AI chatbot. It is to build a digital workforce where specialized AI agents work together under a Supervisor, helping supermarket owners manage daily business operations more efficiently.
