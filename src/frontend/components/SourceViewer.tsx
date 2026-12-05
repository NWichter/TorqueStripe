"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { Source, SourceMeta, TableData, TextData } from "../lib/types";
import { useT } from "../lib/i18n";
import { sourceTitle } from "../lib/sourceLabel";
import { CloseIcon } from "./Icons";
import "./viewer.css";

const api = (id: string, part: string, q: Record<string, string | number | undefined> = {}) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) if (v !== undefined && v !== "") p.set(k, String(v));
  const qs = p.toString();
  return `/api/source/${encodeURIComponent(id)}/${part}${qs ? `?${qs}` : ""}`;
};

export function answerNumbers(answer: string): string[] {
  const nums = (answer.replace(/\[P\d+(?:\.\d+)?\]/g, " ").replace(/\b[A-Z][A-Za-z]*-[\w,.-]*\d[\w,.×x-]*/g, " ").match(/\d+(?:[.,]\d+)?/g) ?? []).map((n) => n.replace(",", "."));
  return [...new Set(nums.filter((n) => n.length >= 2 || n.includes(".")))];
}

const hasNumber = (cell: string, n: string) =>
  new RegExp(String.raw`(?<![\d.,])${n.replace(".", "[.,]")}(?!\d|[.,]\d)`).test(cell);

