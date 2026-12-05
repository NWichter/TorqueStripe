// Layout hints read from the answer text itself. Every helper returns null when the text does not match
// exactly; the caller then renders the text as before. Nothing here rewrites or drops words.

const CODE_SRC = String.raw`(?:[A-Z]{1,5}\d*(?:-[A-Z0-9]{1,4})*-\d+(?:,\d+)?(?:[×x]\d+)?n?(?:-[A-Z]{1,2}(?![\w-]))?|[A-Z]{2,4}\d{2,3}n?(?:[×x]\d+)?)`;
const NUM = String.raw`\d+(?:[.,]\d+)?`;
const VALUE_SRC = String.raw`${NUM}(?:\s*[–-]\s*${NUM})?\s?(?:mm²|mm|cm|kN|Nm|N|kg|°C|%)(?![A-Za-z])`;
const MATNO = String.raw`(?<![\d.,])\d{7}(?![\d.,]?\d)`;
const CITE_SRC = String.raw`[\[(]P\d+(?:\.\d+)?[\])]`;

/** Material number, value with unit or product code, in that order: one token per match. */
export const TOKEN = new RegExp(String.raw`(${MATNO})|(${VALUE_SRC})|(?<![\w-])(${CODE_SRC})(?![\w])`, "g");

const VERDICT = /^(?:yes|no|ja|nein|oui|non|sì|si)\b|\b(?:not (?:listed|suitable|approved|permitted)|nicht (?:geeignet|aufgeführt|zugelassen|erlaubt)|pas (?:adapté|listé|admis)|non (?:adatto|elencato|ammesso))\b/i;

/** Hyphen between two numbers before a unit becomes an en dash; number and unit stay on one line. */
export function normValue(v: string): string {
  return v.replace(/\s*[–-]\s*/, "–").replace(/(\d)\s?(?=[^\d\s.,–])/, "$1 ");
}

function hasValue(s: string): boolean {
  const plain = s.replace(new RegExp(CITE_SRC, "g"), "");
  return new RegExp(MATNO).test(plain) || new RegExp(VALUE_SRC).test(plain) || VERDICT.test(plain.trim());
}

const ABBR = new Set(["z", "b", "bzw", "ca", "vgl", "ggf", "usw", "e.g", "i.e", "etc", "nr", "no", "p", "pp", "s", "min", "max", "approx", "resp", "env", "cf", "ev", "es", "ecc", "evtl", "inkl", "max", "art", "fig", "abb"]);
const STOP = new RegExp(String.raw`[.!?]((?:\s*${CITE_SRC})*)\s+(?=[A-ZÄÖÜÉÈÀÂÎÔ«"„])`, "g");

