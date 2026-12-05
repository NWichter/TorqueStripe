import type { Metadata } from "next";
import OverviewCopy from "./overview/OverviewCopy";
import RoofFilm from "./overview/RoofFilmLazy";
import styles from "./overview/overview.module.css";

export const metadata: Metadata = {
  title: "TorqueStripe, flat-roof fastening",
  description: "A close-up of the layers and components in a flat-roof fastening system.",
};

export default function HomePage() {
  return (
    <main className={styles.overview}>
      <OverviewCopy />
      <RoofFilm />
    </main>
  );
}
