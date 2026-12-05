"use client";

import { useT } from "../lib/i18n";
import { use3D } from "../lib/prefs";
import { CubeIcon } from "./Icons";
import "./ux.css";

export default function Toggle3D() {
  const { t } = useT();
  const [on, setOn] = use3D();
  return (
    <button type="button" className={on ? "ctl tog3d on" : "ctl tog3d"} aria-pressed={on} title={`${t("m3.tog_title")}: ${t(on ? "m3.tog_on" : "m3.tog_off")}`} onClick={() => setOn(!on)}>
      <CubeIcon size={16} />3D
    </button>
  );
}
