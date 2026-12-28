import { readEvents } from "./sse";
import type { AskEvent, Doc } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const TOKEN_KEY = "documind.session";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly retryAfter: number | null = null,
  ) {
    super(message);
  }
}

async function toError(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => null);
  const retry = response.headers.get("Retry-After");
  return new ApiError(
    response.status,
    body?.error?.code ?? "http_error",
    body?.error?.message ?? "The server could not complete the request.",
    retry ? Number(retry) : null,
  );
}

async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(API_URL + path, init);
  } catch {
    throw new ApiError(0, "unreachable", "Cannot reach the API. Is it running?");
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

/** A request with the session token. An expired session is replaced once, silently. */
async function request(path: string, init: RequestInit = {}): Promise<Response> {
  for (let attempt = 0; ; attempt++) {
    const headers = new Headers(init.headers);
    headers.set("X-Session-Token", await getToken());
    if (init.body) headers.set("Content-Type", "application/json");
    const response = await send(path, { ...init, headers });
    if (response.ok) return response;
    const error = await toError(response);
    if (error.code !== "session_expired" || attempt > 0) throw error;
    localStorage.removeItem(TOKEN_KEY);
  }
}

export async function listDocuments(): Promise<Doc[]> {
  return (await request("/v1/documents")).json();
}

/** Ask for an upload URL, then send the file straight to storage. */
export async function uploadFile(file: File): Promise<string> {
  const response = await request("/v1/uploads", {
    method: "POST",
    body: JSON.stringify({ name: file.name, size: file.size }),
  });
  const { document_id, upload_url, content_type } = await response.json();
  const put = await fetch(upload_url, {
    method: "PUT",
    headers: { "Content-Type": content_type },
    body: file,
  });
  if (!put.ok) throw new ApiError(put.status, "upload_failed", "The upload did not finish.");
  return document_id;
}

const WAITABLE = ["model_rate_limited", "already_processing", "rate_limited", "lease_lost"];
const MAX_WAITS = 5;
const sleep = (seconds: number) => new Promise((done) => setTimeout(done, seconds * 1000));

/** Call ingest until the document is finished, waiting out short limits. */
export async function ingestAll(
  id: string,
  onUpdate: (doc: Doc) => void,
  onWait: (seconds: number) => void = () => {},
  wait = sleep,
): Promise<void> {
  let waits = 0;
  for (;;) {
    try {
      const doc: Doc = await (
        await request(`/v1/documents/${id}/ingest`, { method: "POST" })
      ).json();
      onUpdate(doc);
      if (doc.status !== "processing") return;
    } catch (error) {
      const seconds = error instanceof ApiError ? (error.retryAfter ?? 10) : 0;
      // A long Retry-After means a daily limit: waiting would not help.
      const worthWaiting = error instanceof ApiError && WAITABLE.includes(error.code);
      if (!worthWaiting || seconds > 90 || ++waits > MAX_WAITS) throw error;
      onWait(seconds);
      await wait(seconds);
    }
  }
}

export async function* ask(question: string, demo: boolean): AsyncGenerator<AskEvent> {
  const response = await request("/v1/ask", {
    method: "POST",
    body: JSON.stringify({ question, demo }),
  });
  if (!response.body) throw new ApiError(0, "no_stream", "The answer did not arrive.");
  yield* readEvents(response.body);
}
