"use client";

import { DragEvent, useRef, useState } from "react";
import { MAX_Q, type BatchQ } from "../lib/batch";
import { useT } from "../lib/i18n";
import { CloseIcon } from "./Icons";

type Tab = "file" | "paste" | "url";

export default function BatchInput({ busy, onStart }: { busy: boolean; onStart: (qs: BatchQ[], format: string, token: string) => void }) {
  const { t } = useT();
  const [tab, setTab] = useState<Tab>("file");
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [qs, setQs] = useState<BatchQ[]>([]);
  const [format, setFormat] = useState("");
  const [token, setToken] = useState("");
  const [over, setOver] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const pick = useRef<HTMLInputElement>(null);

  async function parse(body: FormData) {
    setError("");
    setLoading(true);
    try {
      const r = await fetch("/api/batch/parse", { method: "POST", body });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : t("batch.read_fail", { s: r.status }));
      setQs(d.questions);
      setFormat(d.format);
      setToken(d.source_token ?? "");
    } catch (e) {
      setQs([]);
      setError(e instanceof Error ? e.message : t("batch.read_fail0"));
    } finally {
      setLoading(false);
    }
  }

  const fromFile = (f: File | undefined) => {
    if (!f) return;
    const b = new FormData();
    b.append("file", f);
    parse(b);
  };
  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    fromFile(e.dataTransfer.files[0]);
  };
  const fromText = () => {
    const b = new FormData();
    b.append("text", text);
    parse(b);
  };
  const fromUrl = () => {
    const b = new FormData();
    b.append("url", url.trim());
    parse(b);
  };
  const valid = qs;
  const tooMany = valid.length > MAX_Q;
  const tabs: [Tab, string][] = [["file", t("batch.tab_file")], ["paste", t("batch.tab_paste")], ["url", "URL"]];

  return (
    <section className="card batch-in">
      <div className="seg b-tabs" role="tablist">
        {tabs.map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>
        ))}
      </div>
      {tab === "file" && (
        <div
          className={`b-drop ${over ? "over" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }}
          onDragLeave={() => setOver(false)}
          onDrop={onDrop}
          onClick={() => pick.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => e.key === "Enter" && pick.current?.click()}
        >
          <b>{t("batch.drop")}</b>
          <span>{t("batch.drop_sub")}</span>
          <input ref={pick} type="file" hidden accept=".json,.jsonl,.xml,.csv,.xlsx,.xlsm,.txt,.md" onChange={(e) => { fromFile(e.target.files?.[0]); e.target.value = ""; }} />
        </div>
      )}
      {tab === "paste" && (
        <div className="b-paste">
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={6} placeholder={t("batch.paste_ph")} aria-label={t("batch.paste_aria")} />
          <button className="primary" disabled={!text.trim() || loading} onClick={fromText}>{t("batch.preview")}</button>
        </div>
      )}
      {tab === "url" && (
        <div className="b-paste">
          <input type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com/questions.json" aria-label={t("batch.url_aria")} onKeyDown={(e) => e.key === "Enter" && url.trim() && fromUrl()} />
          <button className="primary" disabled={!/^https?:\/\//i.test(url.trim()) || loading} onClick={fromUrl}>{t("batch.fetch")}</button>
        </div>
      )}
      {loading && <p className="b-note">{t("batch.reading")}</p>}
      {error && <p className="b-err" role="alert">{error}</p>}
      {qs.length > 0 && (
        <div className="b-preview">
          <h2>{t("batch.n_questions", { n: valid.length })} <span className="b-fmt">{format.toUpperCase()}</span></h2>
          {tooMany && <p className="b-err">{t("batch.too_many", { max: MAX_Q, n: valid.length - MAX_Q })}</p>}
          <ol className="b-list">
            {qs.map((q, i) => (
              <li key={i}>
                <input value={q.id} aria-label={t("batch.id_aria", { n: i + 1 })} onChange={(e) => setQs((l) => l.map((x, j) => (j === i ? { ...x, id: e.target.value } : x)))} />
                <textarea rows={1} value={q.question} aria-label={t("batch.q_aria", { n: i + 1 })} onChange={(e) => setQs((l) => l.map((x, j) => (j === i ? { ...x, question: e.target.value } : x)))} />
                <button className="iconbtn b-x" aria-label={t("batch.remove_q", { n: i + 1 })} title={t("batch.remove_q", { n: i + 1 })} onClick={() => setQs((l) => l.filter((_, j) => j !== i))}><CloseIcon /></button>
              </li>
            ))}
          </ol>
          <button className="primary" disabled={busy || !valid.length || tooMany} onClick={() => onStart(valid, format, token)}>
            {t(valid.length === 1 ? "batch.run_one" : "batch.run_many", { n: valid.length })}
          </button>
        </div>
      )}
    </section>
  );
}
