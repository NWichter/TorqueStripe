import type { ReactNode } from "react";

const W = 24;
const H = 16;

function Svg({ children, label }: { children: ReactNode; label?: string }) {
  return (
    <svg className="flag" width={W} height={H} viewBox={`0 0 ${W} ${H}`} role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true} focusable="false">
      {children}
      <rect x="0.5" y="0.5" width={W - 1} height={H - 1} rx="2" fill="none" stroke="rgba(0,0,0,0.25)" />
    </svg>
  );
}

const stripesV = (a: string, b: string, c: string) => (
  <>
    <rect width="8" height={H} fill={a} />
    <rect x="8" width="8" height={H} fill={b} />
    <rect x="16" width="8" height={H} fill={c} />
  </>
);

export const FLAGS: Record<string, ReactNode> = {
  en: (
    <Svg>
      <rect width={W} height={H} fill="#012169" />
      <path d="M0 0L24 16M24 0L0 16" stroke="#fff" strokeWidth="3.2" />
      <path d="M0 0L24 16M24 0L0 16" stroke="#C8102E" strokeWidth="1.2" />
      <path d="M12 0V16M0 8H24" stroke="#fff" strokeWidth="5.2" />
      <path d="M12 0V16M0 8H24" stroke="#C8102E" strokeWidth="3" />
    </Svg>
  ),
  de: (
    <Svg>
      <rect width={W} height="5.4" fill="#000" />
      <rect y="5.3" width={W} height="5.4" fill="#DD0000" />
      <rect y="10.6" width={W} height="5.4" fill="#FFCE00" />
    </Svg>
  ),
  fr: <Svg>{stripesV("#0055A4", "#fff", "#EF4135")}</Svg>,
  it: <Svg>{stripesV("#009246", "#fff", "#CE2B37")}</Svg>,
  ro: <Svg>{stripesV("#002B7F", "#FCD116", "#CE1126")}</Svg>,
  rm: (
    <Svg>
      <rect width={W} height={H} fill="#D52B1E" />
      <rect x="10" y="3" width="4" height="10" fill="#fff" />
      <rect x="7" y="6" width="10" height="4" fill="#fff" />
    </Svg>
  ),
};
