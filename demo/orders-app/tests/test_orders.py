import pytest

from app.orders import (Address, Customer, InvalidOrder, Order, apply_discount,
                        average_order_value, order_total, parse_quantity, shipping_label)

ASHA = Customer("Asha", Address("1 Lake Road", "Pune"))
TEA = {"quantity": 2, "price": 50.0}


def test_order_total_adds_every_line():
    assert order_total(Order(ASHA, (TEA, {"quantity": "1", "price": 20.0}))) == 120


def test_average_order_value():
    assert average_order_value([Order(ASHA, (TEA,)), Order(ASHA, (TEA, TEA))]) == 150


def test_shipping_label():
    assert shipping_label(Order(ASHA)) == "Asha, Pune"


def test_quantity_must_be_positive():
    with pytest.raises(InvalidOrder):
        parse_quantity(0)


@pytest.mark.parametrize("code, expected", [("WELCOME", 90), ("NOPE", 100)])
def test_apply_discount(code, expected):
    assert apply_discount(100, code) == pytest.approx(expected)
