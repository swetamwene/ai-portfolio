import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ingestAll, listDocuments } from "../lib/api";

const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers });
const failure = (status: number, code: string, retryAfter?: string) =>
  json(
    { error: { code, message: code } },
    status,
    retryAfter ? { "Retry-After": retryAfter } : {},
  );

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  localStorage.clear();
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("session", () => {
  it("replaces an expired session once and retries", async () => {
    localStorage.setItem("documind.session", "old");
    fetchMock
      .mockResolvedValueOnce(failure(401, "session_expired"))
      .mockResolvedValueOnce(json({ token: "new" }, 201))
      .mockResolvedValueOnce(json([]));
    expect(await listDocuments()).toEqual([]);
    const headers = fetchMock.mock.calls[2][1]?.headers as Headers;
    expect(headers.get("X-Session-Token")).toBe("new");
  });

  it("creates one session for parallel first requests", async () => {
    fetchMock.mockImplementation(async (url) =>
      String(url).endsWith("/v1/sessions") ? json({ token: "t" }, 201) : json([]),
    );
    await Promise.all([listDocuments(), listDocuments()]);
    const created = fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/v1/sessions"));
    expect(created).toHaveLength(1);
  });
});

describe("ingestAll", () => {
  const doc = (status: string, chunks_done: number) => json({ status, chunks_done });
  const noWait = () => Promise.resolve();

  beforeEach(() => localStorage.setItem("documind.session", "t"));

  it("loops until ready, waiting out a short limit", async () => {
    fetchMock
      .mockResolvedValueOnce(doc("processing", 40))
      .mockResolvedValueOnce(failure(429, "model_rate_limited", "60"))
      .mockResolvedValueOnce(doc("ready", 80));
    const seen: number[] = [];
    const waits: number[] = [];
    await ingestAll("d", (d) => seen.push(d.chunks_done), (s) => waits.push(s), noWait);
    expect(seen).toEqual([40, 80]);
    expect(waits).toEqual([60]);
  });

  it("gives up at once on a daily limit", async () => {
    fetchMock.mockResolvedValueOnce(failure(429, "rate_limited", "40000"));
    await expect(ingestAll("d", () => {}, () => {}, noWait)).rejects.toThrow("rate_limited");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
