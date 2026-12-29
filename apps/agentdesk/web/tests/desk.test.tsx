import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { Desk } from "../components/Desk";
import type { RunEvent } from "../lib/types";
import { afterApproval, event, request, untilApproval } from "./events";

// The drawing needs a real browser's layout. Its data is covered by board.test.ts.
vi.mock("../components/Board", () => ({ Board: () => null }));

const ticket = {
  id: "t-1",
  run_id: "r-1",
  customer_id: "C-101",
  customer_name: "Asha",
  subject: "Lamp arrived broken",
  body: "It is cracked.",
  status: "open",
  run_state: "running",
};
const shop = {
  customers: [{ id: "C-101", name: "Asha", orders: [] }],
  samples: [{ ...ticket, id: "broken-lamp", label: "Broken lamp" }],
};

const sse = (events: RunEvent[]) =>
  new Response(events.map((e) => `event: ${e.type}\ndata: ${JSON.stringify(e)}\n\n`).join(""));

let answers: Record<string, () => Response>;
let sent: { path: string; body: unknown; token: string | null }[];

beforeEach(() => {
  localStorage.clear();
  sent = [];
  let created = false;
  answers = {
    "POST /v1/sessions": () => Response.json({ token: "token-1" }),
    "GET /v1/shop": () => Response.json(shop),
    "GET /v1/tickets": () => Response.json(created ? [ticket] : []),
    "POST /v1/tickets": () => {
      created = true;
      return Response.json(ticket);
    },
    "POST /v1/tickets/t-1/run": () => sse(untilApproval),
    "POST /v1/approvals/a-1": () => sse(afterApproval),
  };
  vi.stubGlobal("matchMedia", () => ({
    matches: true, // reduced motion: no waiting between steps
    addEventListener() {},
    removeEventListener() {},
  }));
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const path = `${init.method ?? "GET"} ${new URL(url).pathname}`;
    const body = init.body ? JSON.parse(init.body as string) : null;
    sent.push({ path, body, token: new Headers(init.headers).get("X-Session-Token") });
    return answers[path]?.() ?? Response.json({}, { status: 404 });
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const startDemo = async () => fireEvent.click(await screen.findByText("Try demo"));

it("runs the demo, waits for the person, and sends the decision once", async () => {
  render(<Desk />);
  await startDemo();
  await screen.findByText("The agent asks to refund $64.00");
  expect(screen.queryByText("We refunded $64.00.")).toBeNull();

  const approve = screen.getByRole("button", { name: "Approve" });
  await waitFor(() => expect(approve).toHaveProperty("disabled", false));
  fireEvent.change(screen.getByLabelText(/Note for the agent/), { target: { value: "Fine" } });
  fireEvent.click(approve);
  fireEvent.click(approve);
  await screen.findByText("We refunded $64.00.");
  expect(screen.queryByText(/The agent asks/)).toBeNull();

  const decisions = sent.filter(({ path }) => path.includes("approvals"));
  expect(decisions).toEqual([
    {
      path: `POST /v1/approvals/${request.approval_id}`,
      body: { decision: "approved", note: "Fine" },
      token: "token-1",
    },
  ]);
  // Parallel first requests share one session.
  expect(sent.filter(({ path }) => path === "POST /v1/sessions")).toHaveLength(1);
});

it("offers to continue when the connection breaks in the middle", async () => {
  const saved = untilApproval.slice(0, 4);
  answers["POST /v1/tickets/t-1/run"] = () => sse(saved.slice(0, 2));
  answers["GET /v1/runs/r-1/trace"] = () => Response.json({ ticket, events: saved });
  render(<Desk />);
  await startDemo();
  const button = await screen.findByText("Continue the run");
  expect(screen.getByRole("alert").textContent).toMatch(/connection was lost/);

  answers["POST /v1/tickets/t-1/run"] = () => sse(untilApproval.slice(4));
  fireEvent.click(button);
  await screen.findByText("The agent asks to refund $64.00");
});

it("shows the server's own words when a limit is reached", async () => {
  answers["POST /v1/tickets/t-1/run"] = () =>
    Response.json({ error: { code: "rate_limited", message: "Daily limit reached." } }, { status: 429 });
  render(<Desk />);
  await startDemo();
  await waitFor(() => expect(screen.getByRole("alert").textContent).toBe("Daily limit reached."));
});

it("lets the visitor retry when the demo cannot be loaded", async () => {
  const working = answers["GET /v1/shop"];
  answers["GET /v1/shop"] = () => Response.json({}, { status: 500 });
  render(<Desk />);
  const retry = await screen.findByText("Try again");
  answers["GET /v1/shop"] = working;
  fireEvent.click(retry);
  await screen.findByText("Try demo");
});

it("replaces an expired session once, without bothering the visitor", async () => {
  localStorage.setItem("agentdesk.session", "old");
  answers["GET /v1/shop"] = () =>
    sent.at(-1)?.token === "old"
      ? Response.json({ error: { code: "session_expired", message: "" } }, { status: 401 })
      : Response.json(shop);
  render(<Desk />);
  await screen.findByText("Try demo");
  expect(localStorage.getItem("agentdesk.session")).toBe("token-1");
});

it("starts over as a new visitor", async () => {
  render(<Desk />);
  await startDemo();
  await screen.findByText("The agent asks to refund $64.00");
  answers["GET /v1/tickets"] = () => Response.json([]);
  const button = screen.getByText("Start over");
  await waitFor(() => expect(button).toHaveProperty("disabled", false));
  fireEvent.click(button);
  await waitFor(() => expect(screen.queryByText(/The agent asks/)).toBeNull());
  await waitFor(() =>
    expect(sent.filter(({ path }) => path === "POST /v1/sessions")).toHaveLength(2),
  );
});

it("ignores events it cannot place, such as an empty stream", async () => {
  answers["POST /v1/tickets/t-1/run"] = () => sse([]);
  answers["GET /v1/runs/r-1/trace"] = () =>
    Response.json({ ticket, events: [event("run_stopped", null, { message: "Stopped" })] });
  render(<Desk />);
  await startDemo();
  await screen.findByText("Continue the run");
});
