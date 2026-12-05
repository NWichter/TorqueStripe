"use client";

import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { userHeaders } from "./user";

type Layer = { type: string; thickness_mm: number | null };
export type Project = {
  id: string;
  name: string;
  demo: boolean;
  location: string;
  building_type: string;
  roof: { deck: Layer; insulation: Layer; membrane: Layer };
  planner: string;
  notes: string;
  created: string;
  notes_count: number;
  context?: string;
};
export type Note = { id: string; text: string; author: string; created: string; created_at?: string; former?: boolean; simulated?: boolean };
export type Case = {
  id: string;
  question: string;
  answer: string;
  rating: "up" | "down";
  comment: string;
  corrected: boolean;
  issue: boolean;
  status: "reported" | "confirmed";
  project_name: string | null;
  date: string;
  confirmed_date?: string | null;
  reported_by?: string;
  confirmed_by?: string | null;
  reported_by_former?: boolean;
  confirmed_by_former?: boolean;
  withdrawn_by?: string | null;
};
export type Draft = { id: string; text: string; question: string; author: string; created: string; project_name: string | null };
export type Knowledge = {
  drafts: Draft[];
  history: { id: string; question: string; status: string; rating: string | null }[]; reported: Case[]; confirmed: Case[]; open_issues: Case[] };
export type Secondary = {
  kind: "note" | "case";
  id: string;
  label: string;
  text: string;
  question?: string | null;
  date: string;
  by?: string | null;
  former?: boolean;
  project?: { id: string; name: string } | null;
  used_as_answer: boolean;
  note: string;
};
export type ProjectUsed = { id: string; name: string; demo: boolean; context: string };

const PKEY = "aiv-project";
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((f) => f());
const subscribe = (cb: () => void) => {
  listeners.add(cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
};
const readLS = (k: string) => {
  try {
    return localStorage.getItem(k) ?? "";
  } catch {
    return "";
  }
};

export function useProjectId(): [string, (id: string) => void] {
  const id = useSyncExternalStore(subscribe, () => readLS(PKEY), () => "");
  return [id, (v) => {
    try {
      if (v) localStorage.setItem(PKEY, v);
      else localStorage.removeItem(PKEY);
    } catch {}
    emit();
  }];
}

export function useProjects(version = 0): Project[] {
  const [items, setItems] = useState<Project[]>([]);
  useEffect(() => {
    fetch("/api/projects")
      .then((r) => (r.ok ? r.json() : { items: [] }))
      .then((d) => setItems(d.items ?? []))
      .catch(() => {});
  }, [version]);
  return items;
}

export function buildup(p: Project): string {
  const l = (x: Layer) => (x.type ? `${x.type}${x.thickness_mm != null ? ` ${x.thickness_mm} mm` : ""}` : "");
  return [l(p.roof.deck), l(p.roof.insulation), l(p.roof.membrane)].filter(Boolean).join(", ");
}

export function useProjectData(id: string, version: number) {
  const [project, setProject] = useState<Project | null>(null);
  const [notes, setNotes] = useState<Note[]>([]);
  const [knowledge, setKnowledge] = useState<Knowledge | null>(null);
  const load = useCallback(async () => {
    if (!id) return;
    try {
      const [p, n, k] = await Promise.all([fetch(`/api/projects/${id}`), fetch(`/api/projects/${id}/notes`), fetch(`/api/projects/${id}/knowledge`)]);
      if (p.ok) setProject(await p.json());
      if (n.ok) setNotes((await n.json()).items);
      if (k.ok) setKnowledge(await k.json());
    } catch {}
  }, [id]);
  useEffect(() => {
    setProject(null);
    setNotes([]);
    setKnowledge(null);
    load();
  }, [load, version]);
  return { project: id ? project : null, notes: id ? notes : [], knowledge: id ? knowledge : null, reload: load };
}

export async function authed(method: string, url: string, body?: unknown): Promise<Response> {
  return fetch(url, { method, headers: { "Content-Type": "application/json", ...userHeaders() }, body: body === undefined ? undefined : JSON.stringify(body) });
}

/** ~600 ms motion: a small note flies from `from` into the project button. */
export function flyNote(from: Element | null) {
  const to = document.getElementById("proj-anchor");
  if (!from || !to || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
  const a = from.getBoundingClientRect();
  const b = to.getBoundingClientRect();
  const el = document.createElement("div");
  el.className = "flynote";
  el.setAttribute("aria-hidden", "true");
  document.body.appendChild(el);
  const x0 = a.left + a.width / 2 - 14;
  const y0 = a.top + a.height / 2 - 18;
  const dx = b.left + b.width / 2 - 14 - x0;
  const dy = b.top + b.height / 2 - 18 - y0;
  const anim = el.animate(
    [
      { transform: `translate(${x0}px, ${y0}px) scale(1) rotate(-6deg)`, opacity: 0 },
      { transform: `translate(${x0}px, ${y0 - 18}px) scale(1.15) rotate(-3deg)`, opacity: 1, offset: 0.25 },
      { transform: `translate(${x0 + dx}px, ${y0 + dy}px) scale(0.35) rotate(8deg)`, opacity: 0.2 },
    ],
    { duration: 600, easing: "cubic-bezier(0.5, 0, 0.3, 1)", fill: "forwards" },
  );
  anim.onfinish = () => {
    el.remove();
    to.animate([{ transform: "scale(1)" }, { transform: "scale(1.08)", boxShadow: "0 0 0 4px var(--hl-soft)" }, { transform: "scale(1)" }], { duration: 300 });
  };
  return true;
}
