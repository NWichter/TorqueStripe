import type { Source } from "./types";

type Ref = { chunk_id: string; page: number | null; title: string; file: string; locator: string; highlight: string };
export type Dim = { value: number; ref: Ref };
export type Buildup = {
  insulation: number;
  membrane: number | null;
  deck: string | null;
  setting_depth: (Dim & { substrate: string }) | null;
};
export type ParamSpec = {
  kind: "fastener" | "sleeve";
  code: string;
  family: string;
  title: string;
  version?: string | null;
  length: Dim;
  diameter: Dim;
  head: Dim | null;
  thread_length: Dim | null;
  drive: string | null;
  tip: string | null;
  buildup: Buildup | null;
};
export type ModelDoc = { id: string; title: string; format: string; size: number; product_codes: string[]; source: string };
export type ModelTarget = { type: "param"; spec: ParamSpec } | { type: "file"; doc: ModelDoc };

export function refToSource(r: Ref): Source {
  return { id: "3D", title: r.title, file: r.file, locator: r.locator, quote: "", chunk_id: r.chunk_id, page: r.page, kind: "pdf", highlight: r.highlight };
}

export async function fetchSpec(texts: string[]): Promise<ParamSpec | null> {
  try {
    const r = await fetch("/api/models3d/spec", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ texts }) });
    return r.ok ? ((await r.json()).spec ?? null) : null;
  } catch {
    return null;
  }
}

export async function fetchModels(match = ""): Promise<ModelDoc[]> {
  try {
    const r = await fetch(`/api/models3d${match ? `?match=${encodeURIComponent(match)}` : ""}`);
    return r.ok ? (await r.json()).models ?? [] : [];
  } catch {
    return [];
  }
}

export function webglOk(): boolean {
  try {
    const c = document.createElement("canvas");
    return Boolean(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}

export const reducedMotion = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
