import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Workspace } from "../components/Workspace";
import { ask, listDocuments } from "../lib/api";
import { DEMO_QUESTIONS } from "../lib/demo";
import type { Doc } from "../lib/types";

vi.mock("../lib/api", () => ({
  ask: vi.fn(),
  ingestAll: vi.fn(),
  listDocuments: vi.fn(),
  uploadFile: vi.fn(),
}));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const demoDoc: Doc = {
  id: "d1",
  name: "manual.md",
  status: "ready",
  pages: 1,
  chunks_done: 4,
  chunks_total: 4,
  error: null,
  is_demo: true,
};

describe("Try demo", () => {
  it("shows the demo documents and asks a sample question about them", async () => {
    vi.mocked(listDocuments).mockResolvedValue([demoDoc]);
    vi.mocked(ask).mockImplementation(async function* () {
      yield { event: "refused", data: { reason: "not_in_documents" } };
    });
    render(<Workspace />);
    fireEvent.click(await screen.findByRole("button", { name: "Try demo" }));
    expect(screen.getByText("manual.md")).toBeTruthy();
    expect(screen.getByText(/do not exist/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: DEMO_QUESTIONS[0] }));
    expect(await screen.findByText("Not found")).toBeTruthy();
    expect(ask).toHaveBeenCalledWith(DEMO_QUESTIONS[0], true);

    // Back to the visitor's own, empty list, with no sample questions.
    fireEvent.click(screen.getByRole("button", { name: "Use my own documents" }));
    expect(screen.getByText("No documents yet.")).toBeTruthy();
    expect(screen.queryByRole("list", { name: "Sample questions" })).toBeNull();
  });

  it("stays switched off while there are no demo documents", async () => {
    vi.mocked(listDocuments).mockResolvedValue([]);
    render(<Workspace />);
    await screen.findByText("Demo documents are not loaded yet.");
    expect(screen.getByRole("button", { name: "Try demo" }).hasAttribute("disabled")).toBe(true);
  });
});
