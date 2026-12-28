"use client";

import { motion } from "motion/react";
import { type RefObject, useLayoutEffect, useState } from "react";

import type { Sentence } from "../lib/types";

type Line = { key: string; source: number; path: string };
type Props = {
  container: RefObject<HTMLElement | null>;
  sentences: Sentence[];
  active: number | null;
};

/** Curves from the line where a sentence ends to the passages it cites. Wide screens only. */
export function SourceLines({ container, sentences, active }: Props) {
  const [lines, setLines] = useState<Line[]>([]);

  useLayoutEffect(() => {
    const root = container.current;
    if (!root || typeof ResizeObserver === "undefined") return;
    const measure = () => {
      const origin = root.getBoundingClientRect();
      // Lines start at the edge of the answer column, so they never cross the text.
      const column = root.querySelector('[aria-label="Answer"]')?.getBoundingClientRect();
      if (!column) return;
      const found: Line[] = [];
      sentences.forEach((sentence, index) => {
        const from = root.querySelector(`[data-sentence="${index}"]`);
        for (const source of sentence.sources) {
          const to = root.querySelector(`[data-source="${source}"]`);
          if (!from || !to) continue;
          const boxes = from.getClientRects();
          const a = boxes[boxes.length - 1];
          const b = to.getBoundingClientRect();
          if (!a) continue;
          const x1 = column.right - origin.left;
          const y1 = a.top + a.height / 2 - origin.top;
          const x2 = b.left - origin.left;
          const y2 = b.top + 16 - origin.top;
          const mid = (x1 + x2) / 2;
          found.push({
            key: `${index}-${source}`,
            source,
            path: `M ${x1} ${y1} C ${mid} ${y1}, ${mid} ${y2}, ${x2} ${y2}`,
          });
        }
      });
      setLines(found);
    };
    // Passages may still be sliding into place, so measure again shortly after.
    const timers = [setTimeout(measure, 50), setTimeout(measure, 1400)];
    const observer = new ResizeObserver(measure);
    observer.observe(root);
    root.addEventListener("scroll", measure, true);
    return () => {
      timers.forEach(clearTimeout);
      observer.disconnect();
      root.removeEventListener("scroll", measure, true);
    };
  }, [container, sentences]);

  return (
    <svg aria-hidden className="pointer-events-none absolute inset-0 hidden h-full w-full lg:block">
      {lines.map((line) => (
        <motion.path
          key={line.key}
          d={line.path}
          fill="none"
          stroke="currentColor"
          strokeWidth={line.source === active ? 2.5 : 1}
          opacity={active === null || line.source === active ? 0.6 : 0.15}
          initial={{ pathLength: 0 }}
          animate={{ pathLength: 1 }}
        />
      ))}
    </svg>
  );
}
