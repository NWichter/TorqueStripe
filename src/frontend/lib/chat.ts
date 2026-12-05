import type { AskResponse } from "./types";
import { currentLang, translate } from "./i18n";

export type ChatResponse = AskResponse & {
  standalone_question?: string | null;
  evidence?: { level: "verified" | "supported" | "limited" | "conflicting"; severity?: "major" | "minor"; reasons?: string[] };
  confidence?: string;
  confidence_level?: "high" | "medium" | "low";
  rule?: string;
  cache?: string;
  cached?: boolean;
  timings_ms?: Record<string, number>;
  project?: import("./projects").ProjectUsed;
  secondary_sources?: import("./projects").Secondary[];
  secondary_only?: boolean;
  engineer?: { suggested: boolean; reason: string | null };
};

export type Msg =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "assistant"; res?: ChatResponse; error?: string; busy?: boolean; net?: boolean };

export type Found = { title: string; locator: string; chunk_id?: string; page?: number | null; kind?: string };

export type HistoryTurn = { question: string; status: string; answer: string; titles: string[] };

export type ChatBody = {
  message: string;
  history: HistoryTurn[];
  detail?: "auto" | "short" | "normal" | "detailed";
  project_id?: string;
  fresh?: boolean;
};

export function historyOf(msgs: Msg[]): HistoryTurn[] {
  const out: HistoryTurn[] = [];
  for (let i = 0; i < msgs.length - 1; i++) {
    const u = msgs[i];
    const a = msgs[i + 1];
    const r = a.role === "assistant" ? a.res : undefined;
    if (u.role === "user" && a.role === "assistant" && r) {
      out.push({
        question: u.text,
        status: r.status,
        answer: r.answer,
        titles: [...new Set(r.sources.map((s) => s.title))].slice(0, 4),
      });
    }
  }
  return out.slice(-3);
}

export class ChatError extends Error {
  constructor(message: string, public kind?: "busy" | "network") {
    super(message);
  }
}

function parseBlock(block: string): { event: string; data: any } | null {
  let event = "message";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data += line.slice(5).trim();
  }
  if (!data) return null;
  try {
    return { event, data: JSON.parse(data) };
  } catch {
    return null;
  }
}

async function plain(body: ChatBody): Promise<ChatResponse> {
  let r: Response;
  try {
    r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new ChatError(translate(currentLang(), "err.network"), "network");
  }
  if (!r.ok) throw httpError(r);
  return r.json();
}


function httpError(r: Response): ChatError {
  const n = Number(r.headers.get("Retry-After")) || undefined;
  return new ChatError(statusText(r.status, n), r.status === 429 ? "busy" : undefined);
}

function statusText(status: number, retry?: number): string {
  const l = currentLang();
  return status === 429 ? (retry ? translate(l, "err.busy_n", { n: retry }) : translate(l, "err.busy")) : status === 503 ? translate(l, "err.unavailable") : translate(l, "err.backend", { s: status });
}

export async function sendChat(body: ChatBody, onStage: (stage: string, at: number, info?: { found?: Found[] }) => void, onDraft?: (text: string) => void): Promise<ChatResponse> {
  let sawEvent = false;
  try {
    const r = await fetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(body),
    });
    if (!r.ok) {
      if (r.status >= 500 && r.status !== 503) return plain(body);
      throw httpError(r);
    }
    if (!r.body) return plain(body);
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i: number;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const ev = parseBlock(buf.slice(0, i));
        buf = buf.slice(i + 2);
        if (!ev) continue;
        sawEvent = true;
        if (ev.event === "stage") onStage(ev.data.stage, ev.data.elapsed_ms ?? 0, ev.data);
        else if (ev.event === "draft") onDraft?.(String(ev.data.text ?? ""));
        else if (ev.event === "result") return ev.data;
        else if (ev.event === "error") throw new ChatError(ev.data.status === 502 ? translate(currentLang(), "err.llm") : statusText(ev.data.status, ev.data.retry_after), ev.data.status === 429 ? "busy" : undefined);
      }
    }
    throw new Error("stream ended");
  } catch (e) {
    if (e instanceof ChatError) throw e;
    if (sawEvent) throw new ChatError(translate(currentLang(), "err.interrupted"));
    return plain(body);
  }
}
