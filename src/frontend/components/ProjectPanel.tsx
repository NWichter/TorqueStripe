"use client";

import { useEffect, useState } from "react";
import { useT } from "../lib/i18n";
import { Case, Project, authed, buildup, useProjectData } from "../lib/projects";
import { useCurrentUser } from "../lib/user";
import LangMenu from "./LangMenu";
import { FolderIcon } from "./Icons";
import "./ux.css";
import "./project.css";
import { mascotCue } from "./mascot/cue";

const fmt = (d: string) => (/^\d{4}-\d{2}-\d{2}/.test(d) ? `${d.slice(8, 10)}.${d.slice(5, 7)}.${d.slice(0, 4)}` : d);

export function ProjectPicker({ projects, value, onChange }: { projects: Project[]; value: string; onChange: (id: string) => void }) {
  const { t } = useT();
  const options = [{ code: "", name: t("proj.none") }, ...projects.map((p) => ({ code: p.id, name: p.name }))];
  return (
    <div className="projpick" id="proj-anchor">
      <LangMenu options={options} value={value} onChange={onChange} label={t("proj.label")} icon={<FolderIcon size={16} />} />
    </div>
  );
}

function CaseRow({ c, canWrite, onConfirm, onWithdraw }: { c: Case; canWrite: boolean; onConfirm?: () => void; onWithdraw?: () => void }) {
  const { t } = useT();
  return (
    <li className="pcase">
      <div className="pq">{c.question}</div>
      <div className="pa">{c.answer}</div>
      {c.comment && <div className="muted">{c.comment}</div>}
      <div className="pmeta">
        <span className="muted">{c.rating === "up" ? "👍" : "👎"} {t("proj.by", { n: c.confirmed_by ?? c.reported_by ?? "Guest", d: fmt(c.confirmed_date ?? c.date) })}{c.issue && c.rating === "down" ? `, ${t("proj.issue")}` : ""}{(c.confirmed_by ? c.confirmed_by_former : c.reported_by_former) && <span className="former">{t("proj.former")}</span>}{c.withdrawn_by && c.status === "reported" ? `, ${t("proj.withdrawn_by", { n: c.withdrawn_by })}` : ""}</span>
        {onConfirm && (c.rating === "up" || c.corrected) && (
          <button type="button" className="ghost sm" onClick={onConfirm} disabled={!canWrite}>{t("proj.confirm")}</button>
        )}
        {onWithdraw && <button type="button" className="ghost sm" onClick={onWithdraw} disabled={!canWrite}>{t("proj.unconfirm")}</button>}
      </div>
    </li>
  );
}

export default function ProjectPanel({ id, refresh, onClose }: { id: string; refresh: number; onClose: () => void }) {
  const { t } = useT();
  const { project, notes, knowledge, reload } = useProjectData(id, refresh);
  const { signedIn } = useCurrentUser();
  const [text, setText] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);

  async function write(method: string, url: string, body?: unknown) {
    if (!signedIn) return setErr(t("proj.signin"));
    setErr("");
    const r = await authed(method, url, body);
    if (r.status === 401 || r.status === 403) return setErr(t("proj.signin"));
    if (!r.ok) return setErr(String(r.status));
    await reload();
    return true;
  }

  async function add() {
    if (!text.trim()) return;
    if (await write("POST", `/api/projects/${id}/notes`, { text: text.trim() })) {
      setText("");
      mascotCue("writing", 3600);
    }
  }

  if (!project) return null;
  return (
    <div className="exsheet" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="exsheet-in projsheet" role="dialog" aria-modal="true" aria-label={project.name}>
        <div className="exsheet-head">
          <h2>
            {project.name} {project.demo && <span className="demotag">{t("proj.demo")}</span>}
          </h2>
          <button type="button" className="ghost" onClick={onClose} autoFocus>{t("proj.close")}</button>
        </div>
        <p className="muted pbuild"><strong>{t("proj.buildup")}:</strong> {buildup(project)}<br />{[project.building_type, project.location].filter(Boolean).join(", ")}</p>

        <h3>{t("proj.notes")} ({notes.length})</h3>
        {notes.length === 0 ? <p className="muted">{t("proj.no_notes")}</p> : (
          <ul className="plist">
            {notes.map((n) => (
              <li key={n.id} className="pnote">
                <span>{n.text}</span>
                <span className="muted pmeta">{t("proj.by", { n: n.author, d: fmt(n.created) })}{n.former && <span className="former">{t("proj.former")}</span>}{n.simulated && <span className="former">{t("proj.simulated")}</span>}
                  <button type="button" className="qbtn sm danger" disabled={!signedIn} onClick={() => write("DELETE", `/api/projects/${id}/notes/${n.id}`)}>{t("proj.delete")}</button>
                </span>
              </li>
            ))}
          </ul>
        )}
        <div className="paddnote">
          <textarea rows={2} maxLength={600} disabled={!signedIn} value={text} onChange={(e) => setText(e.target.value)} placeholder={t("proj.note_ph")} aria-label={t("proj.note_ph")} />
          <button type="button" className="primary" onClick={add} disabled={!signedIn || !text.trim()}>{t("proj.add")}</button>
          {!signedIn && <p className="muted pmeta">{t("proj.signin")}</p>}
        </div>
        {err && <p className="fb-err">{err}</p>}

        <h3>{t("draft.title")} ({knowledge?.drafts?.length ?? 0})</h3>
        {!knowledge?.drafts?.length ? <p className="muted">{t("proj.none_yet")}</p> : (
          <ul className="plist">
            {knowledge.drafts.map((d) => (
              <li key={d.id} className="pcase">
                <div className="pq">{d.question}</div>
                <div className="pa">{d.text}</div>
                <div className="pmeta">
                  <span className="muted">{t("proj.by", { n: d.author, d: fmt(d.created) })}</span>
                  <span className="former">{t("draft.label")}</span>
                  <button type="button" className="ghost sm" disabled={!signedIn} onClick={() => write("POST", `/api/drafts/${d.id}/confirm`)}>{t("proj.confirm")}</button>
                  <button type="button" className="ghost sm danger" disabled={!signedIn} onClick={() => write("POST", `/api/drafts/${d.id}/discard`)}>{t("draft.discard")}</button>
                </div>
              </li>
            ))}
          </ul>
        )}

        <h3>{t("proj.reported")} ({knowledge?.reported.length ?? 0})</h3>
        {!knowledge?.reported.length ? <p className="muted">{t("proj.none_yet")}</p> : (
          <ul className="plist">
            {knowledge.reported.map((c) => <CaseRow key={c.id} c={c} canWrite={signedIn} onConfirm={() => write("POST", `/api/cases/${c.id}/confirm`)} />)}
          </ul>
        )}

        <h3>{t("proj.confirmed")} ({knowledge?.confirmed.length ?? 0})</h3>
        {!knowledge?.confirmed.length ? <p className="muted">{t("proj.none_yet")}</p> : (
          <ul className="plist">
            {knowledge.confirmed.map((c) => <CaseRow key={c.id} c={c} canWrite={signedIn} onWithdraw={() => write("POST", `/api/cases/${c.id}/unconfirm`)} />)}
          </ul>
        )}

        {!!knowledge?.history.length && (
          <>
            <h3>{t("proj.history")}</h3>
            <ul className="plist">
              {knowledge.history.slice(0, 8).map((h) => <li key={h.id} className="muted">{h.rating === "up" ? "👍 " : h.rating === "down" ? "👎 " : ""}{h.question}</li>)}
            </ul>
          </>
        )}
      </div>
    </div>
  );
}
