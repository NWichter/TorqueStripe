"use client";

import Link from "next/link";
import { Fragment, type ReactNode } from "react";
import { useT } from "../../lib/i18n";
import styles from "./overview.module.css";

export default function OverviewCopy() {
  const { t } = useT();
  const subtitleParts = t("overview.subtitle").split(/(\{sfs\})/);
  const subtitleElements: Record<string, ReactNode> = {
    "{sfs}": <a href="https://uk.sfs.com/products/flat-roofing">SFS</a>,
  };

  return (
    <>
      <h1 className={styles.slogan}>{t("overview.slogan")}</h1>
      <p className={styles.subtitle}>
        {subtitleParts.map((part, index) => (
          <Fragment key={index}>{subtitleElements[part] ?? part}</Fragment>
        ))}
      </p>
      <p className={styles.cta}>
        <Link href="/chat" className={styles.start}>{t("overview.start")}</Link>
      </p>
    </>
  );
}
