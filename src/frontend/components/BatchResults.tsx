"use client";

import { useEffect, useState } from "react";
import type { Source } from "../lib/types";
import type { BatchItem, BatchJob } from "../lib/batch";
import { FORMATS } from "../lib/batch";
import { useT, type Key } from "../lib/i18n";
import { ScrewLoader } from "./Thinking";
import Evidence from "./Evidence";
import SourceViewer from "./SourceViewer";
import { CloseIcon } from "./Icons";

const LABEL: Record<string, Key> = { answer: "badge.answer", no_answer: "batch.l_no_answer", clarify: "batch.l_clarify", error: "batch.l_error" };
const OUT: Record<string, Key> = { answer: "batch.o_answer", no_answer: "batch.o_no_answer", clarify: "batch.o_clarify", error: "batch.o_error" };
const sec1 = (v: number | null | undefined, dash: string) => (v ? `${v.toFixed(1)} s` : dash);

function useNow(active: boolean) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(t);
  }, [active]);
  return now;
}

function Badge({ it, now = 0 }: { it: BatchItem; now?: number }) {
  const { t } = useT();
  if (it.status === "queued") return <span className="b-state">{t("batch.queued")}</span>;
  if (it.status === "running") {
    const s = it.start_timestamp ? Math.max(0, (now - Date.parse(it.start_timestamp)) / 1000) : 0;
    return s >= 2
      ? <span className="b-state"><ScrewLoader stage="answer" size={18} /> {s.toFixed(0)} s</span>
      : <span className="b-state">{t("batch.running")}</span>;
  }
  const cls = it.outcome === "error" ? "err" : it.outcome;
  return <span className={`badge ${cls}`}>{LABEL[it.outcome] ? t(LABEL[it.outcome]) : it.outcome}</span>;
}

function Cited({ text, sources, open }: { text: string; sources: Source[]; open: (s: Source) => void }) {
  const { t } = useT();
  return (
    <p className="answer">
      {text.split(/(\[P\d+\])/g).map((part, i) => {
        const m = /^\[(P\d+)\]$/.exec(part);
        const src = m && sources.find((x) => x.id === m[1] && x.chunk_id);
        return src ? <button key={i} className="cite" onClick={() => open(src)} title={t("batch.open_title", { t: src.title })}>{part}</button> : <span key={i}>{part}</span>;
      })}
    </p>
  );
}

function Detail({ it, onClose }: { it: BatchItem; onClose: () => void }) {
  const { t } = useT();
  const [viewer, setViewer] = useState<Source | null>(null);
  return (
    <div className="b-modal" role="dialog" aria-modal="true" aria-label={t("batch.answer_aria", { id: it.id })} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="b-panel">
        <button className="iconbtn close b-close" onClick={onClose} aria-label={t("ex.close")}><CloseIcon size={18} /></button>
        <div className="q"><b>{it.id}</b> {it.question}</div>
        <p>
          <Badge it={it} />
          <span className="b-time">{it.response_time_s != null ? `${it.response_time_s.toFixed(1)} s` : ""}{it.retries ? `, ${t(it.retries === 1 ? "batch.retry1" : "batch.retryN", { n: it.retries })}` : ""}</span>
        </p>
        {it.error && <p className="b-err">{it.error}</p>}
        <Cited text={it.answer_cited || it.answer} sources={it.source_list} open={setViewer} />
        {it.evidence && (
          <div className={`evidence ${it.evidence}`}>
            <b>{t("evidence.label", { l: it.evidence })}</b>
            {it.confidence_level && <div className="b-conf">{t("conf.label", { l: t(`conf.${it.confidence_level === "medium" ? "mid" : it.confidence_level}` as Key) })}</div>}
            <ul>{(it.evidence_reasons ?? []).map((r, i) => <li key={i}>{r}</li>)}</ul>
          </div>
        )}
        {it.outcome === "answer" && <Evidence sources={it.source_list} answer={it.answer} open={setViewer} />}
        {it.source_list.length > 0 && (
          <section className="sources">
            <h2>{t("home.sources")} <span className="count">{it.source_list.length}</span></h2>
            {it.source_list.map((s) => (
              <details key={s.id} className="source">
                <summary><span className="sid">{s.id}</span><span className="stitle">{s.title}</span><span className="loc">{s.locator}</span></summary>
                <div className="sbody">
                  <blockquote>{s.quote}</blockquote>
                  <div className="tags">{s.version && <span>{t("home.version")} {s.version.replace(/^v/i, "")}</span>}<span className="file">{s.file}</span></div>
                  {s.chunk_id && <button className="linkbtn" onClick={() => setViewer(s)}>{t("batch.open_doc")}</button>}
                </div>
              </details>
            ))}
          </section>
        )}
      </div>
      {viewer && <SourceViewer source={viewer} onClose={() => setViewer(null)} />}
    </div>
  );
}

