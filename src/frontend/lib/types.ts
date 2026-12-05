export type Source = {
  id: string;
  title: string;
  file: string;
  version?: string | null;
  doc_lang?: string | null;
  locator: string;
  quote: string;
  chunk_id?: string;
  kind?: string;
  page?: number | null;
  via?: string | null;
  highlight?: string;
  highlight_mode?: "exact" | "normalized" | "fuzzy" | "fallback";
  doc_type?: string | null;
  nearest?: boolean;
  newer_version?: { title: string; version?: string | null; locator: string } | null;
};

export type Evidence = { level: "verified" | "supported" | "limited" | "conflicting"; reasons: string[] };
export type Timings = { translate: number; retrieve: number; llm: number; validate: number; total: number };

export type Retrieved = { id: string; title: string; locator: string; score: number };

export type AskResponse = {
  status: "answer" | "no_answer" | "clarify" | "no_question";
  answer: string;
  reason?: "not_in_documents" | "out_of_scope" | "webshop_or_sap" | null;
  language?: string;
  sources: Source[];
  latency_ms: number;
  model: string;
  tokens?: { input: number; output: number };
  retrieval?: Retrieved[];
  log_id?: string;
  searched?: { doc_id?: string | null; chunk_id: string; title: string; page?: number | null }[];
  product_image?: { chunk_id: string; title: string; code: string } | null;
  evidence?: Evidence;
  verdict?: "yes" | "no" | "not_documented" | null;
  verdict_basis?: "catalogue" | "variant" | "cell" | "text" | null;
  timings_ms?: Timings;
  debug?: import("./debug").Debug;
};


export type DocCounts = { total: number; by_source: Record<string, number>; by_kind: Record<string, number>; by_status: Record<string, number>; vision: number };
export type DocEntry = { id: string; file: string; source: "bundled" | "uploaded"; kind: string | null; chunks: number; status: "indexed" | "skipped" | "failed"; reason?: string; via?: string | null };
export type IngestStatus = { state: "idle" | "running" | "done" | "error"; phase: string | null; done: number; total: number; message: string };
export type SourceMeta = { chunk_id: string; title: string; file: string; kind: string; view: "pdf" | "image" | "table" | "text"; page: number | null; pages: number | null; page_range?: [number, number] | null; locator: string; via?: string | null };
export type TableData = { sheet: string | null; header: string[]; rows: string[][]; match: number; page?: number; row_number?: number };
export type TextData = { title: string; blocks: { locator: string; text: string; current: boolean }[]; highlight: { block: number; start: number; end: number } | null };
