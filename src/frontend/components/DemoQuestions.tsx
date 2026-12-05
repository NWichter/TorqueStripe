"use client";

import { useEffect, useId, useState } from "react";
import data from "../lib/demo-questions.json";
import { demoT } from "../lib/i18n-demo";
import { useLang } from "../lib/i18n";
import "./demo.css";

const DEMO_KEY = "ts-demo";

// ?demo=1 on any page (e.g. the start page, opened from the pitch) switches demo mode on for the session; ?demo=0 off.
export function rememberDemoParam(): boolean {
  let on = false;
  try {
    const p = new URLSearchParams(window.location.search);
    for (const [k, v] of p) {
      if (k.toLowerCase() !== "demo") continue;
      if (v === "1") sessionStorage.setItem(DEMO_KEY, "1");
      if (v === "0") sessionStorage.removeItem(DEMO_KEY);
    }
    on = sessionStorage.getItem(DEMO_KEY) === "1";
  } catch {}
  return on;
}

export function useDemoMode(): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => setOn(rememberDemoParam()), []);
  return on;
}

export default function DemoQuestions({ onPick, disabled, variant }: { onPick: (q: string) => void; disabled?: boolean; variant: "rail" | "inline" }) {
  const [lang] = useLang();
  const id = useId();
  const [value, setValue] = useState("");
  return (
    <div className={`demoq demoq-${variant}`}>
      <label htmlFor={id}>{demoT(lang, "label")}</label>
      <select
        id={id}
        className="ctl"
        value={value}
        disabled={disabled}
        aria-describedby={`${id}-h`}
        onChange={(e) => {
          const q = e.target.value;
          setValue("");
          if (q) onPick(q);
        }}
      >
        <option value="">{demoT(lang, "placeholder")}</option>
        {data.questions.map((x, i) => (
          <option key={x.id} value={x.q}>{`${i + 1}. ${x.q}`}</option>
        ))}
      </select>
      <span id={`${id}-h`} className="demoq-hint">{demoT(lang, "hint")}</span>
    </div>
  );
}
