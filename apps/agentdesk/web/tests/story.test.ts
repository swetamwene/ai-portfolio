import { describe, expect, it } from "vitest";

import { addUp, tellStory } from "../lib/story";
import { afterApproval, afterRejection, event, untilApproval } from "./events";

const linesOf = (events: Parameters<typeof tellStory>[0]) =>
  tellStory(events).flatMap((visit) => visit.lines.map((line) => line.text));

describe("tellStory", () => {
  it("lists each visit to a step once, also when the step waited and started again", () => {
    const names = tellStory([...untilApproval, ...afterApproval]).map((visit) => visit.node);
    expect(names).toEqual([
      "triage",
      "retrieve",
      "retrieve",
      "act",
      "review",
      "approval",
      "refund",
      "act",
      "review",
    ]);
  });

  it("says who decided and what was paid", () => {
    expect(linesOf([...untilApproval, ...afterApproval])).toEqual(
      expect.arrayContaining([
        "Asks to refund $64.00 on O-1001",
        "The person approved it",
        "$64.00 refunded (simulated)",
      ]),
    );
    expect(linesOf([...untilApproval, ...afterRejection])).toContain(
      "The person rejected it: “Ask for a photo”",
    );
  });

  it("says so when the agent looks nothing up", () => {
    expect(linesOf(untilApproval).filter((line) => line === "Needs no more facts")).toHaveLength(1);
  });

  it("shows a refund that was already paid as not paid twice", () => {
    const again = event("refund", "refund", { status: "already_issued", amount: "$64.00" });
    expect(linesOf([event("step_started", "refund"), again])[0]).toMatch(/Not paid twice/);
  });
});

describe("addUp", () => {
  it("adds the model calls of the whole ticket", () => {
    const totals = addUp([...untilApproval, ...afterApproval]);
    expect(totals).toMatchObject({ calls: 5, tokens: 5000, seconds: 7.5 });
    expect(totals.cost).toBeCloseTo(0.001);
  });

  it("gives no total cost when the price of one call is unknown", () => {
    const unknown = { tokens_in: 1, tokens_out: 1, latency_ms: 1, cost_usd: null };
    expect(addUp([...untilApproval, event("model_call", "act", unknown)]).cost).toBeNull();
  });
});
