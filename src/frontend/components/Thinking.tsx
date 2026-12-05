"use client";

import { useEffect, useId, useState } from "react";
import { useAnim } from "../lib/anim";
import { useT, type Key } from "../lib/i18n";
import { ScanLoader, ThreadLoader } from "./LoaderVariants";
import "./thinking.css";

export type StageMark = { stage: string; at: number };

const STAGES = ["understand", "translate", "retrieve", "answer", "check", "done"];
const ORDER = ["translate", "retrieve", "answer", "check"];
const DEPTH = [0.14, 0.4, 0.66, 0.92];

function depthFor(stage: string | null, done: boolean) {
  if (done) return 1;
  if (stage === "understand") return 0.05;
  const i = stage ? ORDER.indexOf(stage) : -1;
  return i < 0 ? 0 : DEPTH[i];
}

export function ScrewLoader({ stage, done = false, size = 72 }: { stage: string | null; done?: boolean; size?: number }) {
  const { t } = useT();
  const depth = depthFor(stage, done);
  const [drive, setDrive] = useState(false);
  const clip = "shank" + useId().replace(/:/g, "");
  useEffect(() => {
    setDrive(true);
    const t = setTimeout(() => setDrive(false), 800);
    return () => clearTimeout(t);
  }, [stage, done]);
  const r = 45;
  const c = 2 * Math.PI * r;
  const dy = 8 + 30 * depth;
  return (
    <svg
      className={`screw ${done ? "is-done" : ""} ${drive ? "drive" : ""}`}
      width={size}
      height={size}
      viewBox="0 0 96 96"
      role="img"
      aria-label={done ? t("stage.done") : stage && STAGES.includes(stage) ? t(`stage.${stage}` as Key) : t("load.working")}
    >
      <defs>
        <clipPath id={clip}>
          <path d="M44 20h8v16l-4 6-4-6z" />
        </clipPath>
      </defs>
      <circle cx="48" cy="48" r={r} className="ring-track" />
      <circle
        cx="48"
        cy="48"
        r={r}
        className="ring-bar"
        strokeDasharray={c}
        strokeDashoffset={c * (1 - Math.max(depth, 0.04))}
        transform="rotate(-90 48 48)"
      />
      {!done && <circle cx="48" cy="48" r={r} className="ring-spin" strokeDasharray="26 257" />}
      <g className="screw-pos" style={{ transform: `translateY(${dy}px)` }}>
        <g className="screw-drive"><g className="screw-idle">
          <rect x="37" y="14" width="22" height="6" rx="2.5" className="s-head" />
          <path d="M44 20h8v16l-4 6-4-6z" className="s-shank" />
          <g clipPath={`url(#${clip})`}>
            <g className="threads">
              {[16, 20, 24, 28, 32, 36, 40, 44].map((y) => (
                <path key={y} d={`M42 ${y + 3}L54 ${y - 1}`} className="s-thread" />
              ))}
            </g>
          </g>
        </g>
        </g>
      </g>
      <g className="board">
        <rect x="24" y="58" width="48" height="9" rx="1.5" className="b1" />
        <rect x="24" y="67" width="48" height="8" className="b2" />
        <rect x="24" y="75" width="48" height="9" rx="1.5" className="b3" />
        <path d="M24 57.5h48" className="mark" pathLength={1} />
      </g>
      <g className="okbadge">
        <circle cx="76" cy="20" r="9" />
        <path d="M71.5 20.2l3.2 3.2 5.2-6" pathLength={1} />
      </g>
    </svg>
  );
}

function LoaderIcon({ variant, stage, done, elapsedMs, label }: { variant: string; stage: string | null; done: boolean; elapsedMs: number; label: string }) {
  if (variant === "scan") return <ScanLoader stage={stage} done={done} elapsedMs={elapsedMs} label={label} />;
  if (variant === "thread") return <ThreadLoader stage={stage} done={done} elapsedMs={elapsedMs} label={label} />;
  return <ScrewLoader stage={stage} done={done} />;
}

export default function Thinking({ marks, done = false, startedAt }: { marks: StageMark[]; done?: boolean; startedAt: number }) {
  const { t } = useT();
  const label = (s: string | null) => (s && STAGES.includes(s) ? t(`stage.${s}` as Key) : t("load.working"));
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (done) return;
    const t = setInterval(() => setNow(Date.now()), 200);
    return () => clearInterval(t);
  }, [done]);
  const variant = useAnim();
  const current = marks.length ? marks[marks.length - 1].stage : null;
  const furthest = marks.reduce<string | null>((best, m) => {
    const r = (x: string | null) => (x === "understand" ? -1 : x ? ORDER.indexOf(x) : -2);
    return r(m.stage) > r(best) ? m.stage : best;
  }, null);
  const seconds = Math.max(0, ((done ? Date.now() : now) - startedAt) / 1000);
  const shown = [
    ...(marks.some((m) => m.stage === "understand") ? ["understand"] : []),
    ...ORDER,
  ];
  return (
    <div className="thinking" role="status" aria-live="polite">
      <div className="thinking-main">
        <LoaderIcon variant={variant} stage={furthest} done={done} elapsedMs={seconds * 1000} label={done ? t("stage.done") : label(current)} />
        <div>
          <div className="thinking-label">{done ? t("stage.done") : `${current ? label(current) : t("load.starting")}…`}</div>
          <div className="thinking-secs">{seconds.toFixed(1)} s</div>
        </div>
      </div>
      <ol className="steps" aria-label={t("load.progress")}>
        {shown.map((s) => {
          const i = marks.findIndex((m) => m.stage === s);
          const state = i < 0 ? "todo" : s === current && !done ? "now" : "ok";
          const ms = i >= 0 && i < marks.length - 1 ? marks[i + 1].at - marks[i].at : null;
          return (
            <li key={s} className={state}>
              <span className="tick" aria-hidden>
                {state === "ok" ? "✓" : ""}
              </span>
              {t(`load.s_${s}` as Key)}
              {ms !== null && <span className="ms">{ms < 50 ? "<0.1" : (ms / 1000).toFixed(1)} s</span>}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
