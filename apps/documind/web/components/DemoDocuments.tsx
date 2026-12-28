import type { Doc } from "../lib/types";

type Props = { documents: Doc[] };

/** The shared demo set. Read-only: visitors cannot add to it or change it. */
export function DemoDocuments({ documents }: Props) {
  return (
    <section aria-label="Demo documents">
      <h2 className="font-serif text-xl">Demo documents</h2>
      <p className="mt-2 text-sm text-ink-soft">
        Invented for this demo. The company and its product do not exist.
      </p>
      <ul className="mt-3 space-y-3">
        {documents.map((doc) => (
          <li key={doc.id} className="rounded border border-rule bg-white p-3 text-sm">
            <p className="break-all font-bold">{doc.name}</p>
            <p>{doc.chunks_total} passages</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
