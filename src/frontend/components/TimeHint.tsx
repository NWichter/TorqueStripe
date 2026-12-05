"use client";

import { useEffect, useState } from "react";
import { useT } from "../lib/i18n";
import "./ux.css";

type Estimate = { median_s: number; p90_s: number; n: number } | null;
let cached: Promise<Estimate> | null = null;

export default function TimeHint({ startedAt }: { startedAt: number }) {
  const { t } = useT();
  const [est, setEst] = useState<Estimate>(null);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    cached = fetch("/api/timing-estimate")
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null);
    cached.then(setEst);
    const i = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(i);
  }, []);
  const elapsed = (now - startedAt) / 1000;
  if (!est || elapsed < 2) return null;
  return (
    <p className="timehint" role="status">
      {elapsed > est.p90_s ? t("time.slow") : t("time.usually", { n: Math.max(1, Math.round(est.median_s)) })}
    </p>
  );
}
