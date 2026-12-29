import { readEvents } from "./sse";
import type { Decision, NewTicket, RunEvent, Shop, Ticket, Trace } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const TOKEN_KEY = "agentdesk.session";

export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

async function toError(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => null);
  return new ApiError(
    body?.error?.code ?? "http_error",
    body?.error?.message ?? "The server could not complete the request.",
  );
}

async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(API_URL + path, init);
  } catch {
    throw new ApiError("unreachable", "The server cannot be reached. Check your connection.");
  }
}

// Shared so that parallel first requests create one session, not several.
let creating: Promise<string> | null = null;

async function getToken(): Promise<string> {
  const stored = localStorage.getItem(TOKEN_KEY);
  if (stored) return stored;
  creating ??= (async () => {
    const response = await send("/v1/sessions", { method: "POST" });
    if (!response.ok) throw await toError(response);
    const { token } = await response.json();
    localStorage.setItem(TOKEN_KEY, token);
    return token as string;
  })().finally(() => {
    creating = null;
  });
  return creating;
}

/** Forget this visitor. The next request starts a new session, in which nothing is refunded. */
export const forgetSession = () => localStorage.removeItem(TOKEN_KEY);

/** A request with the session token. An expired session is replaced once, silently. */
async function request(path: string, body?: object, method = "GET"): Promise<Response> {
  for (let attempt = 0; ; attempt++) {
    const headers = new Headers({ "X-Session-Token": await getToken() });
    if (body) headers.set("Content-Type", "application/json");
    const response = await send(path, { method, headers, body: body && JSON.stringify(body) });
    if (response.ok) return response;
    const error = await toError(response);
    if (error.code !== "session_expired" || attempt > 0) throw error;
    forgetSession();
  }
}

async function* stream(path: string, body?: object): AsyncGenerator<RunEvent> {
  const response = await request(path, body, "POST");
  if (!response.body) throw new ApiError("no_stream", "The server sent no answer.");
  yield* readEvents(response.body);
}

export const getShop = async (): Promise<Shop> => (await request("/v1/shop")).json();

export const listTickets = async (): Promise<Ticket[]> => (await request("/v1/tickets")).json();

export const getTrace = async (runId: string): Promise<Trace> =>
  (await request(`/v1/runs/${runId}/trace`)).json();

export const createTicket = async (ticket: NewTicket): Promise<Ticket> =>
  (await request("/v1/tickets", ticket, "POST")).json();

/** Start a ticket's run, or continue it from its last checkpoint. */
export const runTicket = (ticketId: string) => stream(`/v1/tickets/${ticketId}/run`);

/** Save the decision. The answer is the rest of the run. */
export const decide = (approvalId: string, decision: Decision, note: string) =>
  stream(`/v1/approvals/${approvalId}`, { decision, note: note || null });
