"use client";

import { useEffect, useState } from "react";

type Item = { id: number; text: string };
const subs = new Set<(t: string) => void>();

export function toast(text: string) {
  subs.forEach((f) => f(text));
}

export function Toaster() {
  const [items, setItems] = useState<Item[]>([]);
  useEffect(() => {
    let n = 0;
    const f = (text: string) => {
      const id = ++n;
      setItems((x) => [...x, { id, text }]);
      setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 2200);
    };
    subs.add(f);
    return () => void subs.delete(f);
  }, []);
  return (
    <div className="toasts" role="status" aria-live="polite">
      {items.map((i) => (
        <div key={i.id} className="toast">{i.text}</div>
      ))}
    </div>
  );
}
