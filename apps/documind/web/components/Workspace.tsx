"use client";

import { MotionConfig } from "motion/react";
import { useCallback, useEffect, useState } from "react";

import { ingestAll, listDocuments, uploadFile } from "../lib/api";
import { DEMO_QUESTIONS } from "../lib/demo";
import type { Doc } from "../lib/types";
import { AskPanel } from "./AskPanel";
import { DemoDocuments } from "./DemoDocuments";
import { Documents } from "./Documents";

export function Workspace() {
  const [documents, setDocuments] = useState<Doc[] | null>(null); // null: still loading
  const [loadError, setLoadError] = useState("");
  const [notice, setNotice] = useState("");
  const [uploading, setUploading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [demo, setDemo] = useState(false);

  const refresh = useCallback(
    () =>
      listDocuments().then(
        (found) => {
          setDocuments(found);
          setLoadError("");
        },
        (error: Error) => setLoadError(error.message),
      ),
    [],
  );

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const update = (doc: Doc) =>
    setDocuments((all) => (all ?? []).map((d) => (d.id === doc.id ? doc : d)));

  async function process(id: string) {
    setBusyId(id);
    setNotice("");
    try {
      await ingestAll(id, update, (seconds) =>
        setNotice(`Waiting ${seconds} s for a limit to reset, then continuing.`),
      );
      setNotice("");
    } catch (error) {
      setNotice((error as Error).message);
    } finally {
      setBusyId(null);
      await refresh();
    }
  }

  async function upload(file: File) {
    setNotice("");
    setUploading(true);
    let id: string;
    try {
      id = await uploadFile(file);
    } catch (error) {
      setNotice((error as Error).message);
      return;
    } finally {
      setUploading(false);
    }
    await refresh();
    await process(id);
  }

  const own = (documents ?? []).filter((d) => !d.is_demo);
  const demos = (documents ?? []).filter((d) => d.is_demo);
  const searchable = demo ? demos : own;

  return (
    <MotionConfig reducedMotion="user">
      <main className="mx-auto max-w-6xl px-4 py-8">
        <header className="mb-8 border-b-2 border-ink pb-4">
          <h1 className="font-serif text-4xl">
            <span className="bg-marker px-1">DocuMind</span>
          </h1>
          <p className="mt-2">
            Ask your documents. Every answer points to its passage, or says it is not there.
          </p>
          <button
            type="button"
            disabled={demos.length === 0}
            onClick={() => setDemo((on) => !on)}
            className="mt-3 rounded border border-ink px-3 py-1 font-bold bg-marker disabled:bg-transparent disabled:opacity-40"
          >
            {demo ? "Use my own documents" : "Try demo"}
          </button>
          {documents !== null && demos.length === 0 && (
            <span className="ml-2 text-sm text-ink-soft">Demo documents are not loaded yet.</span>
          )}
        </header>

        {loadError ? (
          <div role="alert" className="rounded border border-red-700 p-3">
            <p>{loadError}</p>
            <button type="button" onClick={() => void refresh()} className="underline">
              Try again
            </button>
          </div>
        ) : documents === null ? (
          <p role="status">Loading…</p>
        ) : (
          <div className="grid gap-8 md:grid-cols-[18rem_1fr]">
            {demo ? (
              <DemoDocuments documents={demos} />
            ) : (
              <Documents
                documents={own}
                busyId={busyId}
                uploading={uploading}
                notice={notice}
                onUpload={upload}
                onResume={process}
              />
            )}
            <AskPanel
              key={String(demo)}
              demo={demo}
              examples={demo ? DEMO_QUESTIONS : []}
              canAsk={searchable.some((d) => d.status === "ready")}
            />
          </div>
        )}
      </main>
    </MotionConfig>
  );
}
