"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import * as api from "./api";
import type { Decision, NewTicket, RunEvent, Shop, Ticket } from "./types";

const ENDINGS = ["approval_requested", "run_finished", "run_stopped"];
// Rules checks and refunds take milliseconds. Holding each step briefly lets the eye follow.
const STEP_MS = 550;

const sleep = (ms: number) => new Promise((done) => setTimeout(done, ms));
const prefersStill = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function useDesk() {
  const [shop, setShop] = useState<Shop | null>(null);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [openId, setOpenId] = useState<string | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Only the latest action may change the page. An older one that is still arriving is ignored.
  const turn = useRef(0);

  const refresh = useCallback(async () => {
    const [newShop, newTickets] = await Promise.all([api.getShop(), api.listTickets()]);
    setShop(newShop);
    setTickets(newTickets);
    return newTickets;
  }, []);

  /** Run one action at a time, showing its error if it fails. */
  const act = useCallback(async (action: (isLatest: () => boolean) => Promise<void>) => {
    const mine = ++turn.current;
    const isLatest = () => turn.current === mine;
    setBusy(true);
    setError(null);
    try {
      await action(isLatest);
    } catch (problem) {
      const message = problem instanceof api.ApiError ? problem.message : "Something went wrong.";
      if (isLatest()) setError(message);
    } finally {
      if (isLatest()) setBusy(false);
    }
  }, []);

  const follow = useCallback(
    async (ticket: Ticket, stream: AsyncGenerator<RunEvent>, isLatest: () => boolean) => {
      let ended = false;
      try {
        for await (const event of stream) {
          if (!isLatest()) return;
          setEvents((before) => [...before, event]);
          ended = ENDINGS.includes(event.type);
          if (event.type === "step_started" && !prefersStill()) await sleep(STEP_MS);
        }
      } catch (problem) {
        if (problem instanceof api.ApiError) throw problem;
        // The connection broke in the middle. What was saved is shown below.
      }
      if (!isLatest()) return;
      if (!ended) {
        setEvents((await api.getTrace(ticket.run_id)).events);
        setError("The connection was lost. The run is saved. You can continue it in a moment.");
      }
      await refresh();
    },
    [refresh],
  );

  const open = useCallback(
    (ticket: Ticket) =>
      act(async (isLatest) => {
        setOpenId(ticket.id);
        setEvents([]);
        const trace = await api.getTrace(ticket.run_id);
        if (isLatest()) setEvents(trace.events);
      }),
    [act],
  );

  const load = useCallback(
    () =>
      act(async (isLatest) => {
        const [latest] = await refresh();
        if (!latest || !isLatest()) return;
        setOpenId(latest.id);
        const trace = await api.getTrace(latest.run_id);
        if (isLatest()) setEvents(trace.events);
      }),
    [act, refresh],
  );

  const startOver = useCallback(() => {
    api.forgetSession();
    setOpenId(null);
    setEvents([]);
    return load();
  }, [load]);

  const send = useCallback(
    (ticket: NewTicket) =>
      act(async (isLatest) => {
        const created = await api.createTicket(ticket);
        if (!isLatest()) return;
        setTickets((before) => [created, ...before]);
        setOpenId(created.id);
        setEvents([]);
        await follow(created, api.runTicket(created.id), isLatest);
      }),
    [act, follow],
  );

  const resume = useCallback(
    (ticket: Ticket) =>
      act((isLatest) => follow(ticket, api.runTicket(ticket.id), isLatest)),
    [act, follow],
  );

  const decide = useCallback(
    (ticket: Ticket, approvalId: string, decision: Decision, note: string) =>
      act((isLatest) => follow(ticket, api.decide(approvalId, decision, note), isLatest)),
    [act, follow],
  );

  useEffect(() => {
    // Loading from the server when the page opens; the state changes after it answers.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  const ticket = tickets.find(({ id }) => id === openId) ?? null;
  return {
    shop,
    tickets,
    ticket,
    events,
    busy,
    error,
    load,
    open,
    startOver,
    send,
    resume,
    decide,
  };
}
