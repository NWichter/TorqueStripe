"use client";

import { useT } from "../lib/i18n";
import { useDemoUsers, useUserId } from "../lib/user";
import LangMenu from "./LangMenu";
import "./project.css";
import { mascotCue } from "./mascot/cue";

export default function UserChip() {
  const { t } = useT();
  const users = useDemoUsers();
  const [id, setId] = useUserId();
  if (!users.length) return null;
  const value = users.some((u) => u.id === id) ? id : "";
  const options = [{ code: "", name: t("user.guest") }, ...users.map((u) => ({ code: u.id, name: `${u.name}, ${u.role}`, short: u.name }))];
  return (
    <span className="userchip" title={t("user.sim")}>
      <LangMenu options={options} value={value} onChange={(v) => { setId(v); if (v) mascotCue("badge", 3000); }} label={t("user.label")} />
      <span className="usersim">{t("user.demo")}</span>
    </span>
  );
}
