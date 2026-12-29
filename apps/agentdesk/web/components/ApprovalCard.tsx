"use client";

import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";

import { money } from "../lib/story";
import type { Decision, RefundRequest } from "../lib/types";

const REASONS: Record<RefundRequest["reason"], string> = {
  damaged: "Damaged or faulty",
  wrong_item: "Wrong item sent",
  lost: "Parcel lost",
  changed_mind: "Changed their mind",
};

export function ApprovalCard({
  request,
  busy,
  onDecide,
}: {
  request: RefundRequest;
  busy: boolean;
  onDecide: (decision: Decision, note: string) => void;
}) {
  const still = useReducedMotion();
  const [note, setNote] = useState("");
  const card = useRef<HTMLElement>(null);
  useEffect(() => {
    card.current?.scrollIntoView?.({ block: "nearest", behavior: still ? "auto" : "smooth" });
  }, [still]);
  const facts = [
    ["Order", `${request.order_id}, ${request.item}`],
    ["Order total", money(request.order_total_cents)],
    ["Reason", REASONS[request.reason]],
  ];
  return (
    <motion.section
      ref={card}
      aria-label="Refund waiting for approval"
      initial={still ? false : { opacity: 0, x: 60 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ type: "spring", stiffness: 260, damping: 28 }}
      className="grid gap-5 rounded-xl border-2 border-stop bg-sheet p-5 md:grid-cols-[1fr_auto]"
    >
      <div>
        <h2 className="font-plate text-3xl font-semibold leading-tight">
          The agent asks to refund {money(request.amount_cents)}
        </h2>
        <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          {facts.map(([name, value]) => (
            <div key={name} className="contents">
              <dt className="text-ink-soft">{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 max-w-[60ch]">
          <span className="text-ink-soft">The agent says: </span>
          {request.explanation}
        </p>
      </div>
      <form
        className="flex flex-col justify-end gap-3 md:w-72"
        onSubmit={(event) => event.preventDefault()}
      >
        <label className="flex flex-col gap-1">
          <span>Note for the agent (optional)</span>
          <input
            value={note}
            maxLength={300}
            disabled={busy}
            onChange={(event) => setNote(event.target.value)}
            className="rounded-md border border-ink-soft bg-white px-3 py-2"
          />
        </label>
        <div className="flex gap-3">
          <button
            type="button"
            disabled={busy}
            onClick={() => onDecide("approved", note)}
            className="flex-1 cursor-pointer rounded-md bg-go px-4 py-2.5 font-semibold text-white hover:bg-[#0e5730] disabled:cursor-default disabled:opacity-60"
          >
            Approve
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onDecide("rejected", note)}
            className="flex-1 cursor-pointer rounded-md border-2 border-stop px-4 py-2 font-semibold text-stop hover:bg-stop hover:text-white disabled:cursor-default disabled:opacity-60"
          >
            Reject
          </button>
        </div>
      </form>
    </motion.section>
  );
}
