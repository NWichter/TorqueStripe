"use client";

import { useEffect, useState } from "react";
import { useT } from "../lib/i18n";
import { useCurrentUser, useDemoUsers, userHeaders } from "../lib/user";
import type { HistoryTurn } from "../lib/chat";
import { EngineerIcon } from "./Icons";
import { toast } from "./Toast";
import "./project.css";
import { mascotCue } from "./mascot/cue";

type Preview = { to: string; subject: string; email: string };
type Sent = { id: string; engineer_name: string; mode: "send" | "preview"; to?: string; subject?: string; email?: string };

export default function AskEngineer({ logId, question, chat, projectId, suggested }: { logId?: string; question: string; chat: HistoryTurn[]; projectId?: string; suggested: boolean }) {
  const { t } = useT();
  const engineers = useDemoUsers().filter((u) => u.engineer);
  const { signedIn } = useCurrentUser();
  const [open, setOpen] = useState(false);
  const [engineer, setEngineer] = useState("");
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [sent, setSent] = useState<Sent | null>(null);
  const [simulated, setSimulated] = useState(false);
  const [simErr, setSimErr] = useState("");
  const [mode, setMode] = useState<"send" | "preview">("preview");

  useEffect(() => {
    if (!suggested) return;
    fetch("/api/engineer/mode").then((r) => (r.ok ? r.json() : null)).then((d) => d && setMode(d.mode === "send" ? "send" : "preview")).catch(() => {});
  }, [suggested]);

  if (!suggested) return null;

  const body = () => ({
    question,
    chat: chat.map((c) => ({ question: c.question, answer: c.answer, status: c.status })),
    log_id: logId,
    project_id: projectId,
    engineer_id: engineer || engineers[0]?.id,
    comment,
  });
  const post = (url: string, payload?: unknown) =>
    fetch(url, { method: "POST", headers: { "Content-Type": "application/json", ...userHeaders() }, body: payload === undefined ? undefined : JSON.stringify(payload) });

  async function loadPreview() {
    try {
      const r = await post("/api/engineer/message", body());
      if (r.ok) setPreview(await r.json());
    } catch {}
  }

  async function send() {
    setBusy(true);
    setErr("");
    try {
      const r = await post("/api/engineer/send", body());
      if (r.status === 503) setErr(t("eng.not_configured"));
      else if (!r.ok) setErr(t("eng.send_err"));
      else {
        const d = await r.json();
        setSent({ id: d.id, engineer_name: d.engineer_name, mode: d.mode, to: d.to, subject: d.subject, email: d.email });
        toast(t(d.mode === "send" ? "eng.sent" : "eng.prepared", { n: d.engineer_name }));
        mascotCue("helmet", 3000);
      }
    } catch {
      setErr(t("eng.send_err"));
    }
    setBusy(false);
  }

  async function simulate() {
    if (!sent) return;
    setSimErr("");
    const r = await post(`/api/engineer/${sent.id}/simulate-reply`);
    if (r.ok) {
      setSimulated(true);
      mascotCue("reply", 3000);
      toast(t("eng.sim_done"));
    } else if (r.status === 422) setSimErr(t("eng.sim_need_project"));
    else setSimErr(t("proj.signin"));
  }

  function close() {
    setOpen(false);
    setPreview(null);
    setSent(null);
    setSimulated(false);
    setErr("");
    setSimErr("");
  }

  return (
    <>
      <div className="engbar">
        <span>{t("eng.suggest")}</span>
        <button type="button" className="primary" onClick={() => { setOpen(true); mascotCue("helmet", 3000); }}><EngineerIcon />{t("eng.ask")}</button>
      </div>
      {open && (
        <div className="exsheet" onMouseDown={(e) => e.target === e.currentTarget && close()}>
          <div className="exsheet-in projsheet" role="dialog" aria-modal="true" aria-label={t("eng.ask")}>
            <div className="exsheet-head">
              <h2>{t("eng.ask")} <span className="demotag">{t(mode === "send" ? "eng.demo_send" : "eng.demo")}</span></h2>
              <button type="button" className="ghost" onClick={close} autoFocus>{t("proj.close")}</button>
            </div>
            {!sent ? (
              <div className="engform">
                <p className="muted pbuild">{question}</p>
                <label>
                  {t("eng.pick")}
                  <select value={engineer || engineers[0]?.id || ""} onChange={(e) => { setEngineer(e.target.value); setPreview(null); }}>
                    {engineers.map((u) => <option key={u.id} value={u.id}>{u.name} ({u.role})</option>)}
                  </select>
                </label>
                <textarea rows={3} maxLength={500} value={comment} onChange={(e) => { setComment(e.target.value); setPreview(null); }} placeholder={t("eng.comment")} aria-label={t("eng.comment")} />
                <details onToggle={(e) => (e.currentTarget as HTMLDetailsElement).open && !preview && loadPreview()}>
                  <summary>{t("eng.preview")}</summary>
                  {preview && (
                    <div className="mailcard">
                      <div className="mailhead"><b>{t("eng.to")}</b> {preview.to}<br /><b>{t("eng.subject")}</b> {preview.subject}</div>
                      <pre className="mailbody">{preview.email}</pre>
                    </div>
                  )}
                </details>
                <p className="muted pbuild">{t(mode === "send" ? "eng.test_inbox" : "eng.prepare_note")}</p>
                {err && <p className="fb-err">{err}</p>}
                <button type="button" className="primary" onClick={send} disabled={busy || !engineers.length}><EngineerIcon />{t(mode === "send" ? "eng.send" : "eng.prepare")}</button>
              </div>
            ) : (
              <div className="engform">
                <p><b>{t(sent.mode === "send" ? "eng.sent" : "eng.prepared", { n: sent.engineer_name })}</b> {sent.mode === "preview" && <span className="demotag">{t("eng.not_sent_demo")}</span>}</p>
                {sent.mode === "preview" && sent.email ? (
                  <div className="mailcard">
                    <div className="mailhead"><b>{t("eng.to")}</b> {sent.to}<br /><b>{t("eng.subject")}</b> {sent.subject}</div>
                    <pre className="mailbody">{sent.email}</pre>
                  </div>
                ) : (
                  <p className="muted pbuild">{t("eng.test_inbox")}</p>
                )}
                <div className="engsim">
                  <span className="demotag">{t("eng.sim_tag")}</span>
                  <p className="muted pbuild">{t("eng.sim_hint")}</p>
                  {simulated ? <p>{t("eng.sim_done")}</p> : (
                    <button type="button" className="ghost" onClick={simulate} disabled={!signedIn}>{t("eng.sim")}</button>
                  )}
                  {!signedIn && !simulated && <p className="muted pbuild">{t("proj.signin")}</p>}
                  {simErr && <p className="fb-err">{simErr}</p>}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}
