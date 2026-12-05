export type Cue = { id: string; ms: number; variant?: string };

export function mascotCue(id: string, ms = 2500, variant?: string) {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent<Cue>("mascot-cue", { detail: { id, ms, variant } }));
}
