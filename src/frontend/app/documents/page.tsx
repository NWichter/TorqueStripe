"use client";

import Link from "next/link";
import { DragEvent, useCallback, useEffect, useRef, useState } from "react";
import { OpenModelButton } from "../../components/Model3DButton";
import { useT } from "../../lib/i18n";
import type { DocCounts, DocEntry, IngestStatus } from "../../lib/types";

const TOKEN_KEY = "sfs-admin-token";

export default function Documents() {
  const { t } = useT();
  const [docs, setDocs] = useState<DocEntry[]>([]);
  const [counts, setCounts] = useState<DocCounts | null>(null);
  const [admin, setAdmin] = useState(false);
  const [status, setStatus] = useState<IngestStatus | null>(null);
  const [token, setToken] = useState("");
  const [over, setOver] = useState(false);
  const [upload, setUpload] = useState<{ pct: number; text: string } | null>(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("");
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    try { setToken(localStorage.getItem(TOKEN_KEY) ?? ""); } catch {}
  }, []);

  const load = useCallback(async () => {
    try {
      const r = await fetch("/api/documents", { headers: { "X-Admin-Token": token } });
      const d = await r.json();
      setCounts(d.counts ?? null);
      setAdmin(Boolean(d.admin));
      setDocs(d.documents ?? []);
      setStatus(d.ingest);
    } catch {
      setError(t("err.unreachable"));
    }
  }, [token, t]);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (status?.state !== "running") return;
    const t = setInterval(async () => {
      const s: IngestStatus = await fetch("/api/ingest/status").then((r) => r.json()).catch(() => status);
      setStatus(s);
      if (s.state !== "running") load();
    }, 1500);
    return () => clearInterval(t);
  }, [status, load]);

  function saveToken(v: string) {
    setToken(v);
    try { localStorage.setItem(TOKEN_KEY, v); } catch {}
  }

  function send(files: File[]) {
    if (!files.length) return;
    setError("");
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    const x = new XMLHttpRequest();
    x.open("POST", "/api/documents");
    x.setRequestHeader("X-Admin-Token", token);
    x.upload.onprogress = (e) => e.lengthComputable && setUpload({ pct: Math.round((e.loaded / e.total) * 100), text: t("docs.uploading") });
    x.onload = () => {
      setUpload(null);
      if (x.status === 200) {
        setStatus({ state: "running", phase: "starting", done: 0, total: 0, message: "" });
      } else {
        let msg = t("docs.upload_fail", { s: x.status });
        try { msg = JSON.parse(x.responseText).detail ?? msg; } catch {}
        setError(msg);
      }
    };
    x.onerror = () => { setUpload(null); setError(t("docs.conn_lost")); };
    setUpload({ pct: 0, text: t("docs.uploading") });
    x.send(fd);
  }

  function drop(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    send(Array.from(e.dataTransfer.files));
  }

  async function remove(d: DocEntry) {
    setError("");
    const r = await fetch(`/api/documents/${d.id}`, { method: "DELETE", headers: { "X-Admin-Token": token } });
    if (r.ok) setStatus({ state: "running", phase: "starting", done: 0, total: 0, message: "" });
    else setError((await r.json().catch(() => ({}))).detail ?? t("docs.delete_fail", { s: r.status }));
  }

  const shown = docs.filter((d) => d.file.toLowerCase().includes(filter.toLowerCase())).slice(0, 300);
  const pct = status && status.total ? Math.round((status.done / status.total) * 100) : 0;

  return (
    <main className="wrap">
      <p><Link href="/chat">{t("docs.back")}</Link></p>
      <h1>{t("nav.documents")}</h1>
      <p className="sub">
        {t("docs.counts", { total: counts?.total ?? 0, bundled: counts?.by_source?.bundled ?? 0, uploaded: counts?.by_source?.uploaded ?? 0, indexed: counts?.by_status?.indexed ?? 0, vision: counts?.vision ?? 0, not: (counts?.total ?? 0) - (counts?.by_status?.indexed ?? 0) })}
        {!admin && ` ${t("docs.admin_only")}`}
      </p>

      <div className="row">
        <label htmlFor="tok">{t("docs.token")}</label>
        <input id="tok" type="password" value={token} onChange={(e) => saveToken(e.target.value)} placeholder={t("docs.token_ph")} autoComplete="off" />
      </div>

      <div
        className={`dropzone ${over ? "over" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        onClick={() => input.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => e.key === "Enter" && input.current?.click()}
      >
        {t("docs.drop")}
        <div className="muted">{t("docs.drop_sub")}</div>
        <input ref={input} type="file" multiple hidden accept=".pdf,.docx,.xlsx,.pptx,.txt,.srt,.jpg,.jpeg,.png,.zip,.glb,.gltf,.stl,.obj" onChange={(e) => { send(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
      </div>

      {upload && <div className="bar" aria-label={t("docs.upload_aria")}><div style={{ width: `${upload.pct}%` }} /></div>}
      {status?.state === "running" && (
        <div aria-live="polite">
          <div className="bar"><div style={{ width: `${pct}%` }} /></div>
          <span className="muted">{t("docs.indexing", { p: status.phase ?? "", d: status.done, n: status.total })}</span>
        </div>
      )}
      {status?.state === "error" && <p className="muted">{t("docs.index_fail", { m: status.message })}</p>}
      {error && <p role="alert" style={{ color: "var(--err)" }}>{error}</p>}

      {admin && <div className="row"><input type="text" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder={t("docs.filter_ph")} aria-label={t("docs.filter_aria")} /></div>}
      {admin && <div className="tablewrap">
        <table className="docs-table">
          <thead><tr><th>{t("docs.th_file")}</th><th>{t("docs.th_type")}</th><th>{t("docs.th_chunks")}</th><th>{t("docs.th_status")}</th><th>{t("docs.th_source")}</th><th /></tr></thead>
          <tbody>
            {shown.map((d) => (
              <tr key={d.id}>
                <td>{d.file}</td>
                <td>{d.kind}</td>
                <td>{d.chunks}</td>
                <td>{d.status}{d.reason ? ` (${d.reason})` : ""}{d.via && <> <span className="via">{t("home.via_vision")}</span></>}</td>
                <td>{d.source}</td>
                <td>{d.kind === "model3d" && d.source === "uploaded" && <OpenModelButton doc={{ id: d.id, title: (d as DocEntry & { title?: string }).title ?? d.file, format: d.file.split(".").pop() ?? "", size: (d as DocEntry & { size?: number }).size ?? 0, product_codes: [], source: d.source }} />} {d.source === "uploaded" && <button className="qbtn sm danger" onClick={() => remove(d)}>{t("proj.delete")}</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>}
      {docs.length > shown.length && <p className="muted">{t("docs.showing", { n: shown.length, total: docs.length })}</p>}
    </main>
  );
}
