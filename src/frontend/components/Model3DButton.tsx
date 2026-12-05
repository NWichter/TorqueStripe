"use client";

import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import type { Source } from "../lib/types";
import { fetchModels, fetchSpec, refToSource, webglOk, type Dim, type ModelDoc, type ModelTarget, type ParamSpec } from "../lib/model3d";
import { useT } from "../lib/i18n";
import { use3D } from "../lib/prefs";
import { CubeIcon } from "./Icons";
import "./model3d.css";
import { mascotCue } from "./mascot/cue";

const Modal = dynamic(() => import("./Model3DModal"), { ssr: false });

type Res = { status: string; answer: string; standalone_question?: string | null; sources: Source[] };

export function OpenModelButton({ doc, label }: { doc: ModelDoc; label?: string }) {
  const { t } = useT();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button className="ghost" onClick={() => { setOpen(true); mascotCue("spin", 3000); }} title={doc.title}>{label ?? t("docs.open3d")}</button>
      {open && <Modal target={{ type: "file", doc }} onClose={() => setOpen(false)} />}
    </>
  );
}

const Scene = dynamic(() => import("./Model3DScene"), { ssr: false });
const fmt = (n: number) => String(parseFloat(n >= 100 ? n.toFixed(0) : n >= 10 ? n.toFixed(1) : n.toFixed(2)));

// Directly under an answer: one compact viewer (first parametric model, else first linked upload).
// The scene (three.js) only mounts once it scrolls into view, after the answer has rendered.
const ASKS_3D = /\b3\s*-?\s*d\b|\b(cad|modell?|model|mod[eè]le|modello|rendering)\b/i;

export default function AnswerModels({ res, open, asked = "" }: { res: Res; open: (s: Source) => void; asked?: string }) {
  const { t } = useT();
  const [pref] = use3D();
  // asking for a 3D model shows it even when the default is off
  const enabled = pref || ASKS_3D.test(asked);
  const [spec, setSpec] = useState<ParamSpec | null>(null);
  const [docs, setDocs] = useState<ModelDoc[]>([]);
  const [big, setBig] = useState(false);
  const [seen, setSeen] = useState(false);
  const [gl, setGl] = useState(true);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (res.status !== "answer" || !enabled) return;
    let live = true;
    fetchSpec([res.answer, res.standalone_question ?? ""].filter(Boolean)).then((s) => live && setSpec(s));
    fetchModels(res.sources.map((s) => `${s.title} ${s.file}`).join(" ")).then((d) => live && setDocs(d));
    return () => {
      live = false;
    };
  }, [enabled, res.status, res.answer, res.standalone_question, res.sources]);

  const target: ModelTarget | null = spec ? { type: "param", spec } : docs[0] ? { type: "file", doc: docs[0] } : null;
  const shown = Boolean(target) && enabled;

  useEffect(() => {
    if (!shown || seen) return;
    setGl(webglOk());
    const el = box.current;
    if (!el || typeof IntersectionObserver === "undefined") return setSeen(true);
    const io = new IntersectionObserver(([e]) => e?.isIntersecting && (setSeen(true), io.disconnect()), { rootMargin: "120px" });
    io.observe(el);
    return () => io.disconnect();
  }, [shown, seen]);

  if (!target) return null;
  if (!enabled) return null;
  const title = spec ? spec.code : target.type === "file" ? target.doc.title : "";
  const dims = spec ? ([[t("m3.dia"), spec.diameter], [t("m3.len"), spec.length], ...(spec.head ? [[t("m3.head"), spec.head]] : []), ...(spec.thread_length ? [[t("m3.thread"), spec.thread_length]] : [])] as [string, Dim][]) : [];
  return (
    <figure className="m3-inline" aria-label={t("m3.view", { c: title })}>
      <div className="m3-ibar">
        <b>{title}</b>
        <span className="muted">{spec ? t("m3.schematic") : t("m3.upload")}</span>
        <button className="ghost sm" onClick={() => { setBig(true); mascotCue("spin", 3000); }}><CubeIcon />{t("m3.enlarge")}</button>
      </div>
      <div className="m3-stage m3-istage" ref={box}>
        {!gl ? (
          <p className="muted m3-load">{t("m3.nogl")}</p>
        ) : error ? (
          <p className="muted m3-load" role="alert">{error}</p>
        ) : (
          <>
            {!ready && <p className="muted m3-load">{t("m3.loading")}</p>}
            {seen && <Scene inline target={target} wire={false} box={false} resetKey={0} onInfo={() => setReady(true)} onError={setError} />}
          </>
        )}
      </div>
      {dims.length > 0 && (
        <figcaption className="m3-icap">
          <span>{t("m3.caption")}</span>
          {dims.map(([l, d]) => (
            <span key={l} className="m3-idim">{l} <b>{fmt(d.value)} mm</b> <button className="linkbtn" onClick={() => open(refToSource(d.ref))}>{d.ref.locator || "source"}</button></span>
          ))}
        </figcaption>
      )}
      {big && <Modal target={target} onClose={() => setBig(false)} />}
    </figure>
  );
}
