"use client";

import { type FormEvent, useState } from "react";

import type { Customer, NewTicket } from "../lib/types";
import { OrderList } from "./TicketView";

const field = "w-full rounded-md border border-ink-soft bg-white px-3 py-2";

export function NewTicketForm({
  customers,
  busy,
  onSend,
}: {
  customers: Customer[];
  busy: boolean;
  onSend: (ticket: NewTicket) => void;
}) {
  const [customerId, setCustomerId] = useState(customers[0].id);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const customer = customers.find(({ id }) => id === customerId) ?? customers[0];

  function send(event: FormEvent) {
    event.preventDefault();
    onSend({ customer_id: customerId, subject: subject.trim(), body: body.trim() });
  }

  return (
    <form onSubmit={send} className="grid gap-4 rounded-xl bg-sheet p-5 md:grid-cols-2">
      <div className="flex flex-col gap-3">
        <label className="flex flex-col gap-1">
          <span>Write as</span>
          <select
            className={field}
            value={customerId}
            onChange={(event) => setCustomerId(event.target.value)}
          >
            {customers.map(({ id, name }) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <div>
          <p className="mb-1 text-ink-soft">Orders you can write about</p>
          <OrderList customer={customer} />
        </div>
      </div>
      <div className="flex flex-col gap-3">
        <label className="flex flex-col gap-1">
          <span>Subject</span>
          <input
            className={field}
            required
            maxLength={120}
            value={subject}
            onChange={(event) => setSubject(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>Message</span>
          <textarea
            className={field}
            required
            rows={4}
            maxLength={1000}
            value={body}
            onChange={(event) => setBody(event.target.value)}
          />
        </label>
        <p className="text-sm text-ink-soft">
          Please do not enter real personal details. Tickets are deleted within two days.
        </p>
        <button
          disabled={busy || !subject.trim() || !body.trim()}
          className="cursor-pointer self-start rounded-md bg-ink px-5 py-2.5 font-semibold text-sheet hover:bg-track disabled:cursor-default disabled:opacity-60"
        >
          Send ticket
        </button>
      </div>
    </form>
  );
}
