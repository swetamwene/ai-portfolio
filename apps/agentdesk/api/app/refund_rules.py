"""The shop's refund rules as code. The policy articles say the same thing in words.

The model reads the articles and proposes; this decides whether the proposal may even be
shown to a person. A test checks that the articles and these numbers agree.
"""

from app.repository import Order

RETURN_WINDOW_DAYS = 30


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def check_refund(order: Order, amount_cents: int, reason: str) -> str | None:
    """Why this refund is not allowed, or None if it may go to a person."""
    left = order.total_cents - order.refunded_cents
    if amount_cents > left:
        return f"The most that can be refunded on {order.id} is {money(left)}."
    if reason == "lost":
        return None if order.status == "lost" else "The courier has not confirmed a loss."
    if order.status != "delivered":
        return f"Order {order.id} has not been delivered yet. Its status is {order.status}."
    if order.delivered_days_ago > RETURN_WINDOW_DAYS:
        return (
            f"Order {order.id} was delivered {order.delivered_days_ago} days ago. "
            f"The limit is {RETURN_WINDOW_DAYS} days."
        )
    if reason == "changed_mind" and order.final_sale:
        return "This was a final sale item. It cannot be returned after a change of mind."
    return None