export default function BatchResults({ job, onCancel, onNew }: { job: BatchJob; onCancel: () => void; onNew: () => void }) {
  const { t } = useT();
  const [open, setOpen] = useState<string | null>(null);
  const active = job.state === "queued" || job.state === "running";
  const now = useNow(active);
  const done = job.items.filter((i) => i.outcome).length;
  const sel = job.items.find((i) => i.id === open);
  const s = job.summary;
  const formats = job.source_format === "xml" ? [...FORMATS, ["xml", "XML"] as [string, string]] : FORMATS;
  return (
    <section className="card batch-out">
      <div className="b-head">
        <h2>
          {active ? <><ScrewLoader stage="answer" size={22} /> {t("batch.progress", { done, n: job.items.length })}</> : job.state === "done" ? t("batch.finished") : t("batch.stopped", { s: job.state })}
        </h2>
        <span className="b-actions">
          {active && <button className="ghost b-btn" onClick={onCancel}>{t("batch.stop")}</button>}
          {!active && <button className="ghost b-btn" onClick={onNew}>{t("batch.new")}</button>}
        </span>
      </div>
      <progress className="b-bar" value={done} max={job.items.length} aria-label={t("batch.progress_aria")} />
      <p className="b-sum" aria-live="polite">
        {done > 0
          ? `${t("batch.sum", { n: done, o: Object.entries(s.outcomes).map(([k, v]) => (OUT[k] ? t(OUT[k], { n: v }) : `${k} ${v}`)).join(", ") })}, ${t("batch.times", { med: sec1(s.median_s, t("batch.no_time")), max: sec1(s.max_s, t("batch.no_time")) })}`
          : t("batch.wait_first")}
      </p>
      <p className="b-note">{t("batch.sec_note")}</p>
      <div className="b-dl" aria-label={t("batch.dl")}>
        {formats.map(([f, l]) => (
          <a key={f} className={`ghost b-btn ${done ? "" : "off"}`} href={done ? `/api/batch/${job.id}/download?format=${f}` : undefined} aria-disabled={!done}>{l}</a>
        ))}
      </div>
      <div className="b-scroll">
        <table className="b-table">
          <thead><tr><th>ID</th><th>{t("home.question")}</th><th>{t("batch.th_result")}</th><th className="num">{t("batch.th_sec")}</th><th>{t("batch.th_ev")}</th><th>{t("home.sources")}</th></tr></thead>
          <tbody>
            {job.items.map((it) => (
              <tr key={it.id} className={it.status} tabIndex={it.outcome ? 0 : -1} onClick={() => it.outcome && setOpen(it.id)} onKeyDown={(e) => e.key === "Enter" && it.outcome && setOpen(it.id)}>
                <td>{it.id}</td>
                <td className="b-qcell">{it.question}</td>
                <td><Badge it={it} now={now} /></td>
                <td className="num">{it.response_time_s != null ? it.response_time_s.toFixed(1) : ""}</td>
                <td>{it.evidence}</td>
                <td className="b-src">{it.sources}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {sel && <Detail it={sel} onClose={() => setOpen(null)} />}
    </section>
  );
}
