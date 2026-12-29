import { act, cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { Board } from "../components/Board";
import { readBoard } from "../lib/board";
import { afterApproval, untilApproval } from "./events";

beforeEach(() => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(private report: (entries: object[]) => void) {}
      observe(target: Element) {
        this.report([{ target, contentRect: { width: 1100, height: 340 } }]);
      }
      unobserve() {}
      disconnect() {}
    },
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// React Flow hides steps whose size it does not know. The board once went blank this way,
// exactly when the approval was requested.
it("keeps every step and track visible after each event", async () => {
  const events = [...untilApproval, ...afterApproval];
  const view = render(<Board board={readBoard([])} />);
  for (let seen = 1; seen <= events.length; seen++) {
    await act(async () => view.rerender(<Board board={readBoard(events.slice(0, seen))} />));
    const steps = [...view.container.querySelectorAll<HTMLElement>(".react-flow__node")];
    expect(steps).toHaveLength(8);
    expect(steps.filter((step) => step.style.visibility === "hidden")).toEqual([]);
    expect(view.container.querySelectorAll(".react-flow__edge")).toHaveLength(12);
  }
});
