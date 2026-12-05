"use client";

import { useState } from "react";
import { useT } from "../lib/i18n";
import type { ProjectUsed, Secondary } from "../lib/projects";
import "./project.css";

export function ProjectChip({ project }: { project: ProjectUsed }) {
  const { t } = useT();
  const [open, setOpen] = useState(false);
  return (
    <p className="projchipwrap">
      <button type="button" className={`projchip${open ? " open" : ""}`} title={project.context} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <span className="pcl">{t("chat.used_project", { c: project.context })}</span>
      </button>
    </p>
  );
}

export default function TeamBox({ items }: { items: Secondary[] }) {
  const { t } = useT();
  if (!items.length) return null;
  return (
    <aside className="teambox" aria-label={t("team.title")}>
      <h3>{t("team.title")}</h3>
      <ul>
        {items.map((s) => (
          <li key={s.kind + s.id}>
            <div className="tlabel">{s.label}{s.former && <span className="former">{t("proj.former")}</span>}</div>
            {s.kind === "case" && s.question && <div className="muted">{s.question}</div>}
            <div className="ttext">{s.text}</div>
          </li>
        ))}
      </ul>
      <p className="muted tnote">{t("team.note")}</p>
    </aside>
  );
}
