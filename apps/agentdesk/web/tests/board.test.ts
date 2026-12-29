import { describe, expect, it } from "vitest";

import { readBoard } from "../lib/board";
import { stepIds, TALL, trackIds, WIDE } from "../lib/layout";
import { afterApproval, afterRejection, event, request, untilApproval } from "./events";

describe("readBoard", () => {
  it("holds the ticket at the signal until a person decides", () => {
    const board = readBoard(untilApproval);
    expect(board).toMatchObject({ at: "approval", working: false, waiting: request, end: null });
    expect(board.visited.has("refund")).toBe(false);
  });

  it("goes through refund only when approved", () => {
    const approved = readBoard([...untilApproval, ...afterApproval]);
    expect(approved.waiting).toBeNull();
    expect(approved.taken).toContain("approval-refund");
    expect(approved).toMatchObject({ at: "end", end: "finished", decision: "approved" });

    const rejected = readBoard([...untilApproval, ...afterRejection]);
    expect(rejected.taken).toContain("approval-act");
    expect(rejected.visited.has("refund")).toBe(false);
  });

  it("does not travel again when a stopped step is started a second time", () => {
    const stopped = [
      event("step_started", "triage"),
      event("run_stopped", "triage", { code: "model_unavailable", message: "Busy" }),
    ];
    expect(readBoard(stopped)).toMatchObject({ at: "triage", working: false, end: "stopped" });
    const board = readBoard([...stopped, event("step_started", "triage")]);
    expect(board).toMatchObject({ working: true, moving: null, end: null });
    expect(board.taken).toEqual(["start-triage"]);
  });

  it("only uses tracks that the real graph has", () => {
    for (const events of [afterApproval, afterRejection]) {
      for (const track of readBoard([...untilApproval, ...events]).taken) {
        expect(trackIds).toContain(track);
      }
    }
  });
});

describe.each([
  ["wide", WIDE],
  ["tall", TALL],
])("the %s drawing", (_, layout) => {
  it("draws every step and track of the graph, and nothing else", () => {
    expect(Object.keys(layout.steps).sort()).toEqual([...stepIds].sort());
    expect(Object.keys(layout.tracks).sort()).toEqual([...trackIds].sort());
  });

  it("connects each track to the steps it is named after", () => {
    for (const [id, { points }] of Object.entries(layout.tracks)) {
      const [from, to] = id.split("-");
      const ends = [
        [from, points[0]],
        [to, points[points.length - 1]],
      ] as const;
      for (const [step, [x, y]] of ends) {
        const [centreX, centreY] = layout.steps[step];
        expect(Math.abs(x - centreX), `${id} at ${step}`).toBeLessThanOrEqual(62);
        expect(Math.abs(y - centreY), `${id} at ${step}`).toBeLessThanOrEqual(29);
      }
    }
  });
});