/** Sentences of one line, cites after the full stop stay with their sentence. */
export function sentences(line: string): string[] {
  const out: string[] = [];
  let from = 0;
  for (const m of line.matchAll(STOP)) {
    const end = (m.index ?? 0) + 1 + m[1].length;
    const word = (line.slice(from, m.index).match(/(\S+)$/)?.[1] ?? "").toLowerCase().replace(/^[(„"«]/, "");
    if (ABBR.has(word)) continue;
    out.push(line.slice(from, end).trim());
    from = end;
  }
  const rest = line.slice(from).trim();
  if (rest) out.push(rest);
  return out;
}

/** First sentence as the result line when it is short and carries a value, a material number or a verdict. */
export function lead(line: string): { lead: string; rest: string } | null {
  const s = sentences(line);
  if (!s.length || s[0].length > 240 || /:\s*$/.test(s[0]) || !hasValue(s[0])) return null;
  return { lead: s[0], rest: s.slice(1).join(" ") };
}

const FASTENER = new RegExp(String.raw`(?:[Ff]astener|[Ss]crew|Befestiger|Schraube|[Ff]ixation|[Vv]is|[Ff]issaggio|[Vv]ite)\s+(${CODE_SRC})`);
const SLEEVE = new RegExp(String.raw`(?:[Ss]leeve|Hülse|[Dd]ouille|[Mm]anicotto)\s+(${CODE_SRC})`);
const CLAMP_WORD = String.raw`(?:clamping (?:length )?range|clamping length|Klemmbereich|Klemmlänge|plage de serrage|campo di serraggio)`;
const CLAMP = new RegExp(String.raw`${CLAMP_WORD}[^.;\d]{0,25}?(${NUM}\s*[–-]\s*${NUM}\s?mm)`, "i");

export type Pick = { fastener?: string; sleeve?: string; clamp?: string };

/** Fastener, sleeve and clamping range as the sentence names them; needs at least two of the three. */
export function selection(sentence: string): Pick | null {
  const f = FASTENER.exec(sentence)?.[1];
  const s = SLEEVE.exec(sentence)?.[1];
  const c = CLAMP.exec(sentence)?.[1];
  if ([f, s, c].filter(Boolean).length < 2) return null;
  return { fastener: f, sleeve: s, clamp: c ? normValue(c) : undefined };
}

const ROW = new RegExp(
  String.raw`^\s*((?:${CODE_SRC})(?:\s*[/+]\s*(?:${CODE_SRC}))*)\s*(?:,|:|with|mit|avec|con)?\s*(?:a\s+|the\s+|einem\s+|une\s+|un\s+)?(?:${CLAMP_WORD})?\s*(?:of|von|de|di|:)?\s*(${NUM}\s*[–-]\s*${NUM}\s?mm)\s*\.?\s*((?:\s*${CITE_SRC})*)\s*\.?\s*$`,
  "i",
);

type ClampRow = { products: string; clamp: string; cites: string };

/** A list where every item is only product codes and a clamping range: one table row per item. */
export function clampRows(items: string[]): ClampRow[] | null {
  if (items.length < 2) return null;
  const rows: ClampRow[] = [];
  for (const it of items) {
    const m = ROW.exec(it.replace(/\*\*/g, ""));
    if (!m) return null;
    rows.push({ products: m[1].replace(/\s*([/+])\s*/g, " $1 "), clamp: normValue(m[2]), cites: m[3].trim() });
  }
  return rows;
}

const COPULA = /^(\*\*)?([^\s*:;]{3,})(\*\*)?\s+(?:is|are|ist|sind|est|sont|è|sono)\s/;

/** "A is …; B is …; C is …" in one paragraph: one column per subject. */
export function clauseColumns(line: string): { head: string; text: string }[] | null {
  const parts = line.split(/;\s+/);
  if (parts.length < 2 || parts.length > 4) return null;
  const cols = parts.map((p) => {
    const m = COPULA.exec(p);
    return m ? { head: m[2], text: p } : null;
  });
  if (cols.some((c) => !c)) return null;
  const heads = new Set(cols.map((c) => c!.head.toLowerCase()));
  return heads.size === cols.length ? (cols as { head: string; text: string }[]) : null;
}

const ITEM_HEAD = new RegExp(String.raw`^\s*(?:\*\*)?(${CODE_SRC}|[A-Za-zÀ-ÿ][\w®-]{2,})(?:\*\*)?\s*:\s+(.+)$`);

/** Two or three list items "Product: properties" with distinct product codes: side by side. */
export function itemColumns(items: string[]): { head: string; text: string }[] | null {
  if (items.length < 2 || items.length > 3) return null;
  const cols = items.map((it) => {
    const m = ITEM_HEAD.exec(it);
    return m && new RegExp(`^${CODE_SRC}$`).test(m[1]) ? { head: m[1], text: m[2] } : null;
  });
  if (cols.some((c) => !c)) return null;
  return new Set(cols.map((c) => c!.head)).size === cols.length ? (cols as { head: string; text: string }[]) : null;
}

/** "Intro: 1) a 2) b 3) c" written in one line: the numbered parts as a list, numbering kept. */
export function enumerated(line: string): { intro: string; items: string[] } | null {
  const marks = [...line.matchAll(/(?:^|\s)(\d)\)\s/g)];
  if (marks.length < 3 || marks.some((m, i) => Number(m[1]) !== i + 1)) return null;
  const intro = line.slice(0, marks[0].index).trim();
  const items = marks.map((m, i) => line.slice((m.index ?? 0) + m[0].length, i + 1 < marks.length ? marks[i + 1].index : undefined).trim());
  return items.every(Boolean) ? { intro, items } : null;
}

const ENGINEER = /^(?:This needs an engineer's judgement|Das braucht die Einschätzung eines Ingenieurs|Cela demande l'avis d'un ingénieur|Serve il giudizio di un ingegnere)/;

export const isEngineerLine = (line: string) => ENGINEER.test(line.trim());
