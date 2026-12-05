"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import BatchInput from "../../components/BatchInput";
import BatchResults from "../../components/BatchResults";
import { DETAILS, useBatchDetail } from "../../lib/prefs";
import { useT } from "../../lib/i18n";
import { JOB_KEY, type BatchJob, type BatchQ } from "../../lib/batch";
import "../../components/batch.css";
import "../../components/ux.css";

export default function BatchPage() {
  const [job, setJob] = useState<BatchJob | null>(null);
  const [error, setError] = useState("");
  const [detail, setDetail] = useBatchDetail();
  const { t } = useT();
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const poll = useCallback(async (id: string) => {
    if (timer.current) clearTimeout(timer.current);
    try {
      const r = await fetch(`/api/batch/${id}`);
      if (!r.ok) throw new Error(r.status === 404 ? "gone" : "retry");
      const j: BatchJob = await r.json();
      setJob(j);
      if (j.state === "queued" || j.state === "running") timer.current = setTimeout(() => poll(id), 1000);
    } catch (e) {
      if (e instanceof Error && e.message === "gone") {
        try { localStorage.removeItem(JOB_KEY); } catch {}
        setJob(null);
      } else timer.current = setTimeout(() => poll(id), 2500);
    }
  }, []);

  useEffect(() => {
    let id: string | null = null;
    try { id = new URLSearchParams(location.search).get("job") || localStorage.getItem(JOB_KEY); } catch {}
    if (id) poll(id);
    return () => { if (timer.current) clearTimeout(timer.current); };
  }, [poll]);

  async function start(questions: BatchQ[], format: string, source_token: string) {
    setError("");
    const r = await fetch("/api/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ questions, source_format: format, source_token, detail }),
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) {
      setError(r.status === 429 ? t("batch.busy") : typeof d.detail === "string" ? d.detail : t("batch.start_fail", { s: r.status }));
      return;
    }
    try { localStorage.setItem(JOB_KEY, d.id); } catch {}
    history.replaceState(null, "", `/batch?job=${d.id}`);
    poll(d.id);
  }

  async function cancel() {
    if (job) await fetch(`/api/batch/${job.id}/cancel`, { method: "POST" }).catch(() => {});
  }

  function reset() {
    if (timer.current) clearTimeout(timer.current);
    try { localStorage.removeItem(JOB_KEY); } catch {}
    history.replaceState(null, "", "/batch");
    setJob(null);
  }

  const active = job?.state === "queued" || job?.state === "running";
  return (
    <main className="wrap batch">
      <h1>{t("nav.batch")}</h1>
      <p className="sub">{t("batch.sub")}</p>
      {error && <p className="b-err" role="alert">{error}</p>}
      {!job && (
        <label className="b-detail">
          {t("detail.label")}
          <select value={detail} onChange={(e) => setDetail(e.target.value as typeof detail)}>
            {DETAILS.map((d) => (
              <option key={d} value={d}>{t(`detail.${d}`)}</option>
            ))}
          </select>
        </label>
      )}
      {!job && <BatchInput busy={false} onStart={start} />}
      {job && <BatchResults job={job} onCancel={cancel} onNew={reset} />}
      {active && <p className="b-note">{t("batch.reload")}</p>}
    </main>
  );
}
