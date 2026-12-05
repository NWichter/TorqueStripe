import { Arm, Body, Cheeks, Eyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "blueprint", n: 26, cat: "project", name: "Brings the blueprint", wired: true, file: "poses/project/26-blueprint.tsx",
  trigger: "Another project is selected: walks in carrying a small blueprint.",
  Art: () => (
    <g className="ms-walk">
      <Body />
      <Eyes dx={2} dy={3} />
      <Cheeks />
      <Smile />
      <rect className="ms-blue" x="22" y="96" width="76" height="48" rx="2" />
      <g className="ms-bline">
        <rect x="30" y="104" width="60" height="32" />
        <path d="M30 120 H58 V136 M58 104 V112 M72 120 H90" />
        <circle cx="80" cy="128" r="3" />
      </g>
      <Arm d="M24 86 Q10 112 22 140" hx={22} hy={142} />
      <Arm d="M96 86 Q110 112 98 140" hx={98} hy={142} />
    </g>
  ),
};
export default pose;
