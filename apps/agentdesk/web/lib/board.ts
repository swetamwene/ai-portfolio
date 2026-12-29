import type { Decision, RefundRequest, RunEvent } from "./types";

/** What the board shows. Read from the saved events alone, so a reload draws the same picture. */
export type Board = {
  at: string; // the step the ticket is in, or was in last
  working: boolean;
  visited: Set<string>;
  taken: string[]; // tracks used so far, in order, as "from-to"
  moving: string | null; // the track to the current step, if the ticket has only just arrived
  waiting: RefundRequest | null; // stopped at the signal until a person decides
  decision: Decision | null;
  end: "finished" | "stopped" | null;
};

export function readBoard(events: RunEvent[]): Board {
  const board: Board = {
    at: "start",
    working: false,
    visited: new Set(),
    taken: [],
    moving: null,
    waiting: null,
    decision: null,
    end: null,
  };
  let left = true; // the current step has finished, so the next one is reached by a track
  const travel = (to: string) => {
    board.moving = left ? `${board.at}-${to}` : null; // null: the same step started again
    if (board.moving) board.taken.push(board.moving);
    board.at = to;
  };
  for (const event of events) {
    switch (event.type) {
      case "step_started":
        travel(event.node as string);
        board.working = true;
        board.end = null;
        left = false;
        break;
      case "step_finished":
        board.visited.add(event.node as string);
        board.working = false;
        left = true;
        break;
      case "approval_requested":
        board.waiting = event.payload;
        board.working = false;
        break;
      case "approval_decided":
        board.waiting = null;
        board.decision = event.payload.decision;
        break;
      case "run_finished":
        travel("end");
        board.visited.add("end");
        board.working = false;
        board.end = "finished";
        break;
      case "run_stopped":
        board.working = false;
        board.moving = null;
        board.end = "stopped";
        break;
    }
  }
  return board;
}
