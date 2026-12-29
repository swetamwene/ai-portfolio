import type { ModelCall, RunEvent } from "./types";

/** One visit to a step, with what happened there in plain words. */
export type Visit = {
  key: number;
  node: string;
  lines: { key: number; text: string; tone?: "good" | "bad" | "wait" }[];
  calls: ModelCall[];
  raw: RunEvent[];
};

export type Totals = { calls: number; tokens: number; seconds: number; cost: number | null };

export const money = (cents: number) =>
  (cents / 100).toLocaleString("en-US", { style: "currency", currency: "USD" });

export function tellStory(events: RunEvent[]): Visit[] {
  const visits: Visit[] = [];
  // A step that was stopped, or waited for a person, starts again. That is still the same visit.
  let unfinished: string | null = null;
  for (const event of events) {
    const again = event.type === "step_started" && event.node === unfinished;
    if ((event.type === "step_started" && !again) || visits.length === 0) {
      visits.push({ key: event.seq, node: event.node ?? "end", lines: [], calls: [], raw: [] });
    }
    const visit = visits[visits.length - 1];
    if (event.type === "step_started") {
      unfinished = event.node;
      continue;
    }
    if (event.type === "step_finished") {
      unfinished = null;
      if (visit.node === "retrieve" && !visit.raw.some(({ type }) => type === "tool_call")) {
        visit.lines.push({ key: event.seq, text: "Needs no more facts" });
      }
      continue;
    }
    visit.raw.push(event);
    if (event.type === "model_call") visit.calls.push(event.payload);
    else {
      const line = describe(event);
      if (line) visit.lines.push({ key: event.seq, ...line });
    }
  }
  return visits;
}

type Line = Omit<Visit["lines"][number], "key">;

function describe(event: RunEvent): Line | null {
  switch (event.type) {
    case "tool_call":
      return { text: describeCall(event.payload.name, event.payload.args) };
    case "tool_result":
      return describeResult(event.payload.result);
    case "review":
      return event.payload.allowed
        ? { text: "Follows the shop's rules", tone: "good" }
        : { text: `Sent back: ${event.payload.problem}`, tone: "bad" };
    case "approval_requested":
      return { text: "Stopped. A person has to decide.", tone: "wait" };
    case "approval_decided": {
      const { decision, note } = event.payload;
      return {
        text: `The person ${decision} it${note ? `: “${note}”` : ""}`,
        tone: decision === "approved" ? "good" : "bad",
      };
    }
    case "refund":
      return describeRefund(event.payload.status, event.payload.amount);
    case "run_finished":
      return event.payload.outcome === "escalated"
        ? { text: "Step limit reached. Handed to a person.", tone: "wait" }
        : { text: "Reply sent. Ticket closed.", tone: "good" };
    case "run_stopped":
      return { text: event.payload.message, tone: "bad" };
    default:
      return null;
  }
}

function describeCall(name: string, args: Record<string, unknown>): string {
  switch (name) {
    case "classify_ticket":
      return `Sorted as “${args.category}”: ${args.summary}`;
    case "get_order":
      return `Looks up order ${args.order_id}`;
    case "search_policy":
      return `Searches the policy for “${args.query}”`;
    case "issue_refund":
      return `Asks to refund ${money(Math.round(Number(args.amount) * 100))} on ${args.order_id}`;
    case "draft_reply":
      return "Writes a reply to the customer";
    default:
      return `Tries to use ${name}`;
  }
}

function describeResult(result: Record<string, unknown>): Line {
  if (typeof result.error === "string") return { text: result.error, tone: "bad" };
  if (Array.isArray(result.articles)) {
    return { text: `Found: ${result.articles.map((article) => article.title).join(", ")}` };
  }
  return { text: `Found: ${result.item}, ${result.total}, ${result.status}` };
}

function describeRefund(status: string, amount: string): Line {
  if (status === "issued") return { text: `${amount} refunded (simulated)`, tone: "good" };
  if (status === "already_issued") {
    return { text: `${amount} was already refunded. Not paid twice.`, tone: "good" };
  }
  return { text: "The refund could not be issued.", tone: "bad" };
}

export function addUp(events: RunEvent[]): Totals {
  const totals: Totals = { calls: 0, tokens: 0, seconds: 0, cost: 0 };
  for (const event of events) {
    if (event.type !== "model_call") continue;
    const call = event.payload;
    totals.calls += 1;
    totals.tokens += call.tokens_in + call.tokens_out;
    totals.seconds += call.latency_ms / 1000;
    totals.cost = totals.cost === null || call.cost_usd === null ? null : totals.cost + call.cost_usd;
  }
  return totals;
}
