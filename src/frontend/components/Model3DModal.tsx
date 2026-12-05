"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import type { Source } from "../lib/types";
import { refToSource, webglOk, type Dim, type ModelTarget, type ParamSpec } from "../lib/model3d";
import type { SceneInfo } from "./Model3DScene";
import SourceViewer from "./SourceViewer";
import { CloseIcon } from "./Icons";
import "./model3d.css";

// three.js is only fetched when a viewer opens
const Scene = dynamic(() => import("./Model3DScene"), { ssr: false, loading: () => <p className="muted m3-load">Loading 3D viewer…</p> });

const UNITS: Record<string, number> = { mm: 1, cm: 10, m: 1000 };

const fmt = (n: number) => String(parseFloat((n >= 100 ? n.toFixed(0) : n >= 10 ? n.toFixed(1) : n.toFixed(2))));

function DimRow({ label, d, open }: { label: string; d: Dim; open: (s: Source) => void }) {
  return (
    <li>
      <span>{label} <b>{fmt(d.value)} mm</b></span>
      <button className="linkbtn" onClick={() => open(refToSource(d.ref))}>{d.ref.locator || "source"}</button>
    </li>
  );
}

function Buildup({ spec, open }: { spec: ParamSpec; open: (s: Source) => void }) {
  const b = spec.buildup!;
  const L = spec.length.value;
  const mem = b.membrane ?? 0;
  const top = b.insulation + mem;
  const emb = L - top;
  const sd = b.setting_depth;
  const total = Math.max(L, top) + 30;
  const k = 300 / total;
  const y = (mm: number) => 10 + mm * k;
  const reach = emb >= 0;
  const ok = sd ? emb >= sd.value : null;
  return (
    <div className="m3-build">
      <svg viewBox="0 0 330 320" role="img" aria-label={`Fastener ${spec.code} against a ${b.insulation} mm insulation build-up`}>
        {b.membrane !== null && <rect x="40" y={y(0)} width="150" height={Math.max(2, mem * k)} className="l-mem" />}
        <rect x="40" y={y(mem)} width="150" height={b.insulation * k} className="l-ins" />
        <rect x="40" y={y(top)} width="150" height={y(total) - y(top)} className="l-deck" />
        <line x1="115" x2="115" y1={y(0)} y2={y(L)} className={ok === false || !reach ? "fast bad" : "fast"} />
        <text x="196" y={y(mem + b.insulation / 2)} className="lbl">insulation {b.insulation} mm</text>
        {b.membrane !== null && <text x="196" y={y(0) + 4} className="lbl">membrane {fmt(mem)} mm</text>}
        <text x="196" y={y(top) + 16} className="lbl">deck{b.deck ? `: ${b.deck}` : ""}</text>
        <text x="196" y={y(L) + 4} className="lbl">{spec.code}, L {fmt(L)} mm</text>
        {reach && emb > 0 && <text x="122" y={y(top + emb / 2)} className="lbl in">{fmt(emb)} mm</text>}
      </svg>
      <div className="m3-note">
        <p>
          {!reach ? (
            <b>The fastener ({fmt(L)} mm) is shorter than the layers above the deck ({fmt(top)} mm).</b>
          ) : (
            <>The fastener leaves <b>{fmt(emb)} mm</b> in the deck after {fmt(top)} mm of layers.</>
          )}
        </p>
        {sd && reach && (
          <p className={ok ? "m3-ok" : "m3-bad"}>
            Minimum setting depth for {sd.substrate}: {fmt(sd.value)} mm (
            <button className="linkbtn" onClick={() => open(refToSource(sd.ref))}>{sd.ref.locator}</button>), {ok ? "reached" : "not reached"}.
          </p>
        )}
        {!sd && <p className="muted">No setting depth for this deck type could be read from the product sheet.</p>}
        <p className="muted">
          Values come from the question, the answer and the product sheet. {b.membrane === null && "No membrane thickness was given, so none is counted. "}
          Sleeve or plate, tolerances and the real deck thickness are not considered; this is not a design verification.
        </p>
      </div>
    </div>
  );
}