export function DataTable({ t, values = [] }: { t: TableData; values?: string[] }) {
  const [all, setAll] = useState(false);
  const { t: tr } = useT();
  const hits = new Set<number>();
  const strong = values.filter((v) => v.replace(".", "").length >= 3);
  for (const vs of [strong, values]) {
    if (hits.size || !vs.length) continue;
    t.rows.forEach((r, i) => r.some((c) => vs.some((v) => hasNumber(c, v))) && hits.add(i));
  }
  if (!hits.size && t.match >= 0 && t.match < t.rows.length) hits.add(t.match);
  const near = new Set<number>();
  hits.forEach((i) => [i - 1, i, i + 1].forEach((j) => near.add(j)));
  const collapse = hits.size > 0 && near.size < t.rows.length && !all;
  const hidden = t.rows.length - near.size;
  const wrap = useRef<HTMLDivElement>(null);
  const isHit = (c: string) => values.some((v) => hasNumber(c, v));
  useEffect(() => {
    const w = wrap.current;
    const cell = w?.querySelector<HTMLElement>("td.hitcell");
    if (w && cell && cell.offsetLeft + cell.offsetWidth > w.clientWidth) w.scrollLeft = cell.offsetLeft + cell.offsetWidth - w.clientWidth + 12;
  });
  return (
    <div className="tablewrap" ref={wrap}>
      <table className="datatable">
        <thead><tr>{t.header.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
        <tbody>
          {t.rows.map((r, i) =>
            collapse && !near.has(i) ? null : (
              <tr key={i} className={hits.has(i) ? "hit" : ""}>{r.map((c, j) => <td key={j} className={hits.has(i) && isHit(c) ? "hitcell" : undefined}>{c}</td>)}</tr>
            ),
          )}
        </tbody>
      </table>
      {hits.size > 0 && hidden > 0 && (
        <button className="linkbtn" onClick={() => setAll((a) => !a)}>{all ? tr("table.less") : tr("table.more", { n: hidden })}</button>
      )}
    </div>
  );
}

function useNarrow(): boolean {
  return useSyncExternalStore(
    (cb) => {
      const m = window.matchMedia("(max-width: 639px)");
      m.addEventListener("change", cb);
      return () => m.removeEventListener("change", cb);
    },
    () => window.matchMedia("(max-width: 639px)").matches,
    () => false,
  );
}

type Box = [number, number, number, number];
type Shared = {
  source: Source;
  meta: SourceMeta | null;
  error: string;
  page: number | undefined;
  setPage: (f: (p: number | undefined) => number | undefined) => void;
  table: TableData | null;
  text: TextData | null;
  lo: number;
  hi: number;
  onClose: () => void;
};

export default function SourceViewer({ source, onClose }: { source: Source; onClose: () => void }) {
  const id = source.chunk_id!;
  const narrow = useNarrow();
  const [meta, setMeta] = useState<SourceMeta | null>(null);
  const [error, setError] = useState("");
  const [page, setPage] = useState<number | undefined>(source.page ?? undefined);
  const [table, setTable] = useState<TableData | null>(null);
  const [text, setText] = useState<TextData | null>(null);
  const { t } = useT();

  useEffect(() => {
    fetch(api(id, "meta"))
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((m: SourceMeta) => {
        setMeta(m);
        setPage((p) => p ?? m.page ?? 1);
        if (m.view === "table") fetch(api(id, "table")).then((r) => r.json()).then(setTable);
        if (m.view === "text") fetch(api(id, "text", { h: source.highlight })).then((r) => r.json()).then(setText);
      })
      .catch(() => setError(t("viewer.unavailable")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, source.highlight]);

  const lo = meta?.page_range?.[0] ?? 1;
  const hi = meta?.page_range?.[1] ?? meta?.pages ?? 1;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (meta?.view === "pdf" && e.key === "ArrowRight") setPage((p) => Math.min((p ?? 1) + 1, hi));
      if (meta?.view === "pdf" && e.key === "ArrowLeft") setPage((p) => Math.max((p ?? 1) - 1, lo));
    };
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [onClose, meta, lo, hi]);

  const shared: Shared = { source, meta, error, page, setPage, table, text, lo, hi, onClose };
  return narrow ? <MobileViewer {...shared} /> : <DesktopViewer {...shared} />;
}

function Text({ text }: { text: TextData }) {
  return (
    <div className="textview">
      {text.blocks.map((b, i) => {
        const h = text.highlight && text.highlight.block === i ? text.highlight : null;
        return (
          <div key={i} className={b.current ? "tblock cur" : "tblock"}>
            <span className="loc">{b.locator}</span>
            {h ? <p>{b.text.slice(0, h.start)}<mark>{b.text.slice(h.start, h.end)}</mark>{b.text.slice(h.end)}</p> : <p>{b.text}</p>}
          </div>
        );
      })}
    </div>
  );
}

/** The quote to show: the highlight, or for a short hit ("18 mm") the passage line that contains it. */
function quoteLine(s: Source): string {
  const h = (s.highlight || "").trim();
  const lines = (s.quote || "").replace(/^…/, "").split("\n").map((l) => l.trim()).filter(Boolean);
  if (h.length >= 25 || !lines.length) return h || lines[0] || "";
  return lines.find((l) => l.includes(h)) || h || lines[0];
}

function marked(line: string, h: string) {
  const i = h && h !== line ? line.indexOf(h) : -1;
  if (i < 0) return line;
  return (
    <>
      {line.slice(0, i)}
      <mark>{h}</mark>
      {line.slice(i + h.length)}
    </>
  );
}

function DesktopViewer({ source, meta, error, page, setPage, table, text, lo, hi, onClose }: Shared) {
  const { t } = useT();
  const id = source.chunk_id!;
  const [fit, setFit] = useState(true);
  const [imgError, setImgError] = useState(false);
  const [boxes, setBoxes] = useState<Box[]>([]);
  const [loaded, setLoaded] = useState(false);
  const body = useRef<HTMLDivElement>(null);
  const pageImg = useRef<HTMLImageElement>(null);
  const view = meta?.view;

  useEffect(() => {
    if (view !== "pdf") return;
    setBoxes([]);
    setLoaded(!!pageImg.current?.complete && !!pageImg.current?.naturalWidth);
    fetch(api(id, "highlight", { h: source.highlight, page }))
      .then((r) => (r.ok ? r.json() : { boxes: [] }))
      .then((d) => setBoxes(d.boxes ?? []))
      .catch(() => setBoxes([]));
  }, [id, page, source.highlight, view]);

  useEffect(() => {
    const el = body.current?.querySelector<HTMLElement>(".hlbox, tr.hit, mark");
    if (el && (view !== "pdf" || loaded)) el.scrollIntoView({ block: "center", inline: "nearest" });
  }, [boxes, loaded, fit, view, table, text]);

  return (
    <div className="modal" role="dialog" aria-modal="true" aria-label={t("viewer.title")} onClick={onClose}>
      <div className="panel" onClick={(e) => e.stopPropagation()}>
        <div className="panel-bar">
          <div className="panel-title">
            <b>{sourceTitle(source)}</b>
            <span className="muted">{[source.locator, source.version ? `V${source.version.replace(/^v/i, "")}` : ""].filter(Boolean).join(", ")}</span>
            {source.via && <span className="via">{t("viewer.vision")}</span>}
          </div>
          {view === "pdf" && meta?.pages && (
            <div className="pager">
              <button onClick={() => setPage((p) => Math.max((p ?? 1) - 1, lo))} disabled={(page ?? 1) <= lo} aria-label={t("viewer.prev")}>‹</button>
              <span>{t("viewer.page", { n: page ?? 1 })}</span>
              <button onClick={() => setPage((p) => Math.min((p ?? 1) + 1, hi))} disabled={(page ?? 1) >= hi} aria-label={t("viewer.next")}>›</button>
              <button onClick={() => setFit((f) => !f)}>{fit ? t("viewer.full") : t("viewer.fit")}</button>
            </div>
          )}
          <button className="iconbtn close" onClick={onClose} aria-label={t("ex.close")} autoFocus><CloseIcon size={18} /></button>
        </div>
        {quoteLine(source) && view !== "image" && <blockquote className="dv-quote">“{marked(quoteLine(source), (source.highlight || "").trim())}”</blockquote>}
        {source.nearest && <p className="nearcap">{t("viewer.nearest")}</p>}
        <div className="panel-body" ref={body}>
          {error && <p className="muted">{error}</p>}
          {!meta && !error && <p className="muted">{t("viewer.loading")}</p>}
          {view === "pdf" && (
            <div className={fit ? "pdfpage fit" : "pdfpage"}>
              <div className="pdfwrap">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img ref={pageImg} key={page} src={api(id, "page.png", { h: source.highlight, page })} alt={t("viewer.page_alt", { n: page ?? 1 })} onLoad={() => setLoaded(true)} />
                {!loaded && <p className="muted">{t("viewer.loading")}</p>}
                {loaded && boxes.map((b, i) => (
                  <span key={i} className="hlbox" aria-hidden style={{ left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${(b[2] - b[0]) * 100}%`, height: `${(b[3] - b[1]) * 100}%` }} />
                ))}
              </div>
            </div>
          )}
          {view === "image" && (
            <div className="pdfpage fit">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={api(id, "page.png")} alt={sourceTitle(source)} onError={() => setImgError(true)} style={{ display: "block", width: "auto", maxWidth: "100%", maxHeight: "60vh", margin: "0 auto", objectFit: "contain" }} />
              {imgError && <p className="muted">{t("viewer.no_image")}</p>}
              <blockquote>{source.highlight || source.quote}</blockquote>
            </div>
          )}
          {view === "table" && table && <DataTable t={table} />}
          {view === "text" && text && <Text text={text} />}
        </div>
        <div className="panel-foot muted">
          {t("viewer.foot")} {source.highlight_mode === "fallback" && t("viewer.foot_fallback")}
        </div>
      </div>
    </div>
  );
}

const dist = (a: Touch, b: Touch) => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);

function MobileViewer({ source, meta, error, page, setPage, table, text, lo, hi, onClose }: Shared) {
  const { t } = useT();
  const id = source.chunk_id!;
  const view = meta?.view;
  const cited = source.page ?? meta?.page ?? page;
  const quote = quoteLine(source);
  const scroller = useRef<HTMLDivElement>(null);
  const img = useRef<HTMLImageElement>(null);
  const [zoom, setZoom] = useState(1);
  const zoomRef = useRef(1);
  const [boxes, setBoxes] = useState<Box[]>([]);
  const [away, setAway] = useState(false);
  const [more, setMore] = useState(false);
  const [drag, setDrag] = useState(0);
  const [imgError, setImgError] = useState(false);

  zoomRef.current = zoom;

  useEffect(() => {
    if (view !== "pdf") return;
    setBoxes([]);
    fetch(api(id, "highlight", { h: source.highlight, page }))
      .then((r) => (r.ok ? r.json() : { boxes: [] }))
      .then((d) => setBoxes(d.boxes ?? []))
      .catch(() => setBoxes([]));
  }, [id, page, source.highlight, view]);

  const center = useCallback((): { x: number; y: number } | null => {
    const el = img.current;
    if (!el || !boxes.length) return null;
    const x0 = Math.min(...boxes.map((b) => b[0])), x1 = Math.max(...boxes.map((b) => b[2]));
    const y0 = Math.min(...boxes.map((b) => b[1])), y1 = Math.max(...boxes.map((b) => b[3]));
    return { x: ((x0 + x1) / 2) * el.offsetWidth, y: ((y0 + y1) / 2) * el.offsetHeight };
  }, [boxes]);

  const jump = useCallback(
    (smooth = true) => {
      const sc = scroller.current;
      const c = center();
      if (!sc || !c) return;
      sc.scrollTo({ top: c.y - sc.clientHeight / 2, left: zoomRef.current > 1 ? c.x - sc.clientWidth / 2 : 0, behavior: smooth ? "smooth" : "auto" });
    },
    [center],
  );

  useEffect(() => {
    if (view === "pdf") jump(false);
  }, [boxes, jump, view]);

  useEffect(() => {
    const sc = scroller.current;
    if (!sc) return;
    if (view === "table" || view === "text") {
      sc.querySelector("tr.hit, mark")?.scrollIntoView({ block: "center", inline: "nearest" });
    }
  }, [view, table, text]);

  useEffect(() => {
    setZoom(1);
    setImgError(false);
  }, [page]);

  useEffect(() => {
    const id = requestAnimationFrame(onScroll);
    const t2 = setTimeout(onScroll, 250);
    return () => {
      cancelAnimationFrame(id);
      clearTimeout(t2);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [zoom, boxes]);

  const onScroll = () => {
    const sc = scroller.current;
    const c = center();
    if (!sc || !c) return setAway(false);
    setAway(Math.abs(c.y - (sc.scrollTop + sc.clientHeight / 2)) > sc.clientHeight * 0.4);
  };

  // pinch, double tap, page swipe and swipe-down, one non-passive handler set
  useEffect(() => {
    const sc = scroller.current;
    if (!sc) return;
    let pinch: { d: number; z: number } | null = null;
    let start: { x: number; y: number; t: number; top: number } | null = null;
    let lastTap = 0;
    const zoomTo = (z: number, fx: number, fy: number) => {
      const old = zoomRef.current;
      const nz = Math.min(4, Math.max(1, z));
      if (nz === old) return;
      const px = (sc.scrollLeft + fx) / old, py = (sc.scrollTop + fy) / old;
      zoomRef.current = nz;
      setZoom(nz);
      requestAnimationFrame(() => {
        sc.scrollLeft = px * nz - fx;
        sc.scrollTop = py * nz - fy;
      });
    };
    const rect = () => sc.getBoundingClientRect();
    const ts = (e: TouchEvent) => {
      if (e.touches.length === 2) {
        pinch = { d: dist(e.touches[0], e.touches[1]), z: zoomRef.current };
        start = null;
      } else if (e.touches.length === 1) {
        const tc = e.touches[0];
        start = { x: tc.clientX, y: tc.clientY, t: Date.now(), top: sc.scrollTop };
      }
    };
    const tm = (e: TouchEvent) => {
      if (pinch && e.touches.length === 2) {
        e.preventDefault();
        const r = rect();
        const fx = (e.touches[0].clientX + e.touches[1].clientX) / 2 - r.left;
        const fy = (e.touches[0].clientY + e.touches[1].clientY) / 2 - r.top;
        zoomTo((pinch.z * dist(e.touches[0], e.touches[1])) / pinch.d, fx, fy);
      } else if (start && e.touches.length === 1 && zoomRef.current === 1 && start.top <= 0) {
        const dy = e.touches[0].clientY - start.y;
        const dx = e.touches[0].clientX - start.x;
        if (dy > 0 && dy > Math.abs(dx) * 1.5) setDrag(dy);
      }
    };
    const te = (e: TouchEvent) => {
      if (pinch) {
        if (e.touches.length < 2) pinch = null;
        return;
      }
      if (!start || e.changedTouches.length !== 1) return;
      const tc = e.changedTouches[0];
      const dx = tc.clientX - start.x, dy = tc.clientY - start.y;
      const quick = Date.now() - start.t < 350;
      setDrag(0);
      if (Math.abs(dx) < 10 && Math.abs(dy) < 10 && quick) {
        if (Date.now() - lastTap < 320) {
          const r = rect();
          zoomTo(zoomRef.current > 1 ? 1 : 2.5, tc.clientX - r.left, tc.clientY - r.top);
          lastTap = 0;
        } else lastTap = Date.now();
      } else if (zoomRef.current === 1 && dy > 110 && dy > Math.abs(dx) * 1.5 && start.top <= 0) {
        onClose();
      } else if (zoomRef.current === 1 && view === "pdf" && Math.abs(dx) > 70 && Math.abs(dx) > Math.abs(dy) * 1.5) {
        setPage((p) => Math.min(hi, Math.max(lo, (p ?? 1) + (dx < 0 ? 1 : -1))));
      }
      start = null;
    };
    sc.addEventListener("touchstart", ts, { passive: true });
    sc.addEventListener("touchmove", tm, { passive: false });
    sc.addEventListener("touchend", te, { passive: true });
    return () => {
      sc.removeEventListener("touchstart", ts);
      sc.removeEventListener("touchmove", tm);
      sc.removeEventListener("touchend", te);
    };
  }, [view, lo, hi, onClose, setPage]);

  const p = page ?? 1;
  return (
    <div className="mv" role="dialog" aria-modal="true" aria-label={t("viewer.title")} style={drag ? { transform: `translateY(${Math.min(drag, 200)}px)`, opacity: 1 - Math.min(drag, 200) / 400 } : undefined}>
      <div className="mv-top">
        <div className="mv-handle" aria-hidden />
        {view === "pdf" && meta?.pages ? (
          <div className="mv-pager">
            <button type="button" onClick={() => setPage((x) => Math.max(lo, (x ?? 1) - 1))} disabled={p <= lo} aria-label={t("viewer.prev")}>‹</button>
            <span aria-live="polite">{t("viewer.page", { n: p })}{p === cited ? ` (${t("viewer.cited")})` : ""}</span>
            <button type="button" onClick={() => setPage((x) => Math.min(hi, (x ?? 1) + 1))} disabled={p >= hi} aria-label={t("viewer.next")}>›</button>
            {p !== cited && cited ? (
              <button type="button" className="mv-link" onClick={() => setPage(() => cited)}>{t("viewer.page", { n: cited })} ({t("viewer.cited")})</button>
            ) : null}
          </div>
        ) : (
          <span className="mv-loc">{source.locator}</span>
        )}
        <button type="button" className="iconbtn mv-close" onClick={onClose} aria-label={t("ex.close")} autoFocus><CloseIcon size={22} /></button>
      </div>
      <div className="mv-scroll" ref={scroller} onScroll={onScroll}>
        {error && <p className="muted mv-pad">{error}</p>}
        {!meta && !error && <p className="muted mv-pad">{t("viewer.loading")}</p>}
        {view === "pdf" && (
          <div className="mv-page" style={{ width: `${zoom * 100}%` }}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img ref={img} src={api(id, "page.png", { h: source.highlight, page })} alt={`${t("viewer.page_alt", { n: p })}`} draggable={false} onLoad={() => jump(false)} />
          </div>
        )}
        {view === "image" && (
          <div className="mv-page" style={{ width: `${zoom * 100}%` }}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={api(id, "page.png")} alt={source.title} onError={() => setImgError(true)} />
            {imgError && <p className="muted mv-pad">{t("viewer.no_image")}</p>}
          </div>
        )}
        {view === "table" && table && <div className="mv-pad"><DataTable t={table} /></div>}
        {view === "text" && text && <div className="mv-pad"><Text text={text} /></div>}
      </div>
      {view === "pdf" && away && boxes.length > 0 && (
        <button type="button" className="mv-jump" onClick={() => jump(true)}>{t("viewer.jump")}</button>
      )}
      <div className="mv-bar">
        {source.nearest && <p className="nearcap">{t("viewer.nearest")}</p>}
        <div className="mv-meta">
          <b>{sourceTitle(source)}</b>
          <span>{[view === "pdf" ? t("viewer.page", { n: p }) : source.locator, source.version ? `V${source.version.replace(/^v/i, "")}` : ""].filter(Boolean).join(", ")}</span>
        </div>
        {quote && (
          <button type="button" className={more ? "mv-quote open" : "mv-quote"} onClick={() => setMore((m) => !m)} aria-expanded={more}>
            “{marked(quote, (source.highlight || "").trim())}”
            <span className="mv-more">{more ? t("viewer.less") : t("viewer.more")}</span>
          </button>
        )}
      </div>
    </div>
  );
}
