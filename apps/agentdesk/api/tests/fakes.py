"""Stand-ins for Gemini and Redis, and a small visitor that uses the API as a browser does."""

import json

from app.providers.base import Reply, ToolCall, Usage
from app.rate_limit import CounterError

TRIAGE = ("classify_ticket", {"category": "refund", "summary": "Wants a refund"})
LOOKUP = ("get_order", {"order_id": "O-1001"})
REFUND = (
    "issue_refund",
    {"order_id": "O-1001", "amount": 64.0, "reason": "damaged", "explanation": "Cracked."},
)
REPLY = ("draft_reply", {"says_refunded": False, "text": "Hello from the shop."})
REFUNDED_REPLY = ("draft_reply", {"says_refunded": True, "text": "Your refund is on its way."})


class ScriptedModel:
    """Plays back a list of turns. A turn is a list of (tool, args), or an error to raise."""

    def __init__(self):
        self.turns = []
        self.requests = []  # what the model was sent: (system, messages, tool names)

    async def complete(self, system, messages, tools, must_call):
        self.requests.append((system, messages, [tool.name for tool in tools]))
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        number = len(self.requests)
        calls = [ToolCall(f"{number}-{i}", name, args) for i, (name, args) in enumerate(turn)]
        return Reply({"role": "model", "parts": [{"turn": number}]}, calls, Usage(1000, 100))

    def script_refund(self, *after):
        """The normal way to a refund request, then whatever follows the decision."""
        self.turns = [[TRIAGE], [LOOKUP], [], [REFUND], *after]


class FakeCounter:
    def __init__(self):
        self.counts = {}
        self.broken = False

    async def increment(self, key, ttl):
        if self.broken:
            raise CounterError("down")
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]


class Visitor:
    def __init__(self, client):
        self.client = client
        token = client.post("/v1/sessions").json()["token"]
        self.headers = {"X-Session-Token": token}

    def get(self, path):
        return self.client.get(f"/v1{path}", headers=self.headers)

    def post(self, path, body=None):
        return self.client.post(f"/v1{path}", headers=self.headers, json=body)

    def new_ticket(self, customer_id="C-101", subject="Broken lamp", body="O-1001 is cracked."):
        body = {"customer_id": customer_id, "subject": subject, "body": body}
        response = self.post("/tickets", body)
        assert response.status_code == 201, response.text
        return response.json()

    def run(self, ticket):
        return read_events(self.post(f"/tickets/{ticket['id']}/run"))

    def decide(self, approval_id, decision, note=None):
        return self.post(f"/approvals/{approval_id}", {"decision": decision, "note": note})

    def ticket_waiting_for_approval(self, model, *after):
        """A ticket whose refund waits for a person, and the id of that approval."""
        model.script_refund(*after)
        ticket = self.new_ticket()
        last = self.run(ticket)[-1]
        assert last["type"] == "approval_requested"
        return ticket, last["payload"]["approval_id"]


def read_events(response):
    assert response.status_code == 200, response.text
    blocks = [block for block in response.text.split("\n\n") if block]
    return [json.loads(block.split("\ndata: ", 1)[1]) for block in blocks]


def types(events):
    return [event["type"] for event in events]
