import type { Source } from "./types";

type Tr = (k: "ans.page" | "ans.version", v: Record<string, string | number>) => string;

/** "page 2, version 3.01" in the reader's language; other locators (sheet, row, time) stay as they are. */
export function plainPlace(s: Pick<Source, "locator" | "version">, t: Tr, withVersion = false): string {
  const m = /^pp?\.\s*(\d+(?:\s*[–-]\s*\d+)?)$/.exec(s.locator.trim());
  const place = m ? t("ans.page", { n: m[1].replace(/\s*[–-]\s*/, "–") }) : s.locator;
  const v = withVersion && s.version ? t("ans.version", { v: s.version.replace(/^v/i, "") }) : "";
  return [place, v].filter(Boolean).join(", ");
}

const IMAGE_PREFIX: Record<string, string> = { ai: "Application image", psi: "Product image" };

/** Display title: image "FR Images / AI_Steel_RP50_BS-4,8_low" becomes "Application image: Steel RP50 BS-4,8"; vision PDFs lose the folder prefix, transcripts the ".transcript" suffix. */
export function sourceTitle(s: Pick<Source, "title" | "kind" | "locator"> & { via?: string | null }): string {
  if (s.kind === "txt" || s.kind === "srt") return s.title.replace(/\.transcript$/i, "");
  if (s.kind !== "image" && s.locator !== "image") return s.via ? (s.title.split(" / ").pop() ?? s.title) : s.title;
  const name = s.title.split(" / ").pop() ?? s.title;
  const parts = name.split("_").filter(Boolean);
  const head = IMAGE_PREFIX[parts[0]?.toLowerCase() ?? ""];
  if (head) parts.shift();
  if (parts.length > 1 && /^(low|high)$/i.test(parts[parts.length - 1])) parts.pop();
  const rest = parts.join(" ");
  return head ? `${head}: ${rest}` : rest || s.title;
}
