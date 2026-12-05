type DebugCheck = { name: string; result: string; detail: string };
type DebugCall = { purpose: string; model: string; ms: number; input_tokens: number; output_tokens: number; ok: boolean };

export type Debug = {
  model: string;
  language?: { detected: string; answer: string; source: string; ms: number };
  queries?: { original?: string; effective?: string; parts?: string[]; translations?: (string | null)[]; message?: string; standalone?: string | null };
  retrieval: { id: string; title: string; locator: string; score: number; doc_type?: string | null }[];
  passages_sent: number;
  checks: DebugCheck[];
  evidence_reasons: string[];
  timings_ms?: Record<string, number>;
  tokens?: { input: number; output: number };
  apertus_calls: number;
  calls: DebugCall[];
};
