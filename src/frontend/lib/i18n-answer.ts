// Labels for the structured answer layout (result line, selection card, source line).
const en = {
  "ans.result": "Result",
  "ans.fastener": "Fastener",
  "ans.sleeve": "Sleeve",
  "ans.clamp": "Clamping range",
  "ans.products": "Products",
  "ans.steps": "Steps",
  "ans.from": "From",
  "ans.searched": "Searched all 819 documents.",
  "ans.page": "page {n}",
  "ans.version": "version {v}",
  "ans.engineer": "Engineer",
} as const;

type Part = Partial<Record<keyof typeof en, string>>;

const de: Part = {
  "ans.result": "Ergebnis",
  "ans.fastener": "Befestiger",
  "ans.sleeve": "Hülse",
  "ans.clamp": "Klemmbereich",
  "ans.products": "Produkte",
  "ans.steps": "Schritte",
  "ans.from": "Aus",
  "ans.searched": "Alle 819 Dokumente durchsucht.",
  "ans.page": "Seite {n}",
  "ans.version": "Version {v}",
  "ans.engineer": "Ingenieur",
};
const fr: Part = {
  "ans.result": "Résultat",
  "ans.fastener": "Fixation",
  "ans.sleeve": "Douille",
  "ans.clamp": "Plage de serrage",
  "ans.products": "Produits",
  "ans.steps": "Étapes",
  "ans.from": "Source",
  "ans.searched": "Les 819 documents ont été parcourus.",
  "ans.page": "page {n}",
  "ans.version": "version {v}",
  "ans.engineer": "Ingénieur",
};
const it: Part = {
  "ans.result": "Risultato",
  "ans.fastener": "Fissaggio",
  "ans.sleeve": "Manicotto",
  "ans.clamp": "Campo di serraggio",
  "ans.products": "Prodotti",
  "ans.steps": "Passaggi",
  "ans.from": "Fonte",
  "ans.searched": "Cercato in tutti gli 819 documenti.",
  "ans.page": "pagina {n}",
  "ans.version": "versione {v}",
  "ans.engineer": "Ingegnere",
};
const rm: Part = {
  "ans.result": "Resultat",
  "ans.fastener": "Fixaziun",
  "ans.sleeve": "Manschetta",
  "ans.clamp": "Interval da serrar",
  "ans.products": "Products",
  "ans.steps": "Pass",
  "ans.from": "Funtauna",
  "ans.searched": "Tschertgà en tut ils 819 documents.",
  "ans.page": "pagina {n}",
  "ans.version": "versiun {v}",
  "ans.engineer": "Inschegner",
};

export const ANSWER = { en, de, fr, it, rm };
