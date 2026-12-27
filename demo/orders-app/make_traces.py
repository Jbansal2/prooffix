"""Trigger each planted bug and save its stack trace in traces/."""

import traceback
from pathlib import Path

from app.orders import Customer, Order, average_order_value, order_total, shipping_label

CRASHES = {
    "bug1.txt": lambda: average_order_value([]),
    "bug2.txt": lambda: shipping_label(Order(Customer("Ravi"))),
    "bug3.txt": lambda: order_total(Order(Customer("Ravi"), ({"quantity": "two", "price": 50.0},))),
}

for name, crash in CRASHES.items():
    try:
        crash()
    except Exception:
        text = traceback.format_exc().replace(str(Path(__file__).parent), "/srv/orders-app").replace("\\", "/")
        (Path(__file__).parent / "traces" / name).write_text(text, encoding="utf-8")
        print(name, "->", text.strip().splitlines()[-1])
    else:
        raise SystemExit(f"{name}: expected a crash, but nothing failed")
