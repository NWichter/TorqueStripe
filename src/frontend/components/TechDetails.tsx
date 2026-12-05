"use client";

import type { Debug } from "../lib/debug";
import { useT } from "../lib/i18n";
import "./ux.css";

const STAGES = ["understand", "translate", "retrieve", "llm", "validate", "total"];
const sec = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

export default function TechDetails({ debug }: { debug?: Debug }) {
  const { t } = useT();
  if (!debug) return null;
  const q = debug.queries ?? {};
  const tr = (q.translations ?? []).filter(Boolean) as string[];
  const lg = debug.language;
  const timings = debug.timings_ms ?? {};
  return (
    <details className="tech">
      <summary>{t("tech.title")}</summary>
      <dl>
        <dt>{t("tech.model")}</dt>
        <dd>{debug.model}</dd>
        {lg && (
          <>
            <dt>{t("tech.language")}</dt>
            <dd>{t("tech.detected", { d: lg.detected.toUpperCase(), s: lg.source, a: lg.answer.toUpperCase() })}</dd>
          </>
        )}
        <dt>{t("tech.query")}</dt>
        <dd>
          <div><span className="k">{t("tech.original")}</span> {q.message ?? q.original}</div>
          {q.standalone && <div><span className="k">{t("tech.standalone")}</span> {q.standalone}</div>}
          {tr.length > 0 && <div><span className="k">{t("tech.translated")}</span> {tr.join(" / ")}</div>}
        </dd>
        <dt>{t("tech.checks")}</dt>
        <dd>
          <ul className="checks">
            {debug.checks.map((c) => (
              <li key={c.name} title={c.detail}>
                <span className={`res ${c.result.replace(/\s/g, "-")}`}>{c.result}</span> <b>{c.name}</b>
                <span className="muted"> {c.detail}</span>
              </li>
            ))}
            {debug.checks.length === 0 && <li className="muted">{t("tech.none")}</li>}
          </ul>
        </dd>
        {debug.evidence_reasons.length > 0 && (
          <>
            <dt>{t("tech.reasons")}</dt>
            <dd><ul>{debug.evidence_reasons.map((r, i) => <li key={i}>{r}</li>)}</ul></dd>
          </>
        )}
        <dt>{t("tech.retrieval")}</dt>
        <dd>
          <div className="muted">{t("tech.sent", { n: debug.passages_sent })}</div>
          {debug.retrieval.length > 0 && (
            <div className="scroll">
              <table>
                <thead><tr><th>{t("tech.col_title")}</th><th>{t("tech.col_loc")}</th><th>{t("tech.col_type")}</th><th className="num">{t("tech.col_score")}</th></tr></thead>
                <tbody>
                  {debug.retrieval.map((r, i) => (
                    <tr key={r.id} className={i < debug.passages_sent ? "sent" : ""}>
                      <td>{r.title}</td><td>{r.locator}</td><td>{r.doc_type ?? ""}</td><td className="num">{r.score.toFixed(1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </dd>
        <dt>{t("tech.timings")}</dt>
        <dd className="chipsrow">
          {STAGES.filter((k) => timings[k]).map((k) => <span key={k}>{k} {sec(timings[k])}</span>)}
        </dd>
        <dt>{t("tech.tokens")}</dt>
        <dd>
          {debug.tokens ? t("chat.tokens", { i: debug.tokens.input, o: debug.tokens.output }) : "-"}, {t("tech.calls", { n: debug.apertus_calls })}
          {debug.calls.length > 0 && (
            <div className="scroll">
              <table>
                <thead><tr><th>{t("tech.purpose")}</th><th>{t("tech.model")}</th><th className="num">{t("tech.ms")}</th><th className="num">{t("tech.tokens")}</th></tr></thead>
                <tbody>
                  {debug.calls.map((c, i) => (
                    <tr key={i}><td>{c.purpose}{c.ok ? "" : " (failed)"}</td><td>{c.model.replace("apertus-v1-5-", "")}</td><td className="num">{sec(c.ms)}</td><td className="num">{c.input_tokens}/{c.output_tokens}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </dd>
      </dl>
    </details>
  );
}