export default function Model3DModal({ target, onClose }: { target: ModelTarget; onClose: () => void }) {
  const [wire, setWire] = useState(false);
  const [box, setBox] = useState(false);
  const [resetKey, setResetKey] = useState(0);
  const [info, setInfo] = useState<SceneInfo | null>(null);
  const [error, setError] = useState("");
  const [gl, setGl] = useState<boolean | null>(null);
  const [unit, setUnit] = useState("");
  const [tab, setTab] = useState<"3d" | "build">("3d");
  const [src, setSrc] = useState<Source | null>(null);
  const spec = target.type === "param" ? target.spec : null;

  useEffect(() => setGl(webglOk()), []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && !src && onClose();
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [onClose, src]);

  const title = spec ? spec.code : target.type === "file" ? target.doc.title : "";
  const factor = info ? (info.unit === "mm" ? 1 : info.unit === "m" ? 1000 : unit ? UNITS[unit] : 0) : 0;
  const size = info ? info.size.map((n) => fmt(factor ? n * factor : n)) : [];

  return (
    <div className="modal m3" role="dialog" aria-modal="true" aria-label="3D viewer" onClick={onClose}>
      <div className="panel" onClick={(e) => e.stopPropagation()}>
        <div className="panel-bar">
          <div className="panel-title">
            <b>{title}</b>
            <span className="muted">{spec ? "schematic 3D model" : "uploaded 3D model"}</span>
          </div>
          {spec?.buildup && (
            <div className="seg m3-tabs" role="tablist">
              <button role="tab" aria-selected={tab === "3d"} className={tab === "3d" ? "on" : ""} onClick={() => setTab("3d")}>3D</button>
              <button role="tab" aria-selected={tab === "build"} className={tab === "build" ? "on" : ""} onClick={() => setTab("build")}>Roof build-up</button>
            </div>
          )}
          <button className="iconbtn close" onClick={onClose} aria-label="Close"><CloseIcon size={18} /></button>
        </div>
        <div className="panel-body m3-body">
          {tab === "build" && spec?.buildup ? (
            <Buildup spec={spec} open={setSrc} />
          ) : gl === false ? (
            <p className="muted m3-load">3D view is not available: WebGL is disabled or unsupported in this browser.</p>
          ) : (
            gl && (
              <div className="m3-stage">
                {error ? <p className="muted m3-load" role="alert">{error}</p> : <Scene target={target} wire={wire} box={box} resetKey={resetKey} onInfo={setInfo} onError={setError} />}
              </div>
            )
          )}
          {tab === "3d" && !error && gl && (
            <div className="m3-tools">
              <button className="ghost" onClick={() => setResetKey((k) => k + 1)}>Reset view</button>
              <button className="ghost" aria-pressed={wire} onClick={() => setWire((w) => !w)}>Wireframe {wire ? "on" : "off"}</button>
              <button className="ghost" aria-pressed={box} onClick={() => setBox((b) => !b)}>Bounding box {box ? "on" : "off"}</button>
              <span className="muted">Drag to orbit, scroll or pinch to zoom.</span>
            </div>
          )}
          {spec && (
            <div className="m3-facts">
              <p className="m3-label">Schematic model generated from the product sheet values (Ø {fmt(spec.diameter.value)} mm, L {fmt(spec.length.value)} mm) — not a CAD drawing.</p>
              <ul className="m3-dims">
                <DimRow label="Diameter Ø" d={spec.diameter} open={setSrc} />
                <DimRow label="Length L" d={spec.length} open={setSrc} />
                {spec.head && <DimRow label="Head Ø" d={spec.head} open={setSrc} />}
                {spec.thread_length && <DimRow label="Thread length TL" d={spec.thread_length} open={setSrc} />}
              </ul>
              <p className="muted">
                {spec.drive ? `Drive ${spec.drive}. ` : ""}Parts without a value in the sheet are left out
                {!spec.head && " (no head)"}{!spec.thread_length && " (no thread)"}. Thread pitch, head height and tip shape are schematic.
              </p>
            </div>
          )}
          {target.type === "file" && (
            <div className="m3-facts">
              {info && (
                <p>
                  Bounding box {size.join(" × ")} {factor ? "mm" : "(units unknown)"}
                  {!info.unit && (
                    <>
                      {" "}
                      <label>
                        file units{" "}
                        <select value={unit} onChange={(e) => setUnit(e.target.value)}>
                          <option value="">unknown</option>
                          {Object.keys(UNITS).map((k) => <option key={k} value={k}>{k}</option>)}
                        </select>
                      </label>
                    </>
                  )}
                </p>
              )}
              <p className="muted">{target.doc.format.toUpperCase()}, {target.doc.size < 1048576 ? `${Math.max(1, Math.round(target.doc.size / 1024))} KB` : `${(target.doc.size / 1048576).toFixed(1)} MB`}{info?.unit === "m" ? ", glTF units are metres" : ""}</p>
            </div>
          )}
        </div>
      </div>
      {src && <SourceViewer source={src} onClose={() => setSrc(null)} />}
    </div>
  );
}
