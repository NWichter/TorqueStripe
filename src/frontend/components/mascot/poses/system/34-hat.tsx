import type { ReactNode } from "react";
import { BigSmile, Body, Cheeks, Eyes, type Pose } from "../../base";

const HATS: Record<string, ReactNode> = {
  en: (
    <>
      <path className="ms-h-en" d="M20 28 Q60 18 100 28 Q60 36 20 28 Z" />
      <path className="ms-h-en" d="M32 26 C32 0 88 0 88 26 Z" />
      <rect className="ms-h-band" x="32" y="20" width="56" height="5" />
    </>
  ),
  de: (
    <>
      <ellipse className="ms-h-de" cx="60" cy="27" rx="40" ry="6" />
      <path className="ms-h-de" d="M30 26 C32 6 50 0 60 6 C70 0 88 6 90 26 Z" />
      <rect className="ms-h-band" x="31" y="18" width="58" height="6" />
      <path className="ms-h-feather" d="M84 20 Q100 -6 92 -16 Q86 2 80 18 Z" />
    </>
  ),
  fr: (
    <>
      <path className="ms-h-fr" d="M22 28 C18 8 50 0 66 4 C92 8 106 22 98 30 C80 24 40 24 22 28 Z" />
      <path className="ms-stroke ms-mid" d="M60 3 L62 -5" />
    </>
  ),
  it: (
    <>
      <ellipse className="ms-h-it" cx="60" cy="27" rx="44" ry="6" />
      <rect className="ms-h-it" x="34" y="6" width="52" height="21" rx="3" />
      <rect className="ms-h-rib" x="34" y="16" width="52" height="6" />
    </>
  ),
  rm: (
    <>
      <path className="ms-h-rm" d="M26 30 C26 2 94 2 94 30 Z" />
      <rect className="ms-h-rmrib" x="23" y="25" width="74" height="9" rx="4.5" />
      <circle className="ms-h-pom" cx="60" cy="-1" r="8" />
    </>
  ),
};
const ORDER = ["de", "fr", "it", "rm", "en"];

const pose: Pose = {
  id: "hat", n: 34, cat: "system", name: "Language hat", wired: true, file: "poses/system/34-hat.tsx",
  trigger: "Interface language switched: puts on the matching hat (EN bowler, DE alpine hat, FR beret, IT boater, RM wool cap).",
  Art: ({ variant }) => (
    <g className="ms-bob">
      <Body />
      <Eyes dy={4} />
      <Cheeks />
      <BigSmile />
      {variant && HATS[variant] ? (
        <g className="ms-hatpop">{HATS[variant]}</g>
      ) : (
        ORDER.map((l, i) => (
          <g key={l} className="ms-hatc" style={{ animationDelay: `${i * 1.6}s` }}>
            {HATS[l]}
            <text className="ms-label" x="132" y="64">{l.toUpperCase()}</text>
          </g>
        ))
      )}
    </g>
  ),
};
export default pose;
