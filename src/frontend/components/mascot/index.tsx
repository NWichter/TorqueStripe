import { VIEWBOX, type Category } from "./base";
import { POSES } from "./poses";
import type { Msg } from "../../lib/chat";
import "./mascot.css";

export { POSES };
export type { Pose } from "./base";

export const CATEGORIES: { id: Category; name: string }[] = [
  { id: "idle", name: "Idle" },
  { id: "loading", name: "Loading" },
  { id: "outcome", name: "Outcome" },
  { id: "feedback", name: "Feedback" },
  { id: "project", name: "Project" },
  { id: "system", name: "Documents and system" },
  { id: "click", name: "Click" },
];

const BY_ID = new Map(POSES.map((p) => [p.id, p]));

export function MascotArt({ id, variant }: { id: string; variant?: string }) {
  const pose = BY_ID.get(id) ?? POSES[0];
  const { Art } = pose;
  return (
    <svg className={`ms ms-pose-${pose.id}`} viewBox={VIEWBOX} aria-hidden="true" focusable="false">
      <Art variant={variant} />
    </svg>
  );
}

export const CLICK = ["giggle", "jump", "wink", "pop", "bow"];
export const CLICK_MS = 2200;

export const TRANSIENT: Record<string, number> = { wave: 2800, found: 3000 };

export { mascotCue, type Cue } from "./cue";

const DIMENSION = /\b(mm|cm|dimension|dimensions|length|diameter|thickness|size|width|height|länge|durchmesser|dicke|grösse|größe|breite|höhe|longueur|diamètre|épaisseur|lunghezza|diametro|spessore)\b/i;
const COMPARE = /\b(vs\.?|versus|compare|comparison|difference|differences|unterschied|vergleich|vergleiche|comparer|différence|confronta|differenza|differenzas)\b/i;

export function chatMood(o: { ready: boolean; busy: boolean; slow: boolean; stages: string[]; found: number; msgs: Msg[]; typing: boolean; question: string }): { id: string; key: string } {
  if (!o.ready) return { id: "idle", key: "init" };
  if (o.busy) {
    const has = (s: string[]) => o.stages.some((x) => s.includes(x));
    const special = DIMENSION.test(o.question) ? "measuring" : COMPARE.test(o.question) ? "comparing" : "";
    if (o.slow) return { id: "sleepy", key: "busy" };
    if (o.found > 0 || has(["answer", "check"])) return { id: "searching", key: "busy" };
    if (has(["translate", "retrieve"])) return { id: special || "screwing", key: "busy" };
    return { id: "thinking", key: "busy" };
  }
  if (o.typing) return { id: "typing", key: "typing" };
  if (o.msgs.length === 0) return { id: "wave", key: "empty" };
  const last = o.msgs[o.msgs.length - 1];
  if (last.role !== "assistant") return { id: "idle", key: "user" };
  const key = String(last.id);
  const res = last.res;
  if (!res) return { id: last.busy ? "hourglass" : "oops", key };
  if (res.status === "no_answer") return { id: (res.reason as string | null | undefined) === "unsupported_language" ? "multilingual" : "confused", key };
  if (res.status === "clarify") return { id: "clarify", key };
  if (res.evidence?.level === "conflicting") return { id: "conflicting", key };
  if (res.engineer?.suggested) return { id: "helmet", key };
  return { id: "found", key };
}
