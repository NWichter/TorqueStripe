"use client";

import { FormEvent, KeyboardEvent, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { Source } from "../../lib/types";
import { ChatError, ChatResponse, ChatBody, Found, HistoryTurn, Msg, historyOf, sendChat } from "../../lib/chat";
import { useT, type Key } from "../../lib/i18n";
import Thinking, { StageMark } from "../../components/Thinking";
import Evidence from "../../components/Evidence";
import AnswerText, { prepare } from "../../components/AnswerText";
import { plainPlace, sourceTitle } from "../../lib/sourceLabel";
import Feedback from "../../components/Feedback";
import AnswerModels from "../../components/Model3DButton";
import Disclosure from "../../components/Disclosure";
import VerdictLead from "../../components/VerdictLead";
import { DetailSelect } from "../../components/Prefs";
import Toggle3D from "../../components/Toggle3D";
import { useDetail, useDisclosure } from "../../lib/prefs";
import TimeHint from "../../components/TimeHint";
import ClearButton from "../../components/ClearButton";
import TechDetails from "../../components/TechDetails";
import DemoQuestions, { useDemoMode } from "../../components/DemoQuestions";
import LatencyTag from "../../components/LatencyTag";
import { ExamplesGallery } from "../../components/Examples";
import { ProjectPicker } from "../../components/ProjectPanel";
import TeamBox, { ProjectChip } from "../../components/TeamBox";
import FastenerFinder from "../../components/FastenerFinder";
import { useProjectId, useProjects } from "../../lib/projects";
import { InfoIcon, NoteIcon, PlusIcon } from "../../components/Icons";
import { chatMood, mascotCue } from "../../components/mascot";
import dynamic from "next/dynamic";
import "../../components/chat.css";
import "../../components/ux.css";

const SourceViewer = dynamic(() => import("../../components/SourceViewer"), { ssr: false });
const AskEngineer = dynamic(() => import("../../components/AskEngineer"), { ssr: false });
const ProjectPanel = dynamic(() => import("../../components/ProjectPanel"), { ssr: false });
const Mascot = dynamic(() => import("../../components/mascot/Mascot"), { ssr: false });

const STORE = "aiv-chat-v1";
const ARCHIVE = "aiv-convs-v1";
const MAX_ARCHIVE = 12;

type Conv = { id: number; ts: number; title: string; msgs: Msg[] };

function slimMsgs(msgs: Msg[]): Msg[] {
  return msgs.map((m) => (m.role === "assistant" && m.res ? { ...m, res: { ...m.res, retrieval: undefined } } : m));
}

function readArchive(): Conv[] {
  try {
    return JSON.parse(localStorage.getItem(ARCHIVE) ?? "[]");
  } catch {
    return [];
  }
}
const TIMING: [string, Key][] = [
  ["understand", "chat.t_understand"],
  ["translate", "chat.t_read"],
  ["retrieve", "chat.t_search"],
  ["llm", "chat.t_answer"],
  ["validate", "chat.t_check"],
];

export default function ChatPage() {
  const { t } = useT();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [finishing, setFinishing] = useState(false);
  const [marks, setMarks] = useState<StageMark[]>([]);
  const [startedAt, setStartedAt] = useState(0);
  const [viewer, setViewer] = useState<Source | null>(null);
  const [ready, setReady] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [archive, setArchive] = useState<Conv[]>([]);
  const [showLoader, setShowLoader] = useState(false);
  const [found, setFound] = useState<Found[]>([]);
  const [draft, setDraft] = useState("");
  const [detail] = useDetail();
  const [projectId, setProjectId] = useProjectId();
  const [panel, setPanel] = useState(false);
  const [pver, setPver] = useState(0);
  const projects = useProjects(pver);
  const activeProject = projects.find((p) => p.id === projectId);
  const bottom = useRef<HTMLDivElement>(null);
  const area = useRef<HTMLTextAreaElement>(null);
  const composer = useRef<HTMLFormElement>(null);
  const counter = useRef(0);
  const loaderShown = useRef(false);
  const [slow, setSlow] = useState(false);
  const [atEnd, setAtEnd] = useState(true);
  const lastQuestion = useRef("");
  const [narrow, setNarrow] = useState(false);
  const demo = useDemoMode();

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 520px)");
    const on = () => setNarrow(mq.matches);
    on();
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);

  useEffect(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem(STORE) ?? "null");
      sessionStorage.removeItem(STORE);
      const first = (saved?.msgs as Msg[] | undefined)?.find((m) => m.role === "user");
      if (first && first.role === "user") {
        const next = [{ id: Date.now(), ts: Date.now(), title: first.text.slice(0, 90), msgs: slimMsgs(saved.msgs) }, ...readArchive()].slice(0, MAX_ARCHIVE);
        localStorage.setItem(ARCHIVE, JSON.stringify(next));
      }
      setArchive(readArchive());
    } catch {}
    setReady(true);
  }, []);

  useEffect(() => {
    if (!ready) return;
    try {
      const slim = msgs.map((m) => (m.role === "assistant" && m.res ? { ...m, res: { ...m.res, retrieval: undefined } } : m));
      sessionStorage.setItem(STORE, JSON.stringify({ msgs: slim }));
    } catch {}
  }, [msgs, ready]);

  useEffect(() => {
    const el = bottom.current;
    if (!el) return;
    el.style.scrollMarginBottom = `${(composer.current?.offsetHeight ?? 0) + 12}px`;
    el.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "end" });
  }, [msgs, marks.length, busy]);

  useEffect(() => {
    if (!busy) return setShowLoader(false);
    const t0 = setTimeout(() => {
      loaderShown.current = true;
      setShowLoader(true);
    }, 200);
    return () => clearTimeout(t0);
  }, [busy]);

  useEffect(() => {
    if (!busy) return setSlow(false);
    const t0 = setTimeout(() => setSlow(true), 8000);
    return () => clearTimeout(t0);
  }, [busy]);

  useEffect(() => {
    let raf = 0;
    const check = () => {
      raf = 0;
      const b = bottom.current?.getBoundingClientRect().top ?? 0;
      const c = composer.current?.getBoundingClientRect().top ?? 0;
      setAtEnd(b <= c + 2);
    };
    const on = () => {
      if (!raf) raf = requestAnimationFrame(check);
    };
    window.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    on();
    return () => {
      window.removeEventListener("scroll", on);
      window.removeEventListener("resize", on);
      cancelAnimationFrame(raf);
    };
  }, [msgs, busy]);

  useEffect(() => {
    if (viewer) mascotCue("viewer", 2600);
  }, [viewer]);

  useEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 160) + "px";
  }, [text]);

  async function send(raw: string, opts?: { fresh?: boolean; newChat?: boolean }) {
    const message = raw.trim();
    if (!message || busy) return;
    const history = opts?.newChat ? [] : historyOf(msgs);
    lastQuestion.current = message;
    const user: Msg = { id: ++counter.current, role: "user", text: message };
    setMsgs((m) => (opts?.newChat ? [user] : [...m, user]));
    setText("");
    setMarks([]);
    setFound([]);
    setDraft("");
    loaderShown.current = false;
    const t0 = Date.now();
    setStartedAt(t0);
    setBusy(true);
    const body: ChatBody = { message, history, detail, ...(activeProject ? { project_id: activeProject.id } : {}), ...(opts?.fresh || demo ? { fresh: true } : {}) };
    let reply: Msg;
    try {
      const res = await sendChat(body, (stage, at, info) => {
        setMarks((m) => [...m, { stage, at }]);
        if (info?.found?.length) setFound(info.found);
      }, setDraft);
      reply = { id: ++counter.current, role: "assistant", res };
    } catch (e) {
      reply = { id: ++counter.current, role: "assistant", error: e instanceof Error && !/^\d+$/.test(e.message) ? e.message : t("err.generic"), busy: e instanceof ChatError && e.kind === "busy", net: e instanceof ChatError && e.kind === "network" };
    }
    if (reply.role === "assistant" && reply.res && loaderShown.current && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setFinishing(true);
      await new Promise((r) => setTimeout(r, 600));
      setFinishing(false);
    }
    setMsgs((m) => [...m, reply]);
    setBusy(false);
  }

  function demoPick(q: string) {
    if (busy) return;
    reset();
    mascotCue("point", 1000);
    send(q, { fresh: true, newChat: true });
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    send(text);
  }
  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send(text);
    } else if (e.key === "Escape" && text) {
      e.preventDefault();
      clearInput();
    }
  }
  function clearInput() {
    setText("");
    area.current?.focus();
  }
  function openConv(c: Conv) {
    setMsgs(c.msgs);
    counter.current = c.msgs.reduce((m, x) => Math.max(m, x.id), 0);
  }
  function clearArchive() {
    try {
      localStorage.removeItem(ARCHIVE);
    } catch {}
    setArchive([]);
  }
  function retry(id: number) {
    const i = msgs.findIndex((m) => m.id === id);
    const u = msgs[i - 1];
    if (busy || !u || u.role !== "user") return;
    setMsgs((m) => m.slice(0, i - 1));
    setTimeout(() => send(u.text), 0);
  }
  function reset() {
    if (busy) return;
    setConfirming(false);
    const first = msgs.find((m) => m.role === "user");
    if (first && first.role === "user") {
      const next = [{ id: Date.now(), ts: Date.now(), title: first.text.slice(0, 90), msgs: slimMsgs(msgs) }, ...readArchive()].slice(0, MAX_ARCHIVE);
      try {
        localStorage.setItem(ARCHIVE, JSON.stringify(next));
      } catch {}
      setArchive(next);
    }
    if (msgs.length) mascotCue("broom", 2200);
    setMsgs([]);
    setText("");
    setViewer(null);
    try {
      sessionStorage.removeItem(STORE);
    } catch {}
  }

  return (
    <main className="chat">
      <div className="chat-head">
        <h1>{t("chat.title")}</h1>
        {confirming ? (
          <span className="confirm" role="alertdialog" aria-label={t("clear.confirm")}>
            {t("clear.confirm")}
            <button type="button" className="ghost sm" onClick={reset} autoFocus>{t("clear.yes")}</button>
            <button type="button" className="ghost sm" onClick={() => setConfirming(false)}>{t("clear.cancel")}</button>
          </span>
        ) : msgs.length > 0 ? (
          <button type="button" className="ctl" onClick={() => (msgs.length > 2 ? setConfirming(true) : reset())} disabled={busy}>
            <PlusIcon />{t("chat.new")}
          </button>
        ) : null}
      </div>

      <div className="thread" aria-live="off">
        {ready && msgs.length === 0 && !busy && (
          <section className="empty">
            <h2>{t("chat.empty_title")}</h2>
            <p>{t("chat.empty_text")}</p>
            <ExamplesGallery onPick={(q) => { mascotCue("point", 1000); send(q); }} />
            {archive.length > 0 && (
              <div className="convs">
                <div className="convs-head">
                  <h2>{t("conv.title")}</h2>
                  <button type="button" className="qbtn sm" onClick={clearArchive}>{t("conv.clear")}</button>
                </div>
                <ul>
                  {archive.map((c) => (
                    <li key={c.id}>
                      <button type="button" onClick={() => openConv(c)}>
                        <span className="convt">{c.title}</span>
                        <span className="muted">{new Date(c.ts).toLocaleDateString()}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        )}
        {msgs.map((m, i) =>
          m.role === "user" ? (
            <div key={m.id} className="row user">
              <div className="bubble user-b">
                {m.text}
              </div>
            </div>
          ) : (
            <div key={m.id} className="row">
              <Assistant msg={m} open={setViewer} onRetry={() => retry(m.id)} question={(msgs[i - 1] as { text?: string } | undefined)?.text ?? ""} chat={historyOf(msgs.slice(0, i + 1))} />
            </div>
          ),
        )}
        {busy && showLoader && (
          <div className="row">
            <div className="bubble bot">
              <Thinking marks={marks} startedAt={startedAt} done={finishing} />
              {!finishing && <TimeHint startedAt={startedAt} />}
              {found.length > 0 && (
                <p className="foundrow" aria-live="polite">
                  <span className="muted">{t("found.label")}</span>
                  {found.map((f) => (
                    f.chunk_id ? (
                      <button type="button" key={f.title + f.locator} className="foundchip linkchip" onClick={() => setViewer({ id: "", title: f.title, file: "", locator: f.locator, quote: "", chunk_id: f.chunk_id, page: f.page ?? null, kind: f.kind })}>
                        {sourceTitle(f)}, {plainPlace(f, t)}
                      </button>
                    ) : (
                      <span key={f.title + f.locator} className="foundchip" title={t("found.checking")}>
                        {sourceTitle(f)}, {plainPlace(f, t)}
                      </span>
                    )
                  ))}
                  <span className="muted">{t("found.checking")}</span>
                </p>
              )}
              {draft && !finishing && (
                <p className="draftrow" aria-live="off">
                  <span className="muted">{t("stream.draft")}</span> {draft}
                </p>
              )}
            </div>
          </div>
        )}
        <div ref={bottom} />
      </div>

      {demo && <DemoQuestions variant="rail" onPick={demoPick} disabled={busy} />}
      <form className="composer" onSubmit={submit} ref={composer}>
        {demo && <DemoQuestions variant="inline" onPick={demoPick} disabled={busy} />}
        <label htmlFor="msg" className="sr">
          {t("chat.message")}
        </label>
        <div className="inputrow">
          <div className="inputwrap grow">
            <textarea
              id="msg"
              ref={area}
              rows={1}
              readOnly={busy}
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={onKey}
              placeholder={t(narrow ? "chat.placeholder_short" : "chat.placeholder")}
            />
            {text && <ClearButton onClick={clearInput} disabled={busy} />}
          </div>
          <button className="primary send" type="submit" aria-busy={busy} disabled={busy || !text.trim()}>
            {busy ? "…" : t("chat.send")}
          </button>
        </div>
        <div className="toolrow" role="group" aria-label={t("tools.label")}>
          <DetailSelect />
          <Toggle3D />
          <FastenerFinder onAsk={send} disabled={busy} />
          <ProjectPicker projects={projects} value={activeProject?.id ?? ""} onChange={(id) => { setProjectId(id); if (id) mascotCue("blueprint", 2600); }} />
          {activeProject && (
            <button type="button" className="ctl projbtn" onClick={() => setPanel(true)} aria-label={t("proj.open", { n: activeProject.notes_count })}>
              <NoteIcon /><span className="pb-full">{t("proj.open", { n: activeProject.notes_count })}</span><span className="pb-n" aria-hidden>{activeProject.notes_count}</span>
            </button>
          )}
        </div>
        <Mascot {...moodProps(chatMood({ ready, busy, slow, stages: marks.map((m) => m.stage), found: found.length, msgs, typing: !!text.trim() && !busy, question: lastQuestion.current }))} away={!atEnd} />
      </form>
      {panel && activeProject && <ProjectPanel id={activeProject.id} refresh={pver} onClose={() => { setPanel(false); setPver((v) => v + 1); }} />}
      {viewer && <SourceViewer source={viewer} onClose={() => setViewer(null)} />}
    </main>
  );
}

function moodProps(m: { id: string; key: string }) {
  return { mood: m.id, moodKey: m.key };
}

const TONE = { high: "high", medium: "mid", low: "low" } as const;
const NOT_IN_RANGE = "catalogue:variant_missing";

function ConfDot({ text, word, tone, title, detail }: { text: string; word: string; tone: "high" | "mid" | "low"; title: string; detail: string[] }) {
  const { t } = useT();
  const [info, setInfo] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number; maxH: number } | null>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const pop = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (!info) {
      setPos(null);
      return;
    }
    const b = btn.current?.getBoundingClientRect();
    const el = pop.current;
    if (!b || !el) return;
    const vw = document.documentElement.clientWidth;
    const vh = window.innerHeight;
    const gap = 8;
    const w = Math.min(320, vw - 2 * gap);
    el.style.width = `${w}px`;
    const h = el.scrollHeight;
    const floor = Math.min(vh, document.querySelector(".composer")?.getBoundingClientRect().top ?? vh) - gap;
    const below = floor - (b.bottom + 6);
    const above = b.top - 6 - gap;
    const useBelow = below >= h || below >= above;
    const maxH = Math.max(120, Math.min(h, useBelow ? below : above));
    const top = useBelow ? b.bottom + 6 : b.top - 6 - maxH;
    const left = Math.min(Math.max(gap, b.right - w), vw - w - gap);
    setPos({ left, top: Math.max(gap, top), maxH });
  }, [info]);

  useEffect(() => {
    if (!info) return;
    const close = () => setInfo(false);
    const down = (e: Event) => {
      const n = e.target as Node;
      if (!pop.current?.contains(n) && !btn.current?.contains(n)) close();
    };
    const key = (e: globalThis.KeyboardEvent) => e.key === "Escape" && (close(), btn.current?.focus());
    const t0 = Date.now();
    const scroll = (e: Event) => {
      if (Date.now() - t0 > 250 && !pop.current?.contains(e.target as Node)) close();
    };
    document.addEventListener("pointerdown", down, true);
    document.addEventListener("keydown", key);
    window.addEventListener("scroll", scroll, true);
    window.addEventListener("resize", close);
    return () => {
      document.removeEventListener("pointerdown", down, true);
      document.removeEventListener("keydown", key);
      window.removeEventListener("scroll", scroll, true);
      window.removeEventListener("resize", close);
    };
  }, [info]);

  return (
    <span className="confwrap">
      <span className={`confdot ${tone}`} title={title} aria-label={text} role="img">
        <span className="dot" aria-hidden />
        <span className="cl-full" aria-hidden>{text}</span>
        <span className="cl-short" aria-hidden>{t("conf.short", { l: word })}</span>
      </span>
      <button ref={btn} type="button" className="iconbtn confinfo" aria-expanded={info} aria-label={t("conf.info")} title={t("conf.info")} onClick={() => setInfo((v) => !v)}><InfoIcon /></button>
      {info &&
        createPortal(
          <div ref={pop} className="confpop" role="note" style={pos ? { left: pos.left, top: pos.top, maxHeight: pos.maxH } : { left: 0, top: 0, visibility: "hidden" }}>
            {detail.map((d, i) => <span key={i} className={i ? "confwhy" : "conflvl"}>{d}</span>)}
            <span className="confhow">{t("conf.info")}</span>
          </div>,
          document.body,
        )}
    </span>
  );
}

function Assistant({ msg, open: openRaw, onRetry, question, chat }: { msg: Extract<Msg, { role: "assistant" }>; open: (s: Source) => void; onRetry: () => void; question: string; chat: HistoryTurn[] }) {
  const { t } = useT();
  const [discOpen, setDiscOpen] = useDisclosure();
  const res: ChatResponse | undefined = msg.res;
  if (!res) {
    return (
      <div className="bubble bot err">
        <span className="badge err">{msg.busy ? t("badge.busy") : msg.net ? t("badge.network") : t("badge.unavailable")}</span>
        <div className="errbox">
          <p className="answer">{msg.error}</p>
          <button type="button" className="ghost" onClick={onRetry}>{t("err.retry")}</button>
        </div>
      </div>
    );
  }
  const kind = res.status;
  const level = res.evidence?.level;
  const notInRange = kind === "no_answer" && res.rule === NOT_IN_RANGE;
  const weak = kind === "answer" && res.confidence_level === "low";
  const icon = kind === "answer" ? (weak ? "!" : "✓") : kind === "clarify" ? "?" : kind === "no_question" || notInRange ? "–" : "∅";
  const specific = kind === "no_answer" && !notInRange && res.reason && res.reason !== "not_in_documents";
  const label = notInRange ? t("badge.not_in_range") : specific ? t(`reason.${res.reason}` as Key) : t(`badge.${kind}` as Key);
  const tm: Record<string, number> = res.timings_ms ?? {};
  const p = prepare(res.answer, res.sources);
  const open = notInRange ? (s: Source) => openRaw({ ...s, nearest: true }) : openRaw;
  const lvlText = level ? t("evidence.label", { l: t(`evidence.${level}` as Key) }) : "";
  const tone = kind === "answer" && res.confidence_level ? TONE[res.confidence_level] : null;
  const confWord = tone ? t(`conf.${tone}` as Key) : "";
  const confText = tone ? t("conf.label", { l: confWord }) : "";
  return (
    <div className={`bubble bot ${kind}${notInRange ? " notrange" : ""}`}>
      {res.standalone_question && <div className="understood">{t("chat.understood", { q: res.standalone_question })}</div>}
      <div className="badges">
        <span className={`badge ${kind}${weak ? " weak" : ""}${notInRange ? " notrange" : ""}`}>
          <span aria-hidden>{icon}</span> {label}
        </span>
      </div>
      <VerdictLead res={res} />
      <AnswerText p={p} open={open} kind={kind} weak={weak} />
      {(kind === "answer" || kind === "no_answer") && !discOpen && p.sources.length > 0 && (
        <p className="srcline">
          <span className="muted">{t("ans.from")}</span>
          {p.sources.slice(0, 3).map((s, i) => (
            <button key={s.id} type="button" className="srcchip" onClick={() => open(s)} disabled={!s.chunk_id} title={s.file || s.title}>
              <span className="sid">{i + 1}</span>
              <span className="srct">{sourceTitle(s).replace(/_/g, " ")}</span>
              <span className="srcp">{plainPlace(s, t)}</span>
            </button>
          ))}
          {p.sources.length > 3 && <button type="button" className="qbtn sm" onClick={() => setDiscOpen(true)}>+{p.sources.length - 3}</button>}
        </p>
      )}
      {kind === "no_answer" && res.reason === "not_in_documents" && <p className="srcline muted">{t("ans.searched")}</p>}
      {kind === "answer" && <AnswerModels res={res} open={open} asked={question} />}
      {res.product_image && (
        <button type="button" className="scard pimg" onClick={() => open({ id: "img", title: res.product_image!.title, file: "", locator: "image", quote: "", chunk_id: res.product_image!.chunk_id, kind: "image" })} style={{ display: "flex", alignItems: "center", gap: 10, marginTop: 8, maxWidth: "100%" }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`/api/source/${encodeURIComponent(res.product_image.chunk_id)}/image.jpg?w=160`} alt="" width={64} height={64} style={{ objectFit: "cover", borderRadius: 6, flex: "none" }} />
          <span className="st">{sourceTitle({ title: res.product_image.title, kind: "image", locator: "image" })}</span>
        </button>
      )}
      {res.secondary_only && <p className="teamonly">{t("chat.team_only")}</p>}
      {res.project && <ProjectChip project={res.project} />}
      {kind === "clarify" && <p className="hint">{t("chat.clarify_hint")}</p>}
      {!!res.secondary_sources?.length && <TeamBox items={res.secondary_sources} />}
      <Disclosure count={p.sources.length} right={
          <span className="discact">
            {(kind === "answer" || kind === "no_answer" || kind === "clarify") && <LatencyTag ms={res.latency_ms} cached={res.cached || res.cache === "hit"} rule={!!res.rule} />}
            {tone && <ConfDot text={confText} word={confWord} tone={tone} title={[confText, lvlText, ...(res.evidence?.reasons ?? [])].filter(Boolean).join("\n")} detail={[lvlText, ...(res.evidence?.reasons ?? []).slice(0, 3)].filter(Boolean)} />}
            <Feedback logId={res.log_id} projectId={res.project?.id} />
          </span>
        }>
        {kind === "answer" && p.sources.length > 0 && <Evidence sources={p.sources} answer={p.body} open={open} />}
        {p.sources.length > 0 && (
          <div className="cards" aria-label={t("chat.sources")}>
            {p.sources.map((s, i) => (
              <button key={s.id} className="scard" onClick={() => open(s)} disabled={!s.chunk_id} title={s.file || s.title}>
                <span className="sid">{i + 1}</span>
                <span className="st">{sourceTitle(s)}</span>
                <span className="sl">{plainPlace(s, t, true)}</span>
              </button>
            ))}
          </div>
        )}
        {!res.debug && kind === "answer" && (
          <details className="tech timings">
            <summary>{t("tech.title")}</summary>
            <span>{(res.latency_ms / 1000).toFixed(1)} s, {res.model}</span>
            <div>
              {TIMING.filter(([k]) => tm[k] !== undefined).map(([k, l]) => (
                <span key={k}>
                  {t(l)} {(tm[k] / 1000).toFixed(1)} s
                </span>
              ))}
              {res.tokens && <span>{t("chat.tokens", { i: res.tokens.input, o: res.tokens.output })}</span>}
            </div>
          </details>
        )}
        <TechDetails debug={res.debug} />
      </Disclosure>
      <AskEngineer logId={res.log_id} question={question} chat={chat} projectId={res.project?.id} suggested={!!res.engineer?.suggested} />
    </div>
  );
}
