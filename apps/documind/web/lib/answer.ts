// The state of one question, built only from events the API really sent.
import type { AskEvent, Candidate, RefusalReason, Sentence } from "./types";

export type AnswerState = {
  phase: "idle" | "searching" | "answering" | "done" | "refused" | "error";
  candidates: Candidate[];
  draft: string; // text streamed so far
  sentences: Sentence[];
  reason: RefusalReason | null;
  message: string;
};

export const IDLE: AnswerState = {
  phase: "idle",
  candidates: [],
  draft: "",
  sentences: [],
  reason: null,
  message: "",
};

export function reduce(state: AnswerState, event: AskEvent): AnswerState {
  switch (event.event) {
    case "retrieval":
      return { ...state, phase: "answering", candidates: event.data.candidates };
    case "token":
      return { ...state, draft: state.draft + event.data.text };
    case "done":
      return { ...state, phase: "done", sentences: event.data.sentences };
    case "refused":
      // A withdrawn answer must disappear, even if some of it was already shown.
      return { ...state, phase: "refused", reason: event.data.reason, draft: "" };
    case "error":
      return { ...state, phase: "error", message: event.data.message };
  }
}

/** If the stream ends without a final event, say so rather than look finished. */
export function finish(state: AnswerState): AnswerState {
  if (state.phase === "searching" || state.phase === "answering") {
    return { ...state, phase: "error", message: "The connection dropped before the answer ended." };
  }
  return state;
}

export const REFUSALS: Record<RefusalReason, string> = {
  no_documents: "There is nothing to search yet. Add a document first.",
  weak_evidence: "Nothing in the documents is close enough to this question.",
  not_in_documents: "The documents do not contain the answer.",
  no_citations: "The answer could not be tied to a passage, so it was withdrawn.",
};
