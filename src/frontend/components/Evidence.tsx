"use client";

import { useEffect, useState } from "react";
import type { Source, TableData } from "../lib/types";
import { DataTable, answerNumbers } from "./SourceViewer";
import { useT } from "../lib/i18n";
import { plainPlace } from "../lib/sourceLabel";

const filled = (r: string[]) => r.some((c) => c.trim());

/** A table only helps when it points at a filled row; otherwise the page crop says more. */
function helpful(d: TableData, answer: string): boolean {
  if (!d.rows?.length) return false;
  const vals = answerNumbers(answer);
  const valueRow = vals.length > 0 && d.rows.some((r) => filled(r) && r.some((c) => vals.some((v) => c.replace(",", ".").includes(v))));
  return valueRow || (d.match >= 0 && !!d.rows[d.match] && filled(d.rows[d.match]));
}

function Crop({ s, answer, open }: { s: Source; answer: string; open: (s: Source) => void }) {
  const { t } = useT();
  const [state, setState] = useState<"loading" | "ok" | "none">("loading");
  const [table, setTable] = useState<TableData | null>(null);
  const [decided, setDecided] = useState(!(s.kind === "pdf" || s.kind === "xlsx"));
  const q = new URLSearchParams({ h: s.highlight ?? "" });
  if (s.page) q.set("page", String(s.page));
  const id = encodeURIComponent(s.chunk_id!);

  useEffect(() => {
    if (s.kind === "pdf" || s.kind === "xlsx") {
      fetch(`/api/source/${id}/table?${q}`)
        .then((r) => (r.ok ? r.json() : null))
        .then((d: TableData | null) => setTable(d && helpful(d, answer) ? d : null))
        .catch(() => {})
        .finally(() => setDecided(true));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [s.chunk_id]);

  const quote = (s.highlight || s.quote || "").replace(/^…/, "").trim();
  return (
    <div className="evsrc">
      <button type="button" className="ev-head linkbtn" onClick={() => open(s)} title={t("ev.open")}>
        {t("ev.found_in", { t: s.title, l: plainPlace(s, t) })}
      </button>
      {!decided && <div className="crop loading" aria-busy="true" />}
      {table && <DataTable t={table} values={answerNumbers(answer)} />}
      {decided && s.kind === "pdf" && state !== "none" && !table && (
        <button type="button" className={state === "loading" ? "crop loading" : "crop"} onClick={() => open(s)} title={t("ev.open_page")}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`/api/source/${id}/crop.png?${q}`} alt={t("ev.crop_alt", { t: s.title })} onLoad={() => setState("ok")} onError={() => setState("none")} />
        </button>
      )}
      {decided && !table && (state === "none" || s.kind !== "pdf") && quote && <blockquote className="ev-quote">{quote.length > 280 ? `${quote.slice(0, 280)}…` : quote}</blockquote>}
    </div>
  );
}

export default function Evidence({ sources, answer = "", open }: { sources: Source[]; answer?: string; open: (s: Source) => void }) {
  const { t } = useT();
  const picks = sources.filter((s) => s.chunk_id && (s.kind === "pdf" || s.kind === "xlsx")).slice(0, 2);
  if (!picks.length) return null;
  return (
    <section className="evidences" aria-label={t("ev.label")}>
      {picks.map((s) => <Crop key={s.id} s={s} answer={answer} open={open} />)}
    </section>
  );
}
