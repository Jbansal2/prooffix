"""A small orders module. It has three bugs, each contradicting its docstring."""

from __future__ import annotations

from dataclasses import dataclass


class InvalidOrder(Exception):
    """The customer sent an order we cannot accept."""


@dataclass(frozen=True)
class Address:
    street: str
    city: str


@dataclass(frozen=True)
class Customer:
    name: str
    address: Address | None = None


@dataclass(frozen=True)
class Order:
    customer: Customer
    lines: tuple[dict, ...] = ()


DISCOUNTS = {"WELCOME": 0.10}


def parse_quantity(value: object) -> int:
    """Return a positive whole number. Raise InvalidOrder for anything else."""
    quantity = int(value)
    if quantity < 1:
        raise InvalidOrder(f"Quantity must be at least 1, got {value!r}")
    return quantity


def order_total(order: Order) -> float:
    """Return the price of every line added together."""
    return sum(parse_quantity(line["quantity"]) * line["price"] for line in order.lines)


def average_order_value(orders: list[Order]) -> float:
    """Return the mean order total. With no orders, the average is 0."""
    total = sum(order_total(order) for order in orders)
    return total / len(orders)


def shipping_label(order: Order) -> str:
    """Return 'Name, City'. A customer with no address collects: 'Name, Pickup'."""
    return f"{order.customer.name}, {order.customer.address.city}"


def apply_discount(total: float, code: str) -> float:
    """Return the discounted total. An unknown code changes nothing."""
    return total * (1 - DISCOUNTS.get(code, 0))
