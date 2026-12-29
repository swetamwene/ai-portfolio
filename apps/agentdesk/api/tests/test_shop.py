"""The refund rules, and that the policy articles say the same."""

import re

import pytest

from app.refund_rules import RETURN_WINDOW_DAYS, check_refund, money
from app.repository import Order
from scripts.seed import read_articles, read_json


def order(**changes):
    values = {
        "id": "O-1",
        "item": "Lamp",
        "total_cents": 5000,
        "status": "delivered",
        "ordered_days_ago": 40,
        "delivered_days_ago": 30,
        "final_sale": False,
        "refunded_cents": 0,
    }
    return Order(**{**values, **changes})


LATE = {"delivered_days_ago": 31}
SHIPPED = {"status": "shipped", "delivered_days_ago": None}
LOST = {"status": "lost", "delivered_days_ago": None}


@pytest.mark.parametrize(
    "changes, amount, reason, allowed",
    [
        ({}, 5000, "changed_mind", True),
        ({}, 5001, "damaged", False),
        ({"refunded_cents": 2000}, 3000, "damaged", True),
        ({"refunded_cents": 2000}, 3001, "damaged", False),
        (LATE, 5000, "changed_mind", False),
        (LATE, 5000, "damaged", False),
        ({"final_sale": True}, 5000, "changed_mind", False),
        ({"final_sale": True}, 5000, "damaged", True),
        ({"final_sale": True}, 5000, "wrong_item", True),
        (SHIPPED, 5000, "changed_mind", False),
        (SHIPPED, 5000, "lost", False),
        (LOST, 5000, "lost", True),
        ({}, 5000, "lost", False),
    ],
)
def test_check_refund(changes, amount, reason, allowed):
    assert (check_refund(order(**changes), amount, reason) is None) is allowed


def test_the_articles_and_the_code_agree_on_the_window():
    texts = {article["id"]: article["body"] for article in read_articles()}
    for name in ("returns", "damaged", "keep-damaged", "wrong-item", "exchanges"):
        assert re.findall(r"(\d+) days of delivery", texts[name]) == [str(RETURN_WINDOW_DAYS)]


def test_money():
    assert (money(6400), money(123456)) == ("$64.00", "$1,234.56")


def test_seed_data_is_consistent():
    customers = {customer["id"] for customer in read_json("customers.json")}
    orders = read_json("orders.json")
    assert {order["customer_id"] for order in orders} == customers
    assert len(read_articles()) == 12
    for sample in read_json("samples.json"):
        assert sample["customer_id"] in customers
        assert len(sample["subject"]) <= 120 and len(sample["body"]) <= 1000
