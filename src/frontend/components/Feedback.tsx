"use client";

import { useRef, useState } from "react";
import { useT } from "../lib/i18n";
import { flyNote } from "../lib/projects";
import { userHeaders } from "../lib/user";
import { toast } from "./Toast";
import { MessageIcon, ThumbDown, ThumbUp } from "./Icons";
import "./project.css";
import { mascotCue } from "./mascot/cue";

type Rating = "up" | "down";

export default function Feedback({ logId, projectId }: { logId?: string; projectId?: string }) {
  const { t } = useT();
  const [rating, setRating] = useState<Rating | null>(null);
  const [open, setOpen] = useState(false);
  const [comment, setComment] = useState("");
  const [correct, setCorrect] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const root = useRef<HTMLDivElement>(null);

  if (!logId) return null;

  async function send(r: Rating, withText: boolean) {
    setError("");
    try {
      const res = await fetch("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json", ...userHeaders() },
        body: JSON.stringify({
          log_id: logId,
          rating: r,
          project_id: projectId,
          comment: withText ? comment : undefined,
          correct_answer: withText ? correct : undefined,
        }),
      });
      if (!res.ok) throw new Error(String(res.status));
      if (withText) {
        setSent(true);
        setOpen(false);
      }
      const flew = projectId ? flyNote(root.current?.querySelector(withText ? ".fb-send" : ".fb.on") ?? root.current) : false;
      if (withText) toast(projectId ? t("fb.saved") : t("fb.saved_plain"));
      else if (flew) toast(t("fb.saved"));
    } catch {
      setError(t("fb.err"));
    }
  }

  function pick(r: Rating) {
    setRating(r);
    setSent(false);
    send(r, false);
    mascotCue(r === "up" ? "thumbsup" : "sadbrave", r === "up" ? 2500 : 4500);
  }

  return (
    <div className="feedback" ref={root}>
      <button type="button" className={`qbtn icon fb ${rating === "up" ? "on" : ""}`} onClick={() => pick("up")} aria-pressed={rating === "up"} aria-label={t("fb.up")} title={t("fb.up")}>
        <ThumbUp />
      </button>
      <button type="button" className={`qbtn icon fb ${rating === "down" ? "on" : ""}`} onClick={() => pick("down")} aria-pressed={rating === "down"} aria-label={t("fb.down")} title={t("fb.down")}>
        <ThumbDown />
      </button>
      <button type="button" className="qbtn fbmain" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-label={t("fb.button")} title={t("fb.button")}>
        <MessageIcon /><span className="fbtxt">{t("fb.button")}</span>
      </button>
      {error && <span className="fb-err">{error}</span>}
      {sent && !open && <span className="sr-only" role="status">{t("fb.thanks")}</span>}
      {open && (
        <div className="fb-form fbcard" role="group" aria-label={t("fb.title")}>
          <strong className="fbtitle">{t("fb.title")}</strong>
          <div className="fbrate" role="radiogroup" aria-label={t("fb.rating")}>
            {(["up", "down"] as Rating[]).map((r) => (
              <button key={r} type="button" role="radio" aria-checked={rating === r} className={`ghost fb ${rating === r ? "on" : ""}`} onClick={() => setRating(r)} aria-label={t(r === "up" ? "fb.up" : "fb.down")} title={t(r === "up" ? "fb.up" : "fb.down")}>
                {r === "up" ? <ThumbUp /> : <ThumbDown />}
              </button>
            ))}
          </div>
          <textarea value={comment} maxLength={1000} rows={2} onChange={(e) => setComment(e.target.value)} placeholder={t("fb.comment")} aria-label={t("fb.comment")} />
          <textarea value={correct} maxLength={1000} rows={2} onChange={(e) => setCorrect(e.target.value)} placeholder={t("fb.correct")} aria-label={t("fb.correct")} />
          <p className="muted fbhint">{t("fb.reported")}</p>
          <div className="fbbtns">
            <button type="button" className="fb-send primary" disabled={!rating} onClick={() => rating && send(rating, true)}>{t("fb.send")}</button>
            <button type="button" className="ghost" onClick={() => setOpen(false)}>{t("fb.cancel")}</button>
          </div>
        </div>
      )}
    </div>
  );
}
