"use client";

import { useState } from "react";
import data from "../lib/examples.json";
import { useT, type Key } from "../lib/i18n";
import { Chevron } from "./Icons";
import "./ux.css";

type Example = { id: string; label: string; q: string; lang: string };

export function ExamplesGallery({ onPick, disabled }: { onPick: (q: string) => void; disabled?: boolean }) {
  const { t } = useT();
  const [open, setOpen] = useState(false);
  const [cat, setCat] = useState("all");
  const [lng, setLng] = useState("all");
  const [byCat, setByCat] = useState(false);
  const langs = [...new Set(data.groups.flatMap((g) => (g.examples as Example[]).map((e) => e.lang)))];
  const groups = data.groups
    .filter((g) => cat === "all" || g.id === cat)
    .map((g) => ({ ...g, examples: (g.examples as Example[]).filter((e) => lng === "all" || e.lang === lng) }))
    .filter((g) => g.examples.length);
  return (
    <div className="exgal">
      <button type="button" className="exopen" aria-expanded={open} aria-controls="ex-panel" onClick={() => setOpen((o) => !o)}>
        {t("ex.title")}<Chevron up={open} />
      </button>
      {open && (
        <div id="ex-panel" className="expanel">
          <div className="exfilters">
            {byCat && (
            <label>
              <span>{t("ex.filter_cat")}</span>
              <select className="ctl" value={cat} onChange={(e) => setCat(e.target.value)}>
                <option value="all">{t("ex.all")}</option>
                {data.groups.map((g) => (
                  <option key={g.id} value={g.id}>{t(`ex.g.${g.id}` as Key)}</option>
                ))}
              </select>
            </label>
            )}
            <label>
              <span>{t("ex.filter_lang")}</span>
              <select className="ctl" value={lng} onChange={(e) => setLng(e.target.value)}>
                <option value="all">{t("ex.all")}</option>
                {langs.map((l) => (
                  <option key={l} value={l}>{l.toUpperCase()}</option>
                ))}
              </select>
            </label>
            <label className="excheck">
              <input type="checkbox" checked={byCat} onChange={(e) => { setByCat(e.target.checked); if (!e.target.checked) setCat("all"); }} />
              <span>{t("ex.by_cat")}</span>
            </label>
          </div>
          {groups.length === 0 && <p className="muted">{t("ex.none")}</p>}
          {byCat ? (
            groups.map((g) => (
              <section key={g.id} aria-labelledby={`exg-${g.id}`}>
                <h2 id={`exg-${g.id}`}>{t(`ex.g.${g.id}` as Key)}</h2>
                <div className="exgrid">
                  {g.examples.map((e) => (
                    <button
                      key={e.id}
                      type="button"
                      className="extile"
                      disabled={disabled}
                      onClick={() => {
                        setOpen(false);
                        onPick(e.q);
                      }}
                    >
                      <span className="lab">{e.label} <span className="langtag">{e.lang.toUpperCase()}</span></span>
                      <span className="qq">{e.q}</span>
                    </button>
                  ))}
                </div>
              </section>
            ))
          ) : (
            <div className="exgrid">
              {groups.flatMap((g) => g.examples).map((e) => (
                <button
                  key={e.id}
                  type="button"
                  className="extile"
                  disabled={disabled}
                  onClick={() => {
                    setOpen(false);
                    onPick(e.q);
                  }}
                >
                  <span className="lab">{e.lang.toUpperCase()}</span>
                  <span className="qq">{e.q}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
