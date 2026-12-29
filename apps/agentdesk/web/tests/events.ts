import type { RunEvent } from "../lib/types";

let seq = 0;
export const event = (type: string, node: string | null = null, payload: object = {}) =>
  ({ seq: ++seq, type, node, payload }) as RunEvent;

const step = (node: string, ...inside: RunEvent[]) => [
  event("step_started", node),
  ...inside,
  event("step_finished", node),
];
const call = (cost: number | null = 0.0002) => ({
  model: "test",
  tokens_in: 900,
  tokens_out: 100,
  cost_usd: cost,
  latency_ms: 1500,
});

export const request = {
  approval_id: "a-1",
  order_id: "O-1001",
  item: "Ceramic table lamp",
  order_total_cents: 6400,
  amount_cents: 6400,
  reason: "damaged",
  explanation: "The lamp arrived cracked.",
};

/** The demo ticket up to the point where a person has to decide. */
export const untilApproval = [
  ...step("triage", event("model_call", "triage", call())),
  ...step(
    "retrieve",
    event("model_call", "retrieve", call()),
    event("tool_call", "retrieve", { name: "get_order", args: { order_id: "O-1001" } }),
  ),
  ...step("retrieve", event("model_call", "retrieve", call())),
  ...step(
    "act",
    event("model_call", "act", call()),
    event("tool_call", "act", { name: "issue_refund", args: { order_id: "O-1001", amount: 64 } }),
  ),
  ...step("review", event("review", "review", { allowed: true, problem: null })),
  event("step_started", "approval"),
  event("approval_requested", "approval", request),
];

const closing = [
  ...step("act", event("model_call", "act", call())),
  ...step("review", event("review", "review", { allowed: true, problem: null })),
];

// The decision is saved first. Then the run resumes, and the waiting step starts again.
export const afterApproval = [
  event("approval_decided", "approval", { decision: "approved", note: null }),
  ...step("approval"),
  ...step("refund", event("refund", "refund", { status: "issued", amount: "$64.00" })),
  ...closing,
  event("run_finished", null, { outcome: "refunded", reply: "We refunded $64.00." }),
];

export const afterRejection = [
  event("approval_decided", "approval", { decision: "rejected", note: "Ask for a photo" }),
  ...step("approval"),
  ...closing,
  event("run_finished", null, { outcome: "refund_rejected", reply: "We cannot refund this." }),
];
