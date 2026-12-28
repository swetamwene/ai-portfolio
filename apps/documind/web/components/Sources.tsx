"use client";

import { motion, useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";

import type { Candidate } from "../lib/types";

type Props = { candidates: Candidate[]; active: number | null };

/**
 * The passages the search found. They first appear in vector-similarity order, then move
 * to the merged order: both orders are the real ranks sent by the API.
 */
export function Sources({ candidates, active }: Props) {
  const reduced = useReducedMotion();
  const [merged, setMerged] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setMerged(true), 900);
    return () => clearTimeout(timer);
  }, []);

  if (candidates.length === 0) return null;
  const showMerged = merged || Boolean(reduced);
  const byVector = [...candidates].sort(
    (a, b) => (a.vector_rank ?? Infinity) - (b.vector_rank ?? Infinity),
  );
  const ordered = (showMerged ? candidates : byVector).slice(0, 10);

  return (
    <section aria-label="Retrieved passages">
      <h2 className="font-serif text-xl">Passages</h2>
      <p className="mb-2 text-sm text-ink-soft">
        {showMerged
          ? "Merged order: meaning (vector) and keywords (full text) combined."
          : "Ordered by vector similarity…"}
      </p>
      <ol className="space-y-2">
        {ordered.map((c) => (
          <motion.li
            layout
            key={c.chunk_id}
            data-source={c.source_id ?? undefined}
            className={`rounded border p-3 ${
              c.source_id === null
                ? "border-dashed border-rule text-ink-soft"
                : "border-rule bg-white shadow-sm"
            } ${c.source_id !== null && c.source_id === active ? "ring-4 ring-marker" : ""}`}
          >
            <p className="flex flex-wrap gap-x-3 text-xs">
              {c.source_id !== null && <strong>[{c.source_id}]</strong>}
              <span className="break-all">
                {c.document}, page {c.page}
              </span>
              <span>vector #{c.vector_rank ?? "none"}</span>
              <span>keyword #{c.text_rank ?? "none"}</span>
              <span>similarity {c.similarity.toFixed(2)}</span>
            </p>
            {c.text ? (
              <p className="mt-1 max-h-32 overflow-auto whitespace-pre-wrap text-sm">{c.text}</p>
            ) : (
              <p className="mt-1 text-sm">Found, but not sent to the model.</p>
            )}
          </motion.li>
        ))}
      </ol>
    </section>
  );
}
