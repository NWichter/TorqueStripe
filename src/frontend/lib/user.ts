"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

type DemoUser = { id: string; name: string; role: string; engineer?: boolean };
const KEY = "aiv-demo-user";
const listeners = new Set<() => void>();
const read = () => {
  try {
    return localStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
};
const subscribe = (cb: () => void) => {
  listeners.add(cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
};

function currentUserId(): string {
  return typeof window === "undefined" ? "" : read();
}

export function useUserId(): [string, (id: string) => void] {
  const id = useSyncExternalStore(subscribe, read, () => "");
  return [id, (v) => {
    try {
      if (v) localStorage.setItem(KEY, v);
      else localStorage.removeItem(KEY);
    } catch {}
    listeners.forEach((f) => f());
  }];
}

export function useDemoUsers(): DemoUser[] {
  const [items, setItems] = useState<DemoUser[]>([]);
  useEffect(() => {
    fetch("/api/users")
      .then((r) => (r.ok ? r.json() : { items: [] }))
      .then((d) => setItems(d.items ?? []))
      .catch(() => {});
  }, []);
  return items;
}

export function useCurrentUser(): { user: DemoUser | null; signedIn: boolean } {
  const [id] = useUserId();
  const users = useDemoUsers();
  const user = users.find((u) => u.id === id) ?? null;
  return { user, signedIn: !!user };
}

export function userHeaders(): Record<string, string> {
  const id = currentUserId();
  return id ? { "X-Demo-User": id } : {};
}
