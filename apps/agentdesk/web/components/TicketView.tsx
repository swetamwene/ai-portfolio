import type { Customer, Order, RunEvent, Ticket } from "../lib/types";
import { money } from "../lib/story";

const OUTCOMES = {
  replied: "Answered without a refund",
  refunded: "Refunded after approval (simulated)",
  refund_rejected: "Refund rejected",
  escalated: "Handed to a person",
};

function orderFacts(order: Order): string {
  const parts = [money(order.total_cents), order.status];
  if (order.delivered_days_ago !== null) parts.push(`${order.delivered_days_ago} days ago`);
  if (order.final_sale) parts.push("final sale");
  if (order.refunded_cents > 0) parts.push(`${money(order.refunded_cents)} refunded`);
  return parts.join(", ");
}

export function OrderList({ customer }: { customer: Customer }) {
  return (
    <ul className="space-y-1 text-[15px]">
      {customer.orders.map((order) => (
        <li key={order.id}>
          <span className="font-medium">{order.id}</span> {order.item}{" "}
          <span className="text-ink-soft">({orderFacts(order)})</span>
        </li>
      ))}
    </ul>
  );
}

export function TicketView({
  ticket,
  customer,
  events,
}: {
  ticket: Ticket;
  customer: Customer | undefined;
  events: RunEvent[];
}) {
  const end = events.findLast((event) => event.type === "run_finished");
  return (
    <section aria-label="Ticket" className="rounded-xl bg-sheet p-5">
      <p className="text-ink-soft">{ticket.customer_name} writes</p>
      <h2 className="font-plate text-2xl font-semibold">{ticket.subject}</h2>
      <p className="mt-2 whitespace-pre-wrap break-words">{ticket.body}</p>
      {customer && (
        <details className="mt-3">
          <summary className="cursor-pointer text-ink-soft hover:text-ink">
            {customer.name}&apos;s orders
          </summary>
          <div className="mt-2">
            <OrderList customer={customer} />
          </div>
        </details>
      )}
      {end && (
        <div className="mt-5 border-t-2 border-ink pt-4">
          <p className="text-ink-soft">{OUTCOMES[end.payload.outcome]}</p>
          {end.payload.reply ? (
            <>
              <h3 className="font-plate text-xl font-semibold">The agent&apos;s reply</h3>
              <p className="mt-1 whitespace-pre-wrap break-words">{end.payload.reply}</p>
            </>
          ) : (
            <p className="mt-1">
              The agent reached its step limit, so it stopped instead of guessing.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
