"use client";

import { useT } from "../lib/i18n";
import { CloseIcon } from "./Icons";
import "./ux.css";

export default function ClearButton({ onClick, disabled }: { onClick: () => void; disabled?: boolean }) {
  const { t } = useT();
  return (
    <button type="button" className="iconbtn xbtn" onClick={onClick} disabled={disabled} aria-label={t("clear.input")} title={t("clear.input")}>
      <CloseIcon />
    </button>
  );
}
