from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from tools import parse_order, save_order


class State(TypedDict, total=False):
    message: str
    order: dict
    approved: bool
    reply: str


def sales(state):
    try:
        return {"order": parse_order(state["message"])}
    except ValueError:
        return {"reply": "Enter name, menu item, positive quantity, YYYY-MM-DD."}


def review(state):
    order = state["order"]
    decision = interrupt("{name}: {quantity} x {item} for {date}, INR {total}".format(**order))
    return {"approved": decision is True}


def operations(state):
    save_order(state["order"])
    return {"reply": "Approved order saved."}


builder = StateGraph(State)
builder.add_node("sales", sales)
builder.add_node("review", review)
builder.add_node("operations", operations)
builder.add_node("decline", lambda state: {"reply": "Order declined."})
builder.add_edge(START, "sales")
builder.add_conditional_edges("sales", lambda state: "review" if state.get("order") else END)
builder.add_conditional_edges("review", lambda state: "operations" if state["approved"] else "decline")
builder.add_edge("operations", END)
builder.add_edge("decline", END)
graph = builder.compile(checkpointer=InMemorySaver())
