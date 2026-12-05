"use client";

import { KeyboardEvent, ReactNode, useEffect, useId, useRef, useState } from "react";
import { FLAGS } from "./Flags";
import { Chevron } from "./Icons";
import "./ux.css";

type LangOption = { code: string; name: string; short?: string };

export default function LangMenu({ options, value, onChange, label, icon, prefix }: { options: LangOption[]; value: string; onChange: (code: string) => void; label: string; icon?: ReactNode; prefix?: string }) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const id = useId();
  const current = options.find((o) => o.code === value) ?? options[0];

  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent | TouchEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", away);
    document.addEventListener("touchstart", away);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("touchstart", away);
    };
  }, [open]);

  function openMenu() {
    setActive(Math.max(0, options.findIndex((o) => o.code === value)));
    setOpen(true);
  }
  function pick(i: number) {
    setOpen(false);
    btn.current?.focus();
    if (options[i].code !== value) onChange(options[i].code);
  }
  function onKey(e: KeyboardEvent) {
    if (!open) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        openMenu();
      }
      return;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      setOpen(false);
      btn.current?.focus();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => (a + 1) % options.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => (a - 1 + options.length) % options.length);
    } else if (e.key === "Home") {
      e.preventDefault();
      setActive(0);
    } else if (e.key === "End") {
      e.preventDefault();
      setActive(options.length - 1);
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      pick(active);
    } else if (e.key === "Tab") {
      setOpen(false);
    }
  }

  return (
    <div className="lm" ref={root} onKeyDown={onKey}>
      <button
        ref={btn}
        type="button"
        className="lm-btn"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-label={current.short ? `${current.short} – ${label}: ${current.name}` : `${label}: ${current.name}`}
        onClick={() => (open ? setOpen(false) : openMenu())}
      >
        {icon ?? FLAGS[current.code]}
        {prefix && <span className="lm-k">{prefix}</span>}
        <span className="lm-name">{current.short ?? current.name}</span>
        <span className="lm-caret"><Chevron size={12} /></span>
      </button>
      {open && (
        <ul id={`${id}-list`} className="lm-list" role="listbox" aria-label={label} aria-activedescendant={`${id}-o${active}`} tabIndex={-1} ref={(el) => el?.focus()}>
          {options.map((o, i) => (
            <li key={o.code} id={`${id}-o${i}`} role="option" aria-selected={o.code === value} lang={FLAGS[o.code] ? o.code : undefined} className={`lm-opt${i === active ? " act" : ""}${o.code === value ? " sel" : ""}`} onMouseEnter={() => setActive(i)} onClick={() => pick(i)}>
              {FLAGS[o.code]}
              <span>{o.name}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
