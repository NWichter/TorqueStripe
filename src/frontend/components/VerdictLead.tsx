"use client";

import { useT, type Key } from "../lib/i18n";
import type { ChatResponse } from "../lib/chat";
import "./verdict.css";

/** Short verdict before the answer text of a yes/no question; nothing when the backend set none. */
export default function VerdictLead({ res }: { res: Pick<ChatResponse, "verdict" | "verdict_basis"> }) {
  const { t } = useT();
  const { verdict, verdict_basis: basis } = res;
  if (!verdict) return null;
  const key = verdict === "no" && basis === "catalogue" ? "not_intended" : verdict;
  return (
    <p className={`verdict ${key}`}>
      <span className="sr-only">{t("verdict.label")}: </span>
      <strong>{t(`verdict.${key}` as Key)}</strong>
    </p>
  );
}
