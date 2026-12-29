"use client";

import { useMemo, useRef, useState } from "react";

import { readBoard } from "../lib/board";
import type { NewTicket, Ticket } from "../lib/types";
import { useDesk } from "../lib/useDesk";
import { ApprovalCard } from "./ApprovalCard";
import { Board } from "./Board";
import { NewTicketForm } from "./NewTicketForm";
import { TicketView } from "./TicketView";
import { TraceLog } from "./TraceLog";

const STATUS: Record<Ticket["status"], string> = {
  open: "Open",
  waiting: "Waiting for you",
  resolved: "Closed",
  escalated: "Handed over",
};

const pick =
  "cursor-pointer rounded-md border border-ink-soft px-3 py-2 hover:bg-sheet disabled:cursor-default disabled:opacity-60 disabled:hover:bg-transparent";

export function Desk() {
  const desk = useDesk();
  const { shop, tickets, ticket, events, busy, error } = desk;
  const [writing, setWriting] = useState(false);
  const boardPlace = useRef<HTMLDivElement>(null);
  const board = useMemo(() => readBoard(events), [events]);
  const canContinue =
    ticket !== null && !busy && board.end !== "finished" && board.waiting === null;

  function send(newTicket: NewTicket) {
    setWriting(false);
    // On a phone the board is below the buttons.
    boardPlace.current?.scrollIntoView?.({ block: "nearest" });
    void desk.send(newTicket);
  }

  return (
    <div className="flex flex-col gap-5">
      {shop ? (
        <nav aria-label="Try a ticket" className="flex flex-wrap items-center gap-3">
          <button
            disabled={busy}
            onClick={() => send(shop.samples[0])}
            className="cursor-pointer rounded-md bg-ink px-6 py-3 text-lg font-semibold text-sheet hover:bg-track disabled:cursor-default disabled:opacity-60"
          >
            Try demo
          </button>
          <span className="text-ink-soft">or send another ticket:</span>
          {shop.samples.slice(1).map((sample) => (
            <button key={sample.id} disabled={busy} onClick={() => send(sample)} className={pick}>
              {sample.label}
            </button>
          ))}
          <button
            disabled={busy}
            aria-expanded={writing}
            onClick={() => setWriting(!writing)}
            className={pick}
          >
            Write your own
          </button>
        </nav>
      ) : (
        <p className="py-3 text-ink-soft">
          {error ? "The demo could not be loaded." : "Loading the demo…"}
        </p>
      )}

      {writing && shop && (
        <NewTicketForm customers={shop.customers} busy={busy} onSend={send} />
      )}

      {error && (
        <p role="alert" className="flex flex-wrap items-center gap-4 rounded-md bg-stop p-3 text-white">
          {error}
          {!shop && (
            <button className="cursor-pointer font-semibold underline" onClick={desk.load}>
              Try again
            </button>
          )}
        </p>
      )}

      <div ref={boardPlace}>
        <Board board={board} />
      </div>

      {ticket && board.waiting && (
        <ApprovalCard
          key={board.waiting.approval_id}
          request={board.waiting}
          busy={busy}
          onDecide={(decision, note) =>
            void desk.decide(ticket, board.waiting!.approval_id, decision, note)
          }
        />
      )}

      {canContinue && (
        <p className="flex flex-wrap items-center gap-4 rounded-xl bg-sheet p-4">
          This run is saved at its last finished step.
          <button
            onClick={() => void desk.resume(ticket)}
            className="cursor-pointer rounded-md bg-ink px-4 py-2 font-semibold text-sheet hover:bg-track"
          >
            Continue the run
          </button>
        </p>
      )}

      {ticket ? (
        <div className="grid items-start gap-5 lg:grid-cols-2">
          <TicketView
            ticket={ticket}
            customer={shop?.customers.find(({ id }) => id === ticket.customer_id)}
            events={events}
          />
          <TraceLog events={events} />
        </div>
      ) : (
        shop && (
          <p className="max-w-[62ch]">
            “Try demo” sends a ticket about a broken lamp. Watch it move through the steps above.
            When the signal at Approval turns red, the agent has stopped and the decision is yours.
          </p>
        )
      )}

      {tickets.length > 0 && (
        <section aria-label="Your tickets">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            <h2 className="font-plate text-2xl font-semibold">Your tickets</h2>
            <p className="flex flex-wrap items-center gap-3 text-ink-soft">
              A refunded order stays refunded.
              <button disabled={busy} onClick={() => void desk.startOver()} className={pick}>
                Start over
              </button>
            </p>
          </div>
          <ul className="mt-2 divide-y divide-panel-deep border-y border-panel-deep">
            {tickets.map((item) => (
              <li key={item.id}>
                <button
                  disabled={busy}
                  aria-current={item.id === ticket?.id}
                  onClick={() => void desk.open(item)}
                  className="flex w-full cursor-pointer justify-between gap-4 px-2 py-2.5 text-left hover:bg-sheet disabled:cursor-default aria-[current=true]:font-semibold"
                >
                  <span>
                    {item.subject} <span className="text-ink-soft">({item.customer_name})</span>
                  </span>
                  <span className="shrink-0">{STATUS[item.status]}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
