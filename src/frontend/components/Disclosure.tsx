"use client";

import { ReactNode } from "react";
import { useT } from "../lib/i18n";
import { useDisclosure } from "../lib/prefs";
import { Chevron } from "./Icons";
import "./ux.css";

export default function Disclosure({ count, right, children }: { count: number; right?: ReactNode; children: ReactNode }) {
  const { t } = useT();
  const [open, setOpen] = useDisclosure();
  return (
    <div className="disc">
      <div className="discbar">
        <button type="button" className="qbtn discbtn" aria-expanded={open} onClick={() => setOpen(!open)}>
          {count > 0 ? `${t("disc.sources", { n: count })}, ${t("disc.details")}` : t("disc.details")}<Chevron up={open} />
        </button>
        {right}
      </div>
      {open && <div className="discbody">{children}</div>}
    </div>
  );
}
