"""The agent's tools: what the model may ask for, with typed arguments.

A tool never receives the customer id from the model. Our code adds it from the ticket, so no
wording in a ticket can open another customer's order.
"""

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.providers.base import Tool, ToolCall
from app.refund_rules import money
from app.repository import Order, Repository

# Keyword search ranks by shared words, so the right article can be some places down. The articles
# are short: six cost about 300 tokens, a missed rule costs a wrong answer.
POLICY_RESULTS = 6

Category = Literal["refund", "delivery", "product", "account", "other"]


class ClassifyTicket(BaseModel):
    category: Category = Field(description="refund also covers returns, damage and lost parcels")
    summary: str = Field(max_length=300, description="What the customer wants, in one sentence")


class GetOrder(BaseModel):
    order_id: str = Field(max_length=20, description="For example O-1001")


class SearchPolicy(BaseModel):
    query: str = Field(max_length=200, description="A few keywords, for example: damaged item")


class IssueRefund(BaseModel):
    order_id: str = Field(max_length=20)
    amount: float = Field(gt=0, le=10_000, description="US dollars, for example 64.00")
    reason: Literal["damaged", "wrong_item", "lost", "changed_mind"]
    explanation: str = Field(
        max_length=400, description="For the person who approves: the facts and the policy used"
    )


class DraftReply(BaseModel):
    says_refunded: bool = Field(
        description="Does this reply tell the customer that they are, or will be, refunded?"
    )
    text: str = Field(min_length=1, max_length=1500)


CLASSIFY_TICKET = Tool("classify_ticket", "Record what kind of ticket this is.", ClassifyTicket)
GET_ORDER = Tool("get_order", "Look up one of this customer's orders.", GetOrder)
SEARCH_POLICY = Tool("search_policy", "Search the shop's policy articles.", SearchPolicy)
ISSUE_REFUND = Tool(
    "issue_refund",
    "Ask for a refund. A person has to approve it before anything is paid.",
    IssueRefund,
)
DRAFT_REPLY = Tool("draft_reply", "Write the final reply to the customer.", DraftReply)


def parse(tool: Tool, call: ToolCall) -> tuple[BaseModel | None, str | None]:
    """The typed arguments, or a message the model can use to correct its call."""
    try:
        return tool.args.model_validate(call.args), None
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        return None, f"Invalid arguments. {problems}"


async def run_read_tool(
    repo: Repository, session: str, customer_id: str, call: ToolCall
) -> dict:
    """Run a lookup. Any other tool name is refused here, whatever the model asks for."""
    tool = {t.name: t for t in (GET_ORDER, SEARCH_POLICY)}.get(call.name)
    if tool is None:
        return {"error": f"{call.name} is not available in this step."}
    args, problem = parse(tool, call)
    if problem:
        return {"error": problem}
    if isinstance(args, GetOrder):
        order_id = args.order_id.strip().upper()
        order = await repo.get_order(session, customer_id, order_id)
        # The same answer whether the order does not exist or belongs to someone else.
        return describe(order) if order else {"error": f"This customer has no order {order_id}."}
    articles = await repo.search_policy(args.query, POLICY_RESULTS)
    return {"articles": articles} if articles else {"error": "No policy article matches."}


def describe(order: Order) -> dict:
    today = date.today()
    facts = {
        "order_id": order.id,
        "item": order.item,
        "total": money(order.total_cents),
        "status": order.status,
        "ordered_on": str(today - timedelta(days=order.ordered_days_ago)),
        "final_sale": order.final_sale,
        "already_refunded": money(order.refunded_cents),
    }
    if order.delivered_days_ago is not None:
        facts["delivered_on"] = str(today - timedelta(days=order.delivered_days_ago))
        facts["days_since_delivery"] = order.delivered_days_ago
    return facts
