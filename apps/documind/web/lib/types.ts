// Mirrors the API's response schemas.
export type Doc = {
  id: string;
  name: string;
  status: "pending" | "processing" | "ready" | "failed";
  pages: number | null;
  chunks_done: number;
  chunks_total: number | null;
  error: string | null;
  is_demo: boolean;
};

export type Candidate = {
  chunk_id: number;
  document: string;
  page: number;
  vector_rank: number | null;
  text_rank: number | null;
  similarity: number;
  source_id: number | null; // the [n] an answer uses; null if not sent to the model
  text?: string;
};

export type Sentence = { text: string; sources: number[] };

export type RefusalReason = "no_documents" | "weak_evidence" | "not_in_documents" | "no_citations";

export type AskEvent =
  | { event: "retrieval"; data: { candidates: Candidate[] } }
  | { event: "token"; data: { text: string } }
  | { event: "done"; data: { answer: string; sentences: Sentence[]; citations: number[] } }
  | { event: "refused"; data: { reason: RefusalReason } }
  | { event: "error"; data: { code: string; message: string } };
