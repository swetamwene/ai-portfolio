"use client";

import { motion } from "motion/react";
import type { ChangeEvent } from "react";

import type { Doc } from "../lib/types";

type Props = {
  documents: Doc[];
  busyId: string | null; // the document being ingested
  uploading: boolean;
  notice: string;
  onUpload: (file: File) => void;
  onResume: (id: string) => void;
};

export function Documents({ documents, busyId, uploading, notice, onUpload, onResume }: Props) {
  const busy = uploading || busyId !== null;

  function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ""; // so the same file can be chosen again
    if (file) onUpload(file);
  }

  return (
    <section aria-label="Your documents">
      <h2 className="font-serif text-xl">Your documents</h2>
      <label
        className={`mt-2 block rounded border-2 border-dashed border-ink p-4 text-center focus-within:ring-4 focus-within:ring-marker ${
          busy ? "opacity-40" : "cursor-pointer hover:bg-paper-deep"
        }`}
      >
        {uploading ? "Uploading…" : "Choose a PDF, TXT or MD file (up to 4 MB)"}
        <input
          type="file"
          accept=".pdf,.txt,.md"
          disabled={busy}
          onChange={choose}
          className="sr-only"
        />
      </label>
      <p className="mt-2 text-xs text-ink-soft">
        Do not upload personal or confidential files: the free model tier may use their text.
        Files are deleted after about a day.
      </p>
      {notice && (
        <p role="alert" className="mt-2 text-sm text-red-800">
          {notice}
        </p>
      )}

      {documents.length === 0 && <p className="mt-3 text-sm text-ink-soft">No documents yet.</p>}
      <ul className="mt-3 space-y-3">
        {documents.map((doc) => (
          <li key={doc.id} className="rounded border border-rule bg-white p-3 text-sm">
            <p className="break-all font-bold">{doc.name}</p>
            <p>{describe(doc, doc.id === busyId)}</p>
            {doc.chunks_total !== null && doc.status !== "failed" && <Chunks doc={doc} />}
            {(doc.status === "pending" || doc.status === "processing") && !busy && (
              <button type="button" onClick={() => onResume(doc.id)} className="mt-1 underline">
                Resume processing
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function describe(doc: Doc, working: boolean): string {
  if (doc.status === "failed") return doc.error ?? "Could not be processed.";
  if (doc.status === "ready") return `Ready: ${doc.pages} page(s), ${doc.chunks_total} passages.`;
  if (doc.status === "processing") return `${doc.chunks_done} of ${doc.chunks_total} passages.`;
  return working ? "Reading the file…" : "Waiting to be processed.";
}

/** One tile per chunk; a tile fills only once that chunk is stored. */
function Chunks({ doc }: { doc: Doc }) {
  return (
    <div
      role="progressbar"
      aria-label={`Passages stored for ${doc.name}`}
      aria-valuenow={doc.chunks_done}
      aria-valuemax={doc.chunks_total ?? 0}
      className="mt-2 flex flex-wrap gap-0.5"
    >
      {Array.from({ length: doc.chunks_total ?? 0 }, (_, i) => (
        <motion.span
          key={i}
          initial={false}
          animate={{ scale: i < doc.chunks_done ? 1 : 0.6 }}
          className={`h-3 w-2 rounded-xs border border-ink ${i < doc.chunks_done ? "bg-marker" : ""}`}
        />
      ))}
    </div>
  );
}
