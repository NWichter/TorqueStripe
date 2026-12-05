import { Body, Eyes, Flat, type Pose } from "../../base";

const pose: Pose = {
  id: "screwing", n: 8, cat: "loading", name: "Screwing in", wired: true, file: "poses/loading/08-screwing.tsx",
  trigger: "Loading, stages “translate” and “retrieve”: searches the documents.",
  Art: () => (
    <g transform="translate(0 -28)">
      <g className="ms-drill">
        <Body />
        <Eyes className="ms-squint" dx={0} r={7} blink={false} />
        <Flat />
      </g>
      <rect className="ms-insul" x="-40" y="178" width="200" height="50" />
      <rect className="ms-insul-top" x="-40" y="170" width="200" height="10" />
      <g className="ms-dust">
        <circle cx="44" cy="168" r="4" style={{ ["--dx" as string]: "-14px" }} />
        <circle cx="76" cy="168" r="3" style={{ ["--dx" as string]: "14px" }} />
        <circle cx="60" cy="170" r="3" style={{ ["--dx" as string]: "-4px" }} />
      </g>
    </g>
  ),
};
export default pose;
