import { STEPS } from "../lib/layout";
import { addUp, tellStory, type Visit } from "../lib/story";
import type { ModelCall, RunEvent } from "../lib/types";

const TONES = { good: "text-go", bad: "text-stop", wait: "text-caution" };

const dollars = (cost: number | null) => (cost === null ? "price unknown" : `$${cost.toFixed(5)}`);

function CallNumbers({ call }: { call: ModelCall }) {
  return (
    <span className="whitespace-nowrap text-sm tabular-nums text-ink-soft">
      {(call.tokens_in + call.tokens_out).toLocaleString("en-US")} tokens,{" "}
      {(call.latency_ms / 1000).toFixed(1)} s, {dollars(call.cost_usd)}
    </span>
  );
}

function VisitRow({ visit }: { visit: Visit }) {
  return (
    <li className="border-t border-panel-deep py-3 first:border-t-0">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h3 className="font-plate text-xl font-semibold">{STEPS[visit.node]?.name ?? "End"}</h3>
        {visit.calls.map((call, index) => (
          <CallNumbers key={index} call={call} />
        ))}
      </div>
      <ul className="mt-1 space-y-0.5">
        {visit.lines.map((line) => (
          <li key={line.key} className={line.tone && `font-medium ${TONES[line.tone]}`}>
            {line.text}
          </li>
        ))}
      </ul>
      {visit.raw.length > 0 && (
        <details className="mt-1 text-sm">
          <summary className="cursor-pointer text-ink-soft hover:text-ink">Saved events</summary>
          <pre className="mt-2 max-h-72 overflow-auto rounded-md bg-ink p-3 text-xs leading-relaxed text-sheet">
            {visit.raw.map((event) => JSON.stringify(event, null, 1)).join("\n")}
          </pre>
        </details>
      )}
    </li>
  );
}

export function TraceLog({ events }: { events: RunEvent[] }) {
  const visits = tellStory(events);
  const totals = addUp(events);
  return (
    <section aria-label="Trace" className="rounded-xl bg-sheet p-5">
      <h2 className="font-plate text-2xl font-semibold">What the agent did</h2>
      {visits.length === 0 ? (
        <p className="mt-2 text-ink-soft">Each step will be listed here as it happens.</p>
      ) : (
        <>
          <ol className="mt-2">
            {visits.map((visit) => (
              <VisitRow key={visit.key} visit={visit} />
            ))}
          </ol>
          <p className="mt-2 border-t-2 border-ink pt-3 tabular-nums">
            <strong className="font-semibold">{dollars(totals.cost)}</strong> for this ticket:{" "}
            {totals.calls} model {totals.calls === 1 ? "call" : "calls"},{" "}
            {totals.tokens.toLocaleString("en-US")} tokens, {totals.seconds.toFixed(1)} s of model
            time.
          </p>
          <p className="mt-1 text-sm text-ink-soft">
            The cost is what Google&apos;s paid tier would charge. This demo runs on the free tier.
          </p>
        </>
      )}
    </section>
  );
}
