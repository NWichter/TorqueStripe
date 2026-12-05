import type { Lang } from "./i18n";

type D = Record<string, string>;

const en: D = {
  label: "Demo questions",
  placeholder: "Choose a question",
  hint: "Starts a new chat and asks live",
  "g.product": "Product data (value with page)",
  "g.install": "Installation and troubleshooting",
  "g.suit": "Suitability (not suitable)",
  "g.cmp": "Comparison",
  "g.same": "Same material",
  "g.multi": "Multi-part question",
  "g.range": "Not in the range",
  "g.clar": "Clarifying question",
  "g.noev": "No data (price, SAP, web shop)",
  "g.eng": "Engineer needed (load, statics)",
  "g.lang": "Languages",
  "lat.cached": "stored",
  "lat.rule": "without model",
};

const de: D = {
  label: "Demofragen",
  placeholder: "Frage wählen",
  hint: "Startet einen neuen Chat und fragt live",
  "g.product": "Produktdaten (Wert mit Seite)",
  "g.install": "Montage und Fehlersuche",
  "g.suit": "Eignung (nicht geeignet)",
  "g.cmp": "Vergleich",
  "g.same": "Gleiches Material",
  "g.multi": "Mehrteilige Frage",
  "g.range": "Nicht im Sortiment",
  "g.clar": "Rückfrage",
  "g.noev": "Keine Angabe (Preis, SAP, Webshop)",
  "g.eng": "Ingenieur nötig (Last, Statik)",
  "g.lang": "Sprachen",
  "lat.cached": "gespeichert",
  "lat.rule": "ohne Modell",
};

const fr: D = {
  label: "Questions de démo",
  placeholder: "Choisir une question",
  hint: "Ouvre un nouveau chat et pose la question en direct",
  "g.product": "Données produit (valeur avec page)",
  "g.install": "Montage et dépannage",
  "g.suit": "Aptitude (non adapté)",
  "g.cmp": "Comparaison",
  "g.same": "Même matériau",
  "g.multi": "Question en plusieurs parties",
  "g.range": "Hors gamme",
  "g.clar": "Question de précision",
  "g.noev": "Aucune donnée (prix, SAP, boutique)",
  "g.eng": "Ingénieur requis (charge, statique)",
  "g.lang": "Langues",
  "lat.cached": "en mémoire",
  "lat.rule": "sans modèle",
};

const it: D = {
  label: "Domande demo",
  placeholder: "Scegli una domanda",
  hint: "Apre una nuova chat e chiede in diretta",
  "g.product": "Dati di prodotto (valore con pagina)",
  "g.install": "Montaggio e ricerca guasti",
  "g.suit": "Idoneità (non idoneo)",
  "g.cmp": "Confronto",
  "g.same": "Stesso materiale",
  "g.multi": "Domanda in più parti",
  "g.range": "Fuori gamma",
  "g.clar": "Domanda di chiarimento",
  "g.noev": "Nessun dato (prezzo, SAP, webshop)",
  "g.eng": "Serve un ingegnere (carico, statica)",
  "g.lang": "Lingue",
  "lat.cached": "salvata",
  "lat.rule": "senza modello",
};

const rm: D = {
  label: "Dumondas da demo",
  placeholder: "Tscherner ina dumonda",
  hint: "Avra in nov chat e dumonda en direct",
  "g.product": "Datas dal product (valur cun pagina)",
  "g.install": "Montascha e tschertga d'errurs",
  "g.suit": "Adattadad (betg adattà)",
  "g.cmp": "Cumparegliaziun",
  "g.same": "Listess material",
  "g.multi": "Dumonda en pliras parts",
  "g.range": "Betg en l'assortiment",
  "g.clar": "Dumonda da clarificaziun",
  "g.noev": "Naginas datas (pretsch, SAP, webshop)",
  "g.eng": "Basegn d'in inschigner (grevezza, statica)",
  "g.lang": "Linguas",
  "lat.cached": "memorisà",
  "lat.rule": "senza model",
};

const DEMO: Record<Lang, D> = { en, de, fr, it, rm };

export function demoT(lang: Lang, key: string): string {
  return DEMO[lang]?.[key] ?? en[key] ?? key;
}

const LOCALE: Record<Lang, string> = { en: "en", de: "de", fr: "fr", it: "it", rm: "de" };

export function seconds(lang: Lang, ms: number): string {
  return new Intl.NumberFormat(LOCALE[lang], { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(ms / 1000) + " s";
}

export function latencyText(lang: Lang, ms: number, opts: { cached?: boolean; rule?: boolean }): string {
  if (ms >= 50) return seconds(lang, ms);
  const base = "< " + new Intl.NumberFormat(LOCALE[lang], { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(0.1) + " s";
  if (opts.cached) return `${base} (${demoT(lang, "lat.cached")})`;
  if (opts.rule) return `${base} (${demoT(lang, "lat.rule")})`;
  return base;
}
