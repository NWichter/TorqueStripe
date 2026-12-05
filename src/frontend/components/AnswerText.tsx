"use client";

import { Fragment, ReactNode } from "react";
import type { Source } from "../lib/types";
import { useT } from "../lib/i18n";
import { plainPlace, sourceTitle } from "../lib/sourceLabel";
import { TOKEN, clampRows, clauseColumns, enumerated, isEngineerLine, itemColumns, lead, normValue, selection } from "../lib/answerShape";

const CONF = /^[ \t]*(AI confidence|KI[- ]Konfidenz|Confiance IA|Affidabilità IA|Fidanza IA)[ \t]*:[ \t]*([^\n]+?)[ \t]*$/im;
const CITE = /[[(]P(\d+)(?:\.\d+)?[\])]/g;
const CITES = /((?:\s*[[(]P\d+(?:\.\d+)?[\])])+)/g;

type Prepared = { body: string; confidence: string | null; sources: Source[]; num: (id: string) => number | undefined };

const sourceKey = (s: Source) => `${s.file || s.title}|${s.page ?? ""}|${s.locator}`;

/** One card per document page, numbered in the order the answer cites them; the confidence line split off. */
export function prepare(answer: string, sources: Source[]): Prepared {
  const m = CONF.exec(answer);
  const body = (m ? answer.slice(0, m.index) + answer.slice(m.index + m[0].length) : answer).replace(/\n{3,}/g, "\n\n").trim();
  const alias = new Map<string, string>();
  const kept = new Map<string, Source>();
  for (const s of sources) {
    const k = sourceKey(s);
    const first = kept.get(k);
    if (first) alias.set(s.id, first.id);
    else kept.set(k, s);
  }
  const base = (id: string) => alias.get(id) ?? id;
  const order: string[] = [];
  for (const c of body.matchAll(CITE)) {
    const id = base(`P${c[1]}`);
    if (!order.includes(id) && [...kept.values()].some((s) => s.id === id)) order.push(id);
  }
  const list = [...kept.values()].sort((a, b) => rank(order, a.id) - rank(order, b.id));
  const numbers = new Map(list.map((s, i) => [s.id, i + 1]));
  return {
    body,
    confidence: m ? `${m[1]}: ${m[2]}` : null,
    sources: list,
    num: (id) => numbers.get(base(id)),
  };
}

const rank = (order: string[], id: string) => {
  const i = order.indexOf(id);
  return i < 0 ? 1000 : i;
};

type Open = (s: Source) => void;

function Inline({ text, p, open }: { text: string; p: Prepared; open: Open }) {
  const { t } = useT();
  const parts = text.split(CITES);
  return (
    <>
      {parts.map((part, i) => {
        if (i % 2 === 1) {
          const ids = [...new Set([...part.matchAll(CITE)].map((c) => `P${c[1]}`))];
          const nums = [...new Set(ids.map((id) => p.num(id)).filter((n): n is number => n !== undefined))].sort((a, b) => a - b);
          if (!nums.length) return null;
          return (
            <span key={i} className="cites">
              {" "}
              {nums.map((n, k) => {
                const src = p.sources[n - 1];
                return (
                  <Fragment key={n}>
                    {k > 0 && <span className="csep" aria-hidden>,</span>}
                    <button type="button" className="cite" onClick={() => src.chunk_id && open(src)} disabled={!src.chunk_id} title={`${sourceTitle(src)}, ${plainPlace(src, t)}`}>
                      <span className="cbr" aria-hidden>[</span>{n}<span className="cbr" aria-hidden>]</span>
                    </button>
                  </Fragment>
                );
              })}
            </span>
          );
        }
        return <Fragment key={i}>{bold(part)}</Fragment>;
      })}
    </>
  );
}

function bold(text: string): ReactNode[] {
  return text.split(/(\*\*[^*\n]+\*\*)/g).map((s, i) => (/^\*\*[^*]+\*\*$/.test(s) ? <strong key={i}>{tokens(s.slice(2, -2))}</strong> : <Fragment key={i}>{tokens(s.replace(/<\/?[a-z][^>]*>/gi, ""))}</Fragment>));
}

/** Material numbers get the stripe marker; values with units and product codes never break across lines. */
function tokens(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let at = 0;
  for (const m of text.matchAll(TOKEN)) {
    const i = m.index ?? 0;
    if (i > at) out.push(text.slice(at, i));
    if (m[1]) out.push(<mark key={i} className="stripe">{m[1]}</mark>);
    else if (m[2]) out.push(<span key={i} className="qty">{normValue(m[2])}</span>);
    else out.push(<span key={i} className="pcode">{m[3]}</span>);
    at = i + m[0].length;
  }
  if (at < text.length) out.push(text.slice(at));
  return out;
}

const BULLET = /^\s*(?:[-*•]|\d+[.)])\s+/;
const ROW = /^\s*\|.*\|\s*$/;
const RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

type Block = { kind: "p"; lines: string[] } | { kind: "ul" | "ol"; items: string[] } | { kind: "table"; rows: string[][] };

