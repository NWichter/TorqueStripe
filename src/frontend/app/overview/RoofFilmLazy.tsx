"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import styles from "./overview.module.css";

const LABEL = "A 3D animation travels from a flat roof into its cross-section, revealing the roof layers, sleeves and threaded fasteners.";

function Placeholder() {
  return <div className={styles.film} role="img" aria-label={LABEL} />;
}

const RoofFilm = dynamic(() => import("./RoofFilm"), { ssr: false, loading: Placeholder });

export default function RoofFilmLazy() {
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const go = () => { if (!cancelled) setReady(true); };
    const idle = typeof window.requestIdleCallback === "function";
    const start = () => (idle ? window.setTimeout(() => window.requestIdleCallback(go, { timeout: 1500 }), 800) : window.setTimeout(go, 400));
    if (document.readyState === "complete") start();
    else window.addEventListener("load", start, { once: true });
    return () => { cancelled = true; window.removeEventListener("load", start); };
  }, []);

  return ready ? <RoofFilm /> : <Placeholder />;
}
