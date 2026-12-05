"use client";

import { useCallback, useEffect, useSyncExternalStore } from "react";

type Kind = "local" | "session";
const listeners = new Map<string, Set<() => void>>();

function store(kind: Kind) {
  return kind === "local" ? localStorage : sessionStorage;
}

function usePref<T extends string>(key: string, def: T, kind: Kind, allowed?: readonly T[]): [T, (v: T) => void] {
  const subscribe = useCallback(
    (cb: () => void) => {
      const set = listeners.get(key) ?? new Set();
      set.add(cb);
      listeners.set(key, set);
      return () => void set.delete(cb);
    },
    [key],
  );
  const read = useCallback((): T => {
    try {
      const v = store(kind).getItem(key) as T | null;
      if (v && (!allowed || allowed.includes(v))) return v;
    } catch {}
    return def;
  }, [key, kind, def, allowed]);
  const value = useSyncExternalStore(subscribe, read, () => def);
  const write = useCallback(
    (v: T) => {
      try {
        store(kind).setItem(key, v);
      } catch {}
      listeners.get(key)?.forEach((f) => f());
    },
    [key, kind],
  );
  return [value, write];
}

export type Detail = "auto" | "short" | "normal" | "detailed";
export const DETAILS: readonly Detail[] = ["auto", "short", "normal"];

export function useDetail() {
  return usePref<Detail>("aiv-detail", "auto", "local", DETAILS);
}

export function useBatchDetail() {
  return usePref<Detail>("aiv-batch-detail", "normal", "local", DETAILS);
}

export function useDisclosure(): [boolean, (v: boolean) => void] {
  const [v, set] = usePref<"open" | "closed">("aiv-disclosure", "closed", "session");
  return [v === "open", (b) => set(b ? "open" : "closed")];
}

export type Theme = "auto" | "light" | "dark";
const THEMES: readonly Theme[] = ["auto", "light", "dark"];

export function useTheme(): [Theme, (v: Theme) => void] {
  const [v, set] = usePref<Theme>("aiv-theme", "auto", "local", THEMES);
  useEffect(() => {
    const el = document.documentElement;
    if (v === "auto") el.removeAttribute("data-theme");
    else el.dataset.theme = v;
  }, [v]);
  return [v, set];
}

const noop = () => () => {};

/** Stored choice wins; without one the runtime default (env SHOW_3D, via /mascot-config.js) applies. */
export function use3D(): [boolean, (v: boolean) => void] {
  const [v, set] = usePref<"on" | "off" | "">("aiv-3d", "", "local", ["on", "off"]);
  const dflt = useSyncExternalStore(noop, () => (document.documentElement.dataset.show3d === "off" ? "off" : "on"), () => "on");
  return [(v || dflt) === "on", (b) => set(b ? "on" : "off")];
}
