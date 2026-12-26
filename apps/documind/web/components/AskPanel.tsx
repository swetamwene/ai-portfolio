"use client";

import { type FormEvent, useRef, useState } from "react";

import { type AnswerState, finish, IDLE, reduce } from "../lib/answer";
import { ask } from "../lib/api";
import { Answer } from "./Answer";
import { SourceLines } from "./SourceLines";
import { Sources } from "./Sources";

type Props = { demo: boolean; canAsk: boolean };

export function AskPanel({ demo, canAsk }: Props) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<AnswerState>(IDLE);
  const [asked, setAsked] = useState(0); // restarts the passage animation per question
  const [active, setActive] = useState<number | null>(null);
  const container = useRef<HTMLDivElement>(null);
  const busy = answer.phase === "searching" || answer.phase === "answering";

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!question.trim() || busy || !canAsk) return;
    let state: AnswerState = { ...IDLE, phase: "searching" };
    setAsked((n) => n + 1);
    setActive(null);
    setAnswer(state);
    try {
      for await (const update of ask(question, demo)) {
        state = reduce(state, update);
        setAnswer(state);
      }
      setAnswer(finish(state));
    } catch (error) {
      setAnswer({ ...state, phase: "error", message: (error as Error).message });
    }
  }

  return (
    <div>
      <form onSubmit={submit} className="flex flex-col gap-2 sm:flex-row">
        <label htmlFor="question" className="sr-only">
          Your question
        </label>
        <input
          id="question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={500}
          placeholder={canAsk ? "Ask about your documents" : "Add a document to start asking"}
          className="min-w-0 flex-1 rounded border border-ink bg-white px-3 py-2"
        />
        <button
          type="submit"
          disabled={!canAsk || busy || !question.trim()}
          className="rounded bg-ink px-4 py-2 font-bold text-paper disabled:opacity-40"
        >
          {busy ? "Working…" : "Ask"}
        </button>
      </form>

      <div ref={container} className="relative mt-6 grid gap-6 lg:grid-cols-2 lg:gap-16">
        <section aria-label="Answer">
          <Answer state={answer} active={active} onActive={setActive} />
        </section>
        <Sources key={asked} candidates={answer.candidates} active={active} />
        {answer.phase === "done" && (
          <SourceLines container={container} sentences={answer.sentences} active={active} />
        )}
      </div>
    </div>
  );
}
