import { useId } from "react";
import { BRAND } from "../lib/brand";
import "./logo.css";

const HEAD = "M4 34 C4 14 16 4 32 4 C48 4 60 14 60 34 Z";

function LogoMark({ className = "logo-mark" }: { className?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg className={className} viewBox="0 0 64 64" aria-hidden focusable="false">
      <path className="logo-shank" d="M24 32 H40 V52 L32 62 L24 52 Z" />
      <path className="logo-thread" d="M24 39 L40 35 M24 45.5 L40 41.5 M25 52 L39 48" />
      <defs><clipPath id={`lh${id}`}><path d={HEAD} /></clipPath></defs>
      <path className="logo-head" d={HEAD} />
      <g clipPath={`url(#lh${id})`}><rect className="logo-stripe" x="0" y="8" width="64" height="6" transform="rotate(-8 32 11)" /></g>
      <path className="logo-outline" d={HEAD} />
      <circle className="logo-eye" cx="22.5" cy="23" r="7.6" />
      <circle className="logo-eye" cx="41.5" cy="23" r="7.6" />
      <circle className="logo-pupil" cx="23.6" cy="24" r="3.8" />
      <circle className="logo-pupil" cx="42.6" cy="24" r="3.8" />
    </svg>
  );
}

export function Logo({ wordmark = true }: { wordmark?: boolean }) {
  return (
    <span className="logo">
      <LogoMark />
      {wordmark && <span className="logo-word"><span>Torque</span><b>Stripe</b></span>}
      <span className="sr-only">{BRAND.name}</span>
    </span>
  );
}
