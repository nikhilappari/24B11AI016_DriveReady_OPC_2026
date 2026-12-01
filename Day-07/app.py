from uuid import uuid4

from langgraph.types import Command

from graph import graph
from tools import PRICES


def main():
    print("Menu (INR):", PRICES)
    while True:
        message = input("Name, item, quantity, YYYY-MM-DD (or quit): ").strip()
        if message.lower() == "quit":
            return
        config = {"configurable": {"thread_id": str(uuid4())}}
        result = graph.invoke({"message": message}, config)
        if result.get("__interrupt__"):
            print(result["__interrupt__"][0].value)
            approved = input("Owner approval (yes/no): ").strip().lower() == "yes"
            result = graph.invoke(Command(resume=approved), config)
        print(result["reply"])


if __name__ == "__main__":
    main()
