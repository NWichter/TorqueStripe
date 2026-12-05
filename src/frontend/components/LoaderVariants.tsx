"use client";

import { phaseOf } from "../lib/anim";
import "./loader-variants.css";

type P = { stage: string | null; elapsedMs?: number; done?: boolean; size?: number; label?: string };

const LINES = [24, 34, 44, 54];
const WIDTHS = [40, 46, 34, 42];

export function ScanLoader({ stage, elapsedMs = 0, done = false, size = 72, label }: P) {
  const ph = phaseOf(stage, done);
  const line = Math.min(ph, 3);
  const slow = elapsedMs > 8000 && !done;
  return (
    <svg className={`ld ld-scan p${ph} ${done ? "is-done" : ""} ${slow ? "slow" : ""}`} width={size} height={size} viewBox="0 0 96 96" role="img" aria-label={label}>
      <rect x="22" y="12" width="52" height="68" rx="3" className="pg pg3" transform="translate(6 6)" />
      <rect x="22" y="12" width="52" height="68" rx="3" className="pg pg2" transform="translate(3 3)" />
      <g className="pg1g">
        <rect x="22" y="12" width="52" height="68" rx="3" className="pg pg1" />
        <path d="M31 44h38" className="hl" pathLength={1} />
        {LINES.map((y, i) => (
          <rect key={y} x="31" y={y - 1.5} width={WIDTHS[i]} height="3" rx="1.5" className="tx" />
        ))}
      </g>
      <g className="mag" style={{ transform: `translateY(${LINES[line] - 24}px)` }}>
        <g className="mag-sweep">
          <circle cx="40" cy="30" r="9" className="lens" />
          <path d="M46.5 36.5L55 45" className="handle" />
        </g>
      </g>
      <g className="badge">
        <circle cx="72" cy="72" r="11" />
        <path d="M66.5 72.3l4 4 7-8" pathLength={1} />
      </g>
    </svg>
  );
}

const NODES = [14, 38, 62, 86];

export function ThreadLoader({ stage, elapsedMs = 0, done = false, size = 72, label }: P) {
  const ph = phaseOf(stage, done);
  const active = Math.min(ph, 3);
  const slow = elapsedMs > 8000 && !done;
  const reach = done ? 1 : active / 3;
  return (
    <svg className={`ld ld-thread p${ph} ${done ? "is-done" : ""} ${slow ? "slow" : ""}`} width={size * 1.5} height={size * 0.82} viewBox="0 0 100 55" role="img" aria-label={label}>
      <path d="M14 27H86" className="track" />
      <path d="M14 27H86" className="hl" pathLength={1} strokeDasharray="1" strokeDashoffset={1 - reach} />
      <path d="M14 27H86" className="prog" pathLength={1} strokeDasharray="1" strokeDashoffset={1 - reach} />
      {NODES.map((x, i) => {
        const st = done || i < active ? "ok" : i === active ? "now" : "todo";
        return (
          <g key={x} className={`nd ${st}`}>
            {st === "now" && <circle cx={x} cy="27" r="9" className="halo" />}
            <circle cx={x} cy="27" r="8" className="disc" />
            {i === 0 && <path d={`M${x - 2.6} 24.8a2.8 2.8 0 1 1 3.6 2.7c-.8.3-1 .7-1 1.5M${x + 0.1} 31.4v.1`} className="gl" />}
            {i === 1 && <path d={`M${x - 3} 22.5h4l2.6 2.6v6.4h-6.6zM${x - 1.6} 28h3.8M${x - 1.6} 30.2h3.8`} className="gl" />}
            {i === 2 && <path d={`M${x} 22.2l1.6 3.6 3.6 1.2-3.6 1.2-1.6 3.6-1.6-3.6-3.6-1.2 3.6-1.2z`} className="gl" />}
            {i === 3 && <path d={`M${x - 3.6} 27.2l2.6 2.8 5-5.6`} className="gl" />}
          </g>
        );
      })}
    </svg>
  );
}
