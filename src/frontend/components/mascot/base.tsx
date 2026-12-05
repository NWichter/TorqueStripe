import type { ReactNode } from "react";

export const VIEWBOX = "-40 -40 200 240";

export type Category = "idle" | "loading" | "outcome" | "feedback" | "project" | "system" | "click";

export type Pose = {
  id: string;
  n: number;
  cat: Category;
  name: string;
  trigger: string;
  wired: boolean;
  file: string;
  Art: (p: { variant?: string }) => ReactNode;
};

export function Body() {
  return (
    <g className="ms-body">
      <rect className="ms-shank" x="49" y="86" width="22" height="96" rx="4" />
      <g className="ms-thr">
        <line x1="48" y1="98" x2="72" y2="92" />
        <line x1="48" y1="112" x2="72" y2="106" />
        <line x1="48" y1="126" x2="72" y2="120" />
        <line x1="48" y1="140" x2="72" y2="134" />
        <line x1="48" y1="154" x2="72" y2="148" />
        <line x1="48" y1="168" x2="72" y2="162" />
      </g>
      <path className="ms-shank" d="M49 180 L60 198 L71 180 Z" />
      <rect className="ms-steel" x="22" y="78" width="76" height="12" rx="6" />
      <path className="ms-steel" d="M16 78 C16 40 30 18 60 18 C90 18 104 40 104 78 Z" />
    </g>
  );
}

export function Eyes({ dx = 2, dy = 2, r = 7.5, blink = true, className = "" }: { dx?: number; dy?: number; r?: number; blink?: boolean; className?: string }) {
  return (
    <g className={`ms-eyes ${blink ? "ms-blink" : ""} ${className}`}>
      <circle className="ms-eyew" cx="44" cy="52" r="15" />
      <circle className="ms-eyew" cx="76" cy="52" r="15" />
      <g className="ms-pupils">
        <circle className="ms-ink" cx={44 + dx} cy={52 + dy} r={r} />
        <circle className="ms-ink" cx={76 + dx} cy={52 + dy} r={r} />
        <circle className="ms-shine" cx={47 + dx} cy={49 + dy} r="2.6" />
        <circle className="ms-shine" cx={79 + dx} cy={49 + dy} r="2.6" />
      </g>
      {blink && (
        <>
          <rect className="ms-lid" x="29" y="37" width="30" height="30" rx="15" />
          <rect className="ms-lid" x="61" y="37" width="30" height="30" rx="15" />
        </>
      )}
    </g>
  );
}

export function HappyEyes() {
  return (
    <g>
      <path className="ms-stroke ms-thick" d="M30 56 Q44 40 58 56" />
      <path className="ms-stroke ms-thick" d="M62 56 Q76 40 90 56" />
    </g>
  );
}

export function ClosedEyes() {
  return (
    <g>
      <path className="ms-stroke ms-mid" d="M32 54 Q44 62 56 54" />
      <path className="ms-stroke ms-mid" d="M64 54 Q76 62 88 54" />
    </g>
  );
}

export function Cheeks({ y = 68 }: { y?: number }) {
  return (
    <g>
      <ellipse className="ms-cheek" cx="30" cy={y} rx="6" ry="3.5" />
      <ellipse className="ms-cheek" cx="90" cy={y} rx="6" ry="3.5" />
    </g>
  );
}

export const Smile = () => <path className="ms-stroke" d="M54 70 Q60 75 66 70" />;
export const BigSmile = () => <path className="ms-mouth" d="M50 67 Q60 80 70 67 Z" />;
export const Flat = () => <path className="ms-stroke" d="M53 71 L67 71" />;
export const Wavy = () => <path className="ms-stroke" d="M52 72 Q57 68 62 72 Q67 76 72 72" />;

export function Arm({ d, hx, hy, className = "" }: { d: string; hx: number; hy: number; className?: string }) {
  return (
    <g className={className}>
      <path className="ms-arm" d={d} />
      <circle className="ms-hand" cx={hx} cy={hy} r="6" />
    </g>
  );
}

export function Spark({ x, y, s = 1, className = "" }: { x: number; y: number; s?: number; className?: string }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <path className={`ms-spark ${className}`} d="M0 -10 l3 7 7 3 -7 3 -3 7 -3 -7 -7 -3 7 -3z" />
    </g>
  );
}

export function Paper({ x, y, w, h, lines = 4, className = "" }: { x: number; y: number; w: number; h: number; lines?: number; className?: string }) {
  const gap = (h - 16) / Math.max(lines, 1);
  return (
    <g className={className}>
      <rect className="ms-paper" x={x} y={y} width={w} height={h} rx="4" />
      {Array.from({ length: lines }, (_, i) => (
        <rect key={i} className="ms-pline" x={x + 7} y={y + 9 + i * gap} width={(w - 14) * (i % 3 === 2 ? 0.65 : i % 2 ? 0.85 : 1)} height="4" rx="2" />
      ))}
    </g>
  );
}

export function MiniScrew({ x, y, s = 0.3, stripe = false }: { x: number; y: number; s?: number; stripe?: boolean }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Body />
      <circle className="ms-eyew" cx="44" cy="52" r="13" />
      <circle className="ms-eyew" cx="76" cy="52" r="13" />
      <circle className="ms-ink" cx="46" cy="54" r="7" />
      <circle className="ms-ink" cx="78" cy="54" r="7" />
      {stripe && <path className="ms-stripe" d="M24 34 L96 26" />}
    </g>
  );
}
