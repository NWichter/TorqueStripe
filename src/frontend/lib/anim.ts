import { useEffect, useState } from "react";

type Anim = "screw" | "scan" | "thread";
const ANIMS: Anim[] = ["screw", "scan", "thread"];

function read(): Anim {
  try {
    const q = new URLSearchParams(window.location.search).get("anim");
    if (q && (ANIMS as string[]).includes(q)) return q as Anim;
  } catch {}
  return ANIMS[Math.floor(Math.random() * ANIMS.length)];
}

export function useAnim(): Anim {
  const [anim, setAnim] = useState<Anim>("screw");
  useEffect(() => setAnim(read()), []);
  return anim;
}

export function phaseOf(stage: string | null, done: boolean): number {
  if (done) return 4;
  switch (stage) {
    case "retrieve":
      return 1;
    case "answer":
      return 2;
    case "check":
      return 3;
    default:
      return 0;
  }
}
