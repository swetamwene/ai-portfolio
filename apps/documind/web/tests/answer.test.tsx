import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { Answer } from "../components/Answer";
import { type AnswerState, finish, IDLE, reduce } from "../lib/answer";

afterEach(cleanup);

const show = (state: AnswerState) =>
  render(<Answer state={state} active={null} onActive={() => {}} />);

const answering: AnswerState = { ...IDLE, phase: "answering" };

describe("Answer", () => {
  it("marks only the sentences that have no source", () => {
    const state = reduce(answering, {
      event: "done",
      data: {
        answer: "",
        citations: [1],
        sentences: [
          { text: "It boils fast [1].", sources: [1] },
          { text: "It is blue.", sources: [] },
        ],
      },
    });
    show(state);
    expect(screen.getAllByText("no source")).toHaveLength(1);
    expect(screen.getByText(/1 of 2 sentences cite no passage/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Show source 1" })).toBeTruthy();
    // Each chip is glued to its own sentence's last word, so it cannot wrap away from it.
    const chip = screen.getByRole("button", { name: "Show source 1" });
    expect(chip.parentElement?.className).toContain("whitespace-nowrap");
    expect(chip.parentElement?.textContent).toBe("fast.1");
  });

  it("starts each list item on its own line", () => {
    show({
      ...IDLE,
      phase: "done",
      sentences: [
        { text: "It does not cover:\n- water [1]", sources: [1] },
        { text: "- falls [1]", sources: [1] },
      ],
    });
    expect(screen.getByText("falls").closest(".block")?.textContent).toMatch(/^- falls/);
    expect(screen.getByText(/does not cover/).closest(".whitespace-pre-line")).toBeTruthy();
  });

  it("removes streamed text when the answer is withdrawn", () => {
    let state = reduce(answering, { event: "token", data: { text: "Made up claim." } });
    state = reduce(state, { event: "refused", data: { reason: "no_citations" } });
    show(state);
    expect(screen.queryByText("Made up claim.")).toBeNull();
    expect(screen.getByText("Not found")).toBeTruthy();
  });

  it("renders document text as text, not markup", () => {
    const { container } = show({ ...answering, draft: "<img src=x onerror=alert(1)>" });
    expect(container.querySelector("img")).toBeNull();
  });

  it("reports a stream that ends early", () => {
    show(finish({ ...answering, draft: "Half an ans" }));
    expect(screen.getByRole("alert").textContent).toMatch(/dropped/);
  });
});
