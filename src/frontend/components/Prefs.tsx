"use client";

import { useT, type Key } from "../lib/i18n";
import { DETAILS, useDetail } from "../lib/prefs";
import { LinesIcon } from "./Icons";
import LangMenu from "./LangMenu";
import "./ux.css";

export function DetailSelect() {
  const { t } = useT();
  const [detail, setDetail] = useDetail();
  const options = DETAILS.map((d) => ({ code: d, name: t(`detail.${d}` as Key) }));
  return (
    <div className="projpick detailpick">
      <LangMenu options={options} value={detail} onChange={(c) => setDetail(c as typeof detail)} label={t("detail.label")} prefix={t("detail.label")} icon={<LinesIcon size={16} />} />
    </div>
  );
}
