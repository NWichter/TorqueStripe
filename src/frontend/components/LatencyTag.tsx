"use client";

import { useLang } from "../lib/i18n";
import { latencyText } from "../lib/i18n-demo";
import "./demo.css";

export default function LatencyTag({ ms, cached, rule }: { ms: number; cached?: boolean; rule?: boolean }) {
  const [lang] = useLang();
  if (typeof ms !== "number") return null;
  return <span className="lat muted">{latencyText(lang, ms, { cached, rule })}</span>;
}
