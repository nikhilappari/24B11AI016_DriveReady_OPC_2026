import csv
from datetime import date
from pathlib import Path

PRICES = {"plum cake": 500, "chocolate cake": 650, "cupcake": 80}
ORDERS = Path(__file__).parent / "data" / "orders.csv"


def parse_order(message):
    name, item, quantity, day = (part.strip() for part in message.split(","))
    item = item.lower()
    quantity = int(quantity)
    if not name or item not in PRICES or quantity < 1:
        raise ValueError("Check customer, menu item and quantity.")
    return dict(name=name, item=item, quantity=quantity,
                date=date.fromisoformat(day).isoformat(), total=quantity * PRICES[item])


def save_order(order):
    ORDERS.parent.mkdir(exist_ok=True)
    with ORDERS.open("a+", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(order))
        if output.tell() == 0:
            writer.writeheader()
        writer.writerow(order)
