import { Arm, Body, Cheeks, Eyes, Flat, type Pose } from "../../base";

const pose: Pose = {
  id: "hourglass", n: 22, cat: "outcome", name: "Rate limit", wired: true, file: "poses/outcome/22-hourglass.tsx",
  trigger: "Too many requests (HTTP 429): watches an hourglass run down.",
  Art: () => (
    <g>
      <Body />
      <Eyes dx={6} dy={5} blink={false} />
      <Cheeks />
      <Flat />
      <g className="ms-hg">
        <path className="ms-glass" d="M113 81 L135 81 Q135 92 126 100 Q135 108 135 120 L113 120 Q113 108 122 100 Q113 92 113 81 Z" />
        <path className="ms-sand ms-sand-top" d="M116 84 L132 84 Q131 92 124 98 Q117 92 116 84 Z" />
        <path className="ms-sand ms-sand-bot" d="M116 118 L132 118 Q130 110 124 106 Q118 110 116 118 Z" />
        <line className="ms-stream" x1="124" y1="99" x2="124" y2="117" />
        <rect className="ms-wood" x="109" y="76" width="30" height="6" rx="2" />
        <rect className="ms-wood" x="109" y="119" width="30" height="6" rx="2" />
      </g>
      <Arm d="M96 86 Q102 116 116 126" hx={118} hy={127} />
    </g>
  ),
};
export default pose;
