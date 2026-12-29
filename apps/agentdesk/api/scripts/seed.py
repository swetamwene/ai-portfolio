"""Load the made-up shop from data/ into the database. Lists it only, unless given --apply.

uv run --env-file ../../../.env python scripts/seed.py [--apply]

Rows are inserted or updated, never deleted, so visitors' tickets keep their customer.
"""

import json
import os
import sys
from pathlib import Path

import psycopg

DATA = Path(__file__).resolve().parent.parent / "data"

UPSERT_CUSTOMER = """
insert into agentdesk.customers (id, name) values (%(id)s, %(name)s)
on conflict (id) do update set name = excluded.name
"""

UPSERT_ORDER = """
insert into agentdesk.orders
    (id, customer_id, item, total_cents, status, ordered_days_ago, delivered_days_ago, final_sale)
values (%(id)s, %(customer_id)s, %(item)s, %(total_cents)s, %(status)s, %(ordered_days_ago)s,
        %(delivered_days_ago)s, %(final_sale)s)
on conflict (id) do update set
    customer_id = excluded.customer_id, item = excluded.item,
    total_cents = excluded.total_cents, status = excluded.status,
    ordered_days_ago = excluded.ordered_days_ago,
    delivered_days_ago = excluded.delivered_days_ago, final_sale = excluded.final_sale
"""

UPSERT_ARTICLE = """
insert into agentdesk.policy_articles (id, title, body) values (%(id)s, %(title)s, %(body)s)
on conflict (id) do update set title = excluded.title, body = excluded.body
"""


def read_json(name: str) -> list[dict]:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def read_articles() -> list[dict]:
    """One article per file: a "# Title" line, a blank line, then the text."""
    articles = []
    for path in sorted((DATA / "policies").glob("*.md")):
        title, body = path.read_text(encoding="utf-8").split("\n\n", 1)
        articles.append({"id": path.stem, "title": title.removeprefix("# "), "body": body.strip()})
    return articles


def seed(url: str) -> None:
    with psycopg.connect(url, prepare_threshold=None) as db:  # commits only if all of it works
        for customer in read_json("customers.json"):
            db.execute(UPSERT_CUSTOMER, customer)
        for order in read_json("orders.json"):
            db.execute(UPSERT_ORDER, order)
        for article in read_articles():
            db.execute(UPSERT_ARTICLE, article)


if __name__ == "__main__":
    counts = f"{len(read_json('customers.json'))} customers, {len(read_json('orders.json'))} orders"
    print(f"{counts}, {len(read_articles())} policy articles")
    if "--apply" in sys.argv[1:]:
        seed(os.environ["DATABASE_URL"])
        print("Loaded.")
    else:
        print("Nothing changed. Run with --apply to load them.")
