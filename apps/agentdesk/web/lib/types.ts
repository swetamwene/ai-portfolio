export type Order = {
  id: string;
  item: string;
  total_cents: number;
  status: "processing" | "shipped" | "delivered" | "lost";
  ordered_days_ago: number;
  delivered_days_ago: number | null;
  final_sale: boolean;
  refunded_cents: number;
};

export type Customer = { id: string; name: string; orders: Order[] };

export type NewTicket = { customer_id: string; subject: string; body: string };

export type Sample = NewTicket & { id: string; label: string };

export type Shop = { customers: Customer[]; samples: Sample[] };

export type Ticket = NewTicket & {
  id: string;
  customer_name: string;
  status: "open" | "waiting" | "resolved" | "escalated";
  created_at: string;
  run_id: string;
  run_state: "running" | "waiting" | "stopped" | "done";
  outcome: Outcome | null;
  reply: string | null;
};

export type Outcome = "replied" | "refunded" | "refund_rejected" | "escalated";

export type Decision = "approved" | "rejected";

export type RefundRequest = {
  approval_id: string;
  order_id: string;
  item: string;
  order_total_cents: number;
  amount_cents: number;
  reason: "damaged" | "wrong_item" | "lost" | "changed_mind";
  explanation: string;
};

export type ModelCall = {
  model: string;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number | null;
  latency_ms: number;
};

type Event<Type extends string, Payload> = {
  seq: number;
  node: string | null;
  type: Type;
  payload: Payload;
};

/** Every event the API saves and streams. The page shows these and nothing it made up. */
export type RunEvent =
  | Event<"step_started" | "step_finished", object>
  | Event<"model_call", ModelCall>
  | Event<"tool_call", { name: string; args: Record<string, unknown> }>
  | Event<"tool_result", { name: string; result: Record<string, unknown> }>
  | Event<"review", { action: string; allowed: boolean; problem: string | null }>
  | Event<"approval_requested", RefundRequest>
  | Event<"approval_decided", { decision: Decision; note: string | null }>
  | Event<"refund", { status: string; order_id: string; amount: string }>
  | Event<"run_finished", { outcome: Outcome; reply: string | null }>
  | Event<"run_stopped", { code: string; message: string }>;

export type Trace = { ticket: Ticket; events: RunEvent[] };
