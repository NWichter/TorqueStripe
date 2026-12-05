"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { rememberDemoParam } from "./DemoQuestions";
import { usePathname } from "next/navigation";
import { LANGS, LANG_NAME, useLang, useT, type Key, type Lang } from "../lib/i18n";
import LangMenu from "./LangMenu";
import UserChip from "./UserChip";
import { BRAND } from "../lib/brand";
import { Logo } from "./Logo";
import { useTheme } from "../lib/prefs";
import { AutoIcon, MoonIcon, SunIcon } from "./Icons";
import { mascotCue } from "./mascot/cue";

function LangSwitch() {
  const [lang, setLang] = useLang();
  const { t } = useT();
  useEffect(() => { rememberDemoParam(); }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  return <LangMenu options={LANGS.map((l) => ({ code: l, name: LANG_NAME[l], short: l.toUpperCase() }))} value={lang} onChange={(l) => { setLang(l as Lang); mascotCue("hat", 2600, l); }} label={t("lang.label")} />;
}

function ThemeToggle() {
  const { t } = useT();
  const [theme, setTheme] = useTheme();
  const next = theme === "auto" ? "light" : theme === "light" ? "dark" : "auto";
  return (
    <button type="button" className="iconbtn themebtn" onClick={() => { setTheme(next); if (next === "dark") mascotCue("night", 2600); }} aria-label={`${t("theme.label")}: ${t(`theme.${theme}` as Key)}`} title={`${t("theme.label")}: ${t(`theme.${theme}` as Key)}`}>
      {theme === "dark" ? <MoonIcon /> : theme === "light" ? <SunIcon /> : <AutoIcon />}
    </button>
  );
}

export function Nav() {
  const { t } = useT();
  const path = usePathname() ?? "";
  const team = path.startsWith("/team");
  const cur = (href: string) => (path === href ? ("page" as const) : undefined);
  const [open, setOpen] = useState(false);
  const navRef = useRef<HTMLElement>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  useEffect(() => { setOpen(false); }, [path]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      if (document.querySelector(".topnav .lm-list")) return;
      setOpen(false);
      btnRef.current?.focus();
    };
    const onDown = (e: Event) => {
      if (!navRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onFocus = (e: FocusEvent) => {
      if (!navRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onResize = () => { if (window.innerWidth > 960) setOpen(false); };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("focusin", onFocus);
    window.addEventListener("resize", onResize);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("focusin", onFocus);
      window.removeEventListener("resize", onResize);
    };
  }, [open]);
  const close = () => setOpen(false);
  const pageKey = (
    { "/chat": "nav.chat", "/batch": "nav.batch", "/documents": "nav.documents", "/video": "nav.video" } as Record<string, Key>
  )[path.replace(/(.)\/$/, "$1")] ?? (path.startsWith("/pitch") ? "nav.pitch" : null);
  return (
    <>
      <a className="skip" href="#main">{t("skip")}</a>
      <nav className="topnav" aria-label={t("nav.label")} ref={navRef} data-open={open ? "true" : "false"}>
        <Link href="/" className="brand" aria-label={BRAND.name}><Logo /></Link>
        {pageKey && <span className="nav-page" aria-hidden="true">{" – "}{t(pageKey)}</span>}
        <button ref={btnRef} type="button" className="iconbtn navburger" aria-expanded={open} aria-controls="nav-panel" aria-label={t("nav.menu")} title={t("nav.menu")} onClick={() => setOpen((o) => !o)}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            {open ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
          </svg>
        </button>
        <div className="nav-panel" id="nav-panel">
          <span className="nav-links" onClick={(e) => { if ((e.target as HTMLElement).closest("a")) close(); }}>
            <Link href="/chat" aria-current={cur("/chat")}>{t("nav.chat")}</Link>
            <Link href="/batch" aria-current={cur("/batch")}>{t("nav.batch")}</Link>
            <Link href="/documents" aria-current={cur("/documents")}>{t("nav.documents")}</Link>
            <a href="/pitch/">{t("nav.pitch")}</a>
            <Link href="/video" aria-current={cur("/video")}>{t("nav.video")}</Link>
          </span>
          <span className="nav-tools">
            <UserChip />
            <ThemeToggle />
            {!team && <LangSwitch />}
          </span>
        </div>
      </nav>
    </>
  );
}

export function Footer() {
  const { t } = useT();
  return (
    <footer className="foot">
      <span>{t("foot.note")}</span>
    </footer>
  );
}
