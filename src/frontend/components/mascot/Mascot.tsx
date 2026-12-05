"use client";

import { useEffect, useRef, useState } from "react";
import { CLICK, CLICK_MS, MascotArt, TRANSIENT, type Cue } from "./index";

const WAKE_AFTER_MS = 30_000;
const YAWN_AFTER_MS = 90_000;

function useMode(): "off" | "left" | "right" {
  const [mode, setMode] = useState<"off" | "left" | "right">("off");
  useEffect(() => {
    const m = document.documentElement.dataset.mascot;
    setMode(m === "left" || m === "right" ? m : "off");
  }, []);
  return mode;
}

export default function Mascot({ mood, moodKey, away = false, place = "chat" }: { mood: string; moodKey: string; away?: boolean; place?: "chat" | "home" }) {
  const mode = useMode();
  const [settled, setSettled] = useState<string | null>(null);
  const [cue, setCue] = useState<Cue | null>(null);
  const cueTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const lastInput = useRef(Date.now());
  const lastClick = useRef("");

  function play(c: Cue, then?: Cue) {
    clearTimeout(cueTimer.current);
    setCue(c);
    cueTimer.current = setTimeout(() => (then ? play(then) : setCue(null)), c.ms);
  }

  useEffect(() => {
    setSettled(null);
    const ms = TRANSIENT[mood];
    if (!ms) return;
    const t = setTimeout(() => setSettled("idle"), ms);
    return () => clearTimeout(t);
  }, [mood, moodKey]);

  const [spawning, setSpawning] = useState(false);
  useEffect(() => {
    if (mode === "off") return;
    setSpawning(true);
    play({ id: "spawn", ms: 1600 }, { id: "wave", ms: 2400 });
    const t = setTimeout(() => setSpawning(false), 1600);
    return () => clearTimeout(t);
  }, [mode]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const onCue = (e: Event) => play((e as CustomEvent<Cue>).detail);
    window.addEventListener("mascot-cue", onCue);
    let hiddenAt = 0;
    const onVis = () => {
      if (document.hidden) hiddenAt = Date.now();
      else if (hiddenAt && Date.now() - hiddenAt >= WAKE_AFTER_MS) play({ id: "wake", ms: 4500 });
    };
    document.addEventListener("visibilitychange", onVis);
    const touch = () => (lastInput.current = Date.now());
    const evs = ["pointerdown", "keydown", "scroll", "pointermove"];
    evs.forEach((ev) => window.addEventListener(ev, touch, { passive: true }));
    const iv = setInterval(() => {
      if (!document.hidden && Date.now() - lastInput.current >= YAWN_AFTER_MS) {
        lastInput.current = Date.now();
        play({ id: "yawn", ms: 4000 });
      }
    }, 5000);
    return () => {
      window.removeEventListener("mascot-cue", onCue);
      document.removeEventListener("visibilitychange", onVis);
      evs.forEach((ev) => window.removeEventListener(ev, touch));
      clearInterval(iv);
      clearTimeout(cueTimer.current);
    };
  }, []);

  function poke() {
    const pool = CLICK.filter((c) => c !== lastClick.current);
    const next = pool[Math.floor(Math.random() * pool.length)];
    lastClick.current = next;
    play({ id: next, ms: CLICK_MS });
  }

  if (mode === "off") return null;
  const id = cue?.id ?? settled ?? mood;
  return (
    <button type="button" className={`mascot-host ms-at-${place}${away ? " away" : ""}${spawning ? " spawning" : ""}`} aria-label="TorqueStripe mascot" onClick={poke}>
      <MascotArt key={`${id}-${cue ? `c${cue.id}` : moodKey}`} id={id} variant={cue?.variant} />
    </button>
  );
}
