import { type AnswerState, REFUSALS } from "../lib/answer";

type Props = {
  state: AnswerState;
  active: number | null;
  onActive: (source: number | null) => void;
};

export function Answer({ state, active, onActive }: Props) {
  if (state.phase === "idle") {
    return <p className="text-ink-soft">Answers appear here, with the passages they come from.</p>;
  }
  if (state.phase === "searching") {
    return <p role="status">Searching the passages…</p>;
  }
  if (state.phase === "refused" && state.reason) {
    return (
      <div role="status" className="rounded border-l-4 border-ink bg-paper-deep p-3">
        <p className="font-serif text-lg">Not found</p>
        <p>{REFUSALS[state.reason]}</p>
      </div>
    );
  }
  if (state.phase === "error") {
    return (
      <p role="alert" className="rounded border-l-4 border-red-700 bg-red-50 p-3 text-red-900">
        {state.message}
      </p>
    );
  }
  if (state.phase === "answering") {
    // Plain text: React escapes it, so document content cannot inject markup. The model writes
    // ids as [P1]; the finished answer and the passage list say 1.
    return (
      <p aria-live="polite" className="whitespace-pre-line font-serif text-lg leading-relaxed">
        {state.draft.replace(/\[P(\d+)/g, "[$1") || "Reading the passages…"}
      </p>
    );
  }
  const uncited = state.sentences.filter((s) => s.sources.length === 0).length;
  return (
    <div>
      <p className="whitespace-pre-line font-serif text-lg leading-loose">
        {state.sentences.map((sentence, index) => {
          const text = sentence.text.replace(/\s*(\[\d+\])+/g, "");
          // The last word and the chips must not separate: a chip that wraps to the next
          // line would look like it belongs to the following sentence.
          const cut = text.lastIndexOf(" ") + 1;
          const mark =
            sentence.sources.length === 0
              ? "underline decoration-red-700 decoration-dashed underline-offset-4"
              : sentence.sources.includes(active ?? -1)
                ? "bg-marker"
                : "";
          return (
            // The API returns each list item as its own sentence: start those on a new line.
            <span key={index} className={/^[-*•]\s/.test(text) ? "block" : undefined}>
              <span className={mark}>{text.slice(0, cut)}</span>
              <span className="whitespace-nowrap" data-sentence={index}>
                <span className={mark}>{text.slice(cut)}</span>
                {sentence.sources.map((source) => (
                  <button
                    key={source}
                    type="button"
                    aria-label={`Show source ${source}`}
                    onClick={() => onActive(source)}
                    onMouseEnter={() => onActive(source)}
                    onFocus={() => onActive(source)}
                    className="mx-0.5 rounded bg-marker px-1 align-super font-sans text-xs font-bold"
                  >
                    {source}
                  </button>
                ))}
                {sentence.sources.length === 0 && (
                  <span className="mx-1 rounded border border-red-700 px-1 align-middle font-sans text-xs text-red-800">
                    no source
                  </span>
                )}
              </span>{" "}
            </span>
          );
        })}
      </p>
      {uncited > 0 && (
        <p className="mt-2 text-sm text-red-800">
          {uncited} of {state.sentences.length} sentences cite no passage. Do not rely on them.
        </p>
      )}
    </div>
  );
}
