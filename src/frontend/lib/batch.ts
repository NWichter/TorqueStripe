import type { Source } from "./types";

export type BatchQ = { id: string; question: string; input_error?: string };
export type BatchItem = BatchQ & {
  status: "queued" | "running" | "done" | "error";
  outcome: "" | "answer" | "no_answer" | "clarify" | "no_question" | "error";
  answer: string;
  answer_cited?: string;
  reason: string;
  sources: string;
  source_list: Source[];
  evidence: string;
  evidence_reasons?: string[];
  confidence?: string;
  confidence_level?: "high" | "medium" | "low" | "";
  start_timestamp?: string;
  end_timestamp?: string;
  response_time_s: number | null;
  retries: number;
  model: string;
  error: string;
};
type BatchSummary = { n: number; answered: number; median_s: number | null; max_s: number | null; outcomes: Record<string, number> };
export type BatchJob = {
  id: string;
  created: number;
  state: "queued" | "running" | "done" | "error" | "cancelled" | "interrupted";
  source_format: string;
  items: BatchItem[];
  summary: BatchSummary;
  summary_line: string;
  error?: string;
};

export const MAX_Q = 200;
export const JOB_KEY = "ts-batch-job";
export const FORMATS: [string, string][] = [
  ["sfs", "SFS CSV"],
  ["json", "JSON"],
  ["xlsx", "XLSX"],
  ["csv", "Full CSV"],
];