function blocks(body: string): Block[] {
  const out: Block[] = [];
  for (const raw of body.split("\n")) {
    const line = raw.replace(/^\s*#{1,6}\s+/, "");
    const last = out[out.length - 1];
    if (!line.trim()) {
      out.push({ kind: "p", lines: [] });
      continue;
    }
    if (ROW.test(line) || (RULE.test(line) && last?.kind === "table")) {
      if (RULE.test(line)) continue;
      const cells = line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
      if (last?.kind === "table") last.rows.push(cells);
      else out.push({ kind: "table", rows: [cells] });
      continue;
    }
    if (BULLET.test(line)) {
      const kind = /^\s*\d/.test(line) ? "ol" : "ul";
      const item = line.replace(BULLET, "");
      if (last && last.kind === kind) last.items.push(item);
      else out.push({ kind, items: [item] });
      continue;
    }
    if (last?.kind === "p" && last.lines.length) last.lines.push(line);
    else out.push({ kind: "p", lines: [line] });
  }
  return out.filter((b) => (b.kind === "p" ? b.lines.length > 0 : true));
}

type Ctx = { p: Prepared; open: Open };

function Lines({ lines, c }: { lines: string[]; c: Ctx }) {
  return (
    <>
      {lines.map((l, j) => (
        <Fragment key={j}>
          {j > 0 && <br />}
          <Inline text={l} p={c.p} open={c.open} />
        </Fragment>
      ))}
    </>
  );
}

function Columns({ cols, c }: { cols: { head: string; text: string }[]; c: Ctx }) {
  return (
    <div className="cmpgrid" data-n={cols.length}>
      {cols.map((col, i) => {
        const parts = col.text.split(/;\s+/).filter(Boolean);
        return (
          <section key={i} className="cmpcard">
            <h4 className="cmph"><span className="pcode">{col.head}</span></h4>
            {parts.length > 1 ? (
              <ul>{parts.map((x, j) => <li key={j}><Inline text={x} p={c.p} open={c.open} /></li>)}</ul>
            ) : (
              <p><Inline text={col.text} p={c.p} open={c.open} /></p>
            )}
          </section>
        );
      })}
    </div>
  );
}

function PickCard({ pick }: { pick: NonNullable<ReturnType<typeof selection>> }) {
  const { t } = useT();
  const rows: [string, string | undefined, string][] = [
    [t("ans.fastener"), pick.fastener, "pcode"],
    [t("ans.sleeve"), pick.sleeve, "pcode"],
    [t("ans.clamp"), pick.clamp, "qty"],
  ];
  return (
    <dl className="pick" aria-label={t("ans.result")}>
      {rows.filter(([, v]) => v).map(([k, v, cls]) => (
        <div key={k}>
          <dt>{k}</dt>
          <dd><span className={cls}>{v}</span></dd>
        </div>
      ))}
    </dl>
  );
}

function ClampTable({ rows, c }: { rows: NonNullable<ReturnType<typeof clampRows>>; c: Ctx }) {
  const { t } = useT();
  return (
    <div className="tablewrap">
      <table className="datatable picktable">
        <thead><tr><th>{t("ans.products")}</th><th>{t("ans.clamp")}</th></tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td>{r.products.split(/ ([/+]) /).map((x, j) => (j % 2 ? ` ${x} ` : <span key={j} className="pcode">{x}</span>))}</td>
              <td><span className="qty">{r.clamp}</span>{r.cites && <Inline text={` ${r.cites}`} p={c.p} open={c.open} />}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function List({ kind: L, items, c }: { kind: "ul" | "ol"; items: string[]; c: Ctx }) {
  return (
    <L>
      {items.map((it, j) => <li key={j}><Inline text={it} p={c.p} open={c.open} /></li>)}
    </L>
  );
}

function Para({ b, c, first, answer, emph }: { b: Extract<Block, { kind: "p" }>; c: Ctx; first: boolean; answer: boolean; emph: boolean }) {
  const line0 = b.lines[0];
  if (b.lines.length === 1 && isEngineerLine(line0)) return <p className="engnote"><Lines lines={b.lines} c={c} /></p>;
  if (answer && first && b.lines.length === 1) {
    const cols = clauseColumns(line0);
    if (cols) return <Columns cols={cols} c={c} />;
  }
  const en = b.lines.length === 1 ? enumerated(line0) : null;
  if (en)
    return (
      <>
        {en.intro && <p><Inline text={en.intro} p={c.p} open={c.open} /></p>}
        <List kind="ol" items={en.items} c={c} />
      </>
    );
  if (emph && first) {
    const ld = lead(line0);
    const pick = ld && selection(ld.lead);
    if (pick)
      return (
        <>
          <PickCard pick={pick} />
          <p><Lines lines={b.lines} c={c} /></p>
        </>
      );
    if (ld) {
      const rest = [ld.rest, ...b.lines.slice(1)].filter(Boolean);
      return (
        <>
          <p className="lead"><Inline text={ld.lead} p={c.p} open={c.open} /></p>
          {rest.length > 0 && <p><Lines lines={rest} c={c} /></p>}
        </>
      );
    }
  }
  return <p><Lines lines={b.lines} c={c} /></p>;
}

export default function AnswerText({ p, open, kind = "answer", weak = false }: { p: Prepared; open: Open; kind?: string; weak?: boolean }) {
  const c: Ctx = { p, open };
  const answer = kind === "answer";
  return (
    <div className="answer">
      {blocks(p.body).map((b, i) => {
        if (b.kind === "p") return <Para key={i} b={b} c={c} first={i === 0} answer={answer} emph={answer && !weak} />;
        if (b.kind === "table") {
          const [head, ...rows] = b.rows;
          return (
            <div key={i} className="tablewrap">
              <table className="datatable">
                <thead><tr>{head.map((x, j) => <th key={j}><Inline text={x} p={p} open={open} /></th>)}</tr></thead>
                <tbody>{rows.map((r, k) => <tr key={k}>{r.map((x, j) => <td key={j}><Inline text={x} p={p} open={open} /></td>)}</tr>)}</tbody>
              </table>
            </div>
          );
        }
        if (answer) {
          const rows = clampRows(b.items);
          if (rows) return <ClampTable key={i} rows={rows} c={c} />;
          const cols = itemColumns(b.items);
          if (cols) return <Columns key={i} cols={cols} c={c} />;
        }
        return <List key={i} kind={b.kind} items={b.items} c={c} />;
      })}
    </div>
  );
}
