from __future__ import annotations

from typing import Any, Optional

from langchain_groq import ChatGroq
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agents import (
    TeamState,
    make_expiry_agent,
    make_inventory_agent,
    make_procurement_agent,
    make_sales_agent,
)
from database import SupermarketDB
from supervisor import make_supervisor_node


def build_supermarket_team(
    db: SupermarketDB,
    groq_api_key: Optional[str] = None,
    model_name: str = "openai/gpt-oss-120b",
    use_interrupt: bool = False,
):
    """Build and compile the Supervisor Hub-and-Spoke LangGraph multi-agent team."""
    llm = None
    if groq_api_key and groq_api_key.strip():
        llm = ChatGroq(api_key=groq_api_key.strip(), model=model_name, temperature=0.1)

    def owner_approval_node(state: TeamState) -> dict[str, Any]:
        po_info = state.get("purchase_order") or {}
        pos = po_info.get("purchase_orders", [])
        done = list(state.get("done", [])) + ["owner_approval"]

        if use_interrupt and pos:
            decision = interrupt(
                {
                    "type": "owner_approval",
                    "question": "Approve generated Purchase Order(s)?",
                    "purchase_orders": pos,
                }
            )
            approved = bool(decision)
            for po in pos:
                if approved:
                    db.approve_purchase_order(po["id"], actor="Owner (Interrupt)")
                else:
                    db.reject_purchase_order(po["id"], reason="Declined via Supervisor interrupt", actor="Owner (Interrupt)")
            msg = (
                f"Owner **approved** {len(pos)} Purchase Order(s)."
                if approved
                else f"Owner **declined** {len(pos)} Purchase Order(s)."
            )
            return {
                "approved": approved,
                "reply": msg,
                "done": done,
                "trace": list(state.get("trace", [])) + [{"agent": "Owner Approval", "approved": approved}],
            }

        return {
            "approved": None,
            "done": done,
            "trace": list(state.get("trace", [])) + [{"agent": "Owner Approval", "status": "pending_in_ui"}],
        }

    graph = StateGraph(TeamState)
    graph.add_node("supervisor", make_supervisor_node(llm=llm))
    graph.add_node("inventory", make_inventory_agent(db, llm=llm))
    graph.add_node("expiry", make_expiry_agent(db, llm=llm))
    graph.add_node("sales", make_sales_agent(db, llm=llm))
    graph.add_node("procurement", make_procurement_agent(db, llm=llm))
    graph.add_node("owner_approval", owner_approval_node)

    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        lambda s: s.get("next", "FINISH"),
        {
            "inventory": "inventory",
            "expiry": "expiry",
            "sales": "sales",
            "procurement": "procurement",
            "owner_approval": "owner_approval",
            "FINISH": END,
        },
    )
    for worker in ["inventory", "expiry", "sales", "procurement", "owner_approval"]:
        graph.add_edge(worker, "supervisor")

    return graph.compile(checkpointer=MemorySaver())


def run_supermarket_request(
    message: str,
    db: SupermarketDB,
    groq_api_key: Optional[str] = None,
    model_name: str = "openai/gpt-oss-120b",
    thread_id: str = "default-thread",
) -> TeamState:
    """Execute a request through the Supervisor-managed multi-agent team."""
    team = build_supermarket_team(
        db=db,
        groq_api_key=groq_api_key,
        model_name=model_name,
        use_interrupt=False,
    )
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 15}
    result: TeamState = team.invoke(
        {"message": message, "done": [], "trace": [], "steps_taken": 0},
        config=config,
    )
    return result
