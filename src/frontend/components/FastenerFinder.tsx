"use client";

import { FormEvent, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { useT, type Key, type Lang } from "../lib/i18n";
import "./finder.css";

// Substrates the backend recognises (app/products.py SUBSTRATE_WORDS + steel in app/clamping.py).
const SUBSTRATES = ["steel", "concrete", "timber", "aerated"] as const;
const MEMBRANES = ["Bitumen", "PVC", "FPO", "EPDM"] as const;
type Sub = (typeof SUBSTRATES)[number] | "";
type Sleeve = "any" | "yes" | "no";
type Form = { sub: Sub; t: string; mem: string; memT: string; embed: string; sleeve: Sleeve };

const EMPTY: Form = { sub: "", t: "", mem: "", memT: "", embed: "", sleeve: "any" };
const PRESETS: { label: Key; f: Form }[] = [
  { label: "ff.p1", f: { ...EMPTY, sub: "concrete", t: "250", embed: "30", sleeve: "yes" } },
  { label: "ff.p2", f: { ...EMPTY, sub: "steel", t: "200", mem: "PVC", memT: "1.5", sleeve: "yes" } },
  { label: "ff.p3", f: { ...EMPTY, sub: "concrete", t: "120", sleeve: "no" } },
];

type T = (k: Key, v?: Record<string, string | number>) => string;

const whole = (v: string, a: number, b: number) => /^\d+$/.test(v.trim()) && +v >= a && +v <= b;

function problems(f: Form, t: T): { missing: string[]; invalid: string[] } {
  const missing: string[] = [];
  const invalid: string[] = [];
  if (!f.sub) missing.push(t("ff.substrate"));
  if (!f.t.trim()) missing.push(t("ff.thickness"));
  else if (!whole(f.t, 10, 999)) invalid.push(t("ff.range", { f: t("ff.thickness"), a: 10, b: 999 }));
  if (f.embed.trim() && !whole(f.embed, 1, 300)) invalid.push(t("ff.range", { f: t("ff.embed"), a: 1, b: 300 }));
  return { missing, invalid };
}

function compose(f: Form, t: T, lang: Lang): string {
  const s = t(`ff.q.sub.${f.sub}` as Key);
  let q = t(f.sleeve === "no" ? "ff.q.no" : "ff.q.yes", { t: +f.t, s });
  const memT = f.memT.trim() && +f.memT.replace(",", ".") > 0 ? `${f.memT.trim().replace(lang === "en" ? "," : ".", lang === "en" ? "." : ",")} mm` : "";
  const mem = [f.mem, memT].filter(Boolean).join(", ");
  if (mem) q += t("ff.q.mem", { m: mem });
  if (f.embed.trim()) q += t("ff.q.embed", { e: +f.embed });
  return q;
}

function FinderIcon() {
  return (
    <svg className="ico" width={16} height={16} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden focusable="false">
      <path d="M8 3h8l-1 3H9z" />
      <path d="M12 6v15" />
      <path d="M9 9l6 2M9 13l6 2M9 17l3 1" />
    </svg>
  );
}

export default function FastenerFinder({ onAsk, disabled }: { onAsk: (question: string) => void; disabled?: boolean }) {
  const { t, lang } = useT();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState<Form>(EMPTY);
  const [tried, setTried] = useState(false);
  const [pos, setPos] = useState<{ left: number; width: number; bottom: number } | null>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const first = useRef<HTMLSelectElement>(null);
  const id = useId();

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setF((x) => ({ ...x, [k]: v }));
  const { missing, invalid } = problems(f, t);
  const ok = !missing.length && !invalid.length;
  const question = ok ? compose(f, t, lang) : "";

  useLayoutEffect(() => {
    if (!open) return;
    const place = () => {
      const form = btn.current?.closest("form");
      if (!form) return setPos(null);
      const r = form.getBoundingClientRect();
      setPos({ left: r.left, width: r.width, bottom: window.innerHeight - r.top + 8 });
    };
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, { passive: true });
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    first.current?.focus();
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  function close() {
    setOpen(false);
    btn.current?.focus();
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    e.stopPropagation();
    setTried(true);
    if (!ok || disabled) return;
    onAsk(question);
    setOpen(false);
    setTried(false);
  }

  const need = missing.length ? t("ff.need", { f: missing.join(", ") }) : "";
  const errs = [need, ...invalid].filter(Boolean);
  const bad = (k: "sub" | "t" | "embed") =>
    tried && ((k === "sub" && !f.sub) || (k === "t" && (!f.t.trim() || !whole(f.t, 10, 999))) || (k === "embed" && !!f.embed.trim() && !whole(f.embed, 1, 300)));

  return (
    <>
      <button ref={btn} type="button" className="ctl ffbtn" aria-haspopup="dialog" aria-expanded={open} aria-controls={open ? `${id}-panel` : undefined} onClick={() => (open ? close() : setOpen(true))} title={t("ff.open")}>
        <FinderIcon />
        <span className="ff-full">{t("ff.open")}</span>
        <span className="ff-short" aria-hidden>{t("ff.short")}</span>
      </button>
      {open && (
        <>
          <div className="ff-backdrop" onClick={close} aria-hidden />
          <div id={`${id}-panel`} className="ffpanel" role="dialog" aria-labelledby={`${id}-title`} style={pos ? { left: pos.left, width: pos.width, bottom: pos.bottom } : undefined}>
            {/* a separate element, not a nested <form>: the panel sits inside the chat composer form */}
            <div className="ff-head">
              <h2 id={`${id}-title`}>{t("ff.title")}</h2>
              <button type="button" className="iconbtn" onClick={close} aria-label={t("ff.close")} title={t("ff.close")}>
                <span aria-hidden>×</span>
              </button>
            </div>
            <p className="ff-intro">{t("ff.intro")}</p>
            <div className="ff-presets" role="group" aria-label={t("ff.presets")}>
              <span className="muted">{t("ff.presets")}</span>
              {PRESETS.map((p) => (
                <button key={p.label} type="button" className="qbtn sm ff-chip" onClick={() => { setF(p.f); setTried(false); }}>{t(p.label)}</button>
              ))}
            </div>
            <div className="ff-grid" onKeyDown={(e) => { if (e.key === "Enter" && (e.target as HTMLElement).tagName === "INPUT") submit(e as unknown as FormEvent); }}>
              <label className="ff-f">
                <span>{t("ff.substrate")} <span aria-hidden className="ff-req">*</span></span>
                <select ref={first} value={f.sub} onChange={(e) => set("sub", e.target.value as Sub)} aria-required aria-invalid={bad("sub")}>
                  <option value="">{t("ff.choose")}</option>
                  {SUBSTRATES.map((s) => <option key={s} value={s}>{t(`ff.sub.${s}` as Key)}</option>)}
                </select>
              </label>
              <label className="ff-f">
                <span>{t("ff.thickness")} <span aria-hidden className="ff-req">*</span></span>
                <input type="number" inputMode="numeric" min={10} max={999} step={1} value={f.t} onChange={(e) => set("t", e.target.value)} aria-required aria-invalid={bad("t")} />
              </label>
              <label className="ff-f">
                <span>{t("ff.membrane")}</span>
                <select value={f.mem} onChange={(e) => set("mem", e.target.value)}>
                  <option value="">{t("ff.mem_none")}</option>
                  {MEMBRANES.map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
              </label>
              <label className="ff-f">
                <span>{t("ff.mem_t")}</span>
                <input type="number" inputMode="decimal" min={0} max={20} step={0.1} value={f.memT} onChange={(e) => set("memT", e.target.value)} />
              </label>
              <label className="ff-f">
                <span>{t("ff.embed")}</span>
                <input type="number" inputMode="numeric" min={1} max={300} step={1} value={f.embed} onChange={(e) => set("embed", e.target.value)} aria-invalid={bad("embed")} />
              </label>
              <fieldset className="ff-f ff-sleeve">
                <legend>{t("ff.sleeve")}</legend>
                <div className="seg">
                  {(["any", "yes", "no"] as Sleeve[]).map((v) => (
                    <button key={v} type="button" className={f.sleeve === v ? "on" : ""} aria-pressed={f.sleeve === v} onClick={() => set("sleeve", v)}>{t(`ff.sleeve_${v}` as Key)}</button>
                  ))}
                </div>
              </fieldset>
            </div>
            {ok ? (
              <p className="ff-preview"><span className="muted">{t("ff.preview")}</span> {question}</p>
            ) : (
              tried && <p className="ff-need" role="alert">{errs.join(". ")}</p>
            )}
            <div className="ff-actions">
              <button type="button" className="primary" onClick={(e) => submit(e as unknown as FormEvent)} disabled={disabled}>{t("ff.ask")}</button>
            </div>
          </div>
        </>
      )}
    </>
  );
}
