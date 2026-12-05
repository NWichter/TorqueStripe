import { Body, Cheeks, ClosedEyes, Spark, type Pose } from "../../base";

const pose: Pose = {
  id: "night", n: 35, cat: "system", name: "Night cap", wired: true, file: "poses/system/35-night.tsx",
  trigger: "Dark mode switched on: night cap, moon and stars.",
  Art: () => (
    <g>
      <path className="ms-moon" d="M-12 -24 A14 14 0 1 0 -12 4 A9 14 0 1 1 -12 -24 Z" />
      <Spark x={-30} y={40} s={0.5} className="ms-twinkle" />
      <Spark x={140} y={-14} s={0.6} className="ms-twinkle d2" />
      <Spark x={150} y={60} s={0.4} className="ms-twinkle d3" />
      <g className="ms-breathe">
        <Body />
        <ClosedEyes />
        <Cheeks y={66} />
        <path className="ms-stroke" d="M55 71 Q60 74 65 71" />
        <path className="ms-cap" d="M20 32 C22 4 70 -8 98 8 C114 18 124 32 128 48 C118 40 106 30 98 32 Z" />
        <rect className="ms-capband" x="14" y="26" width="90" height="11" rx="5.5" />
        <circle className="ms-h-pom" cx="128" cy="50" r="6.5" />
      </g>
    </g>
  ),
};
export default pose;
