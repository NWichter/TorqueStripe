import { Arm, Body, Cheeks, Eyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "clarify", n: 16, cat: "outcome", name: "Asks back", wired: true, file: "poses/outcome/16-clarify.tsx",
  trigger: "Clarifying question pending: holds up a question card and taps its foot.",
  Art: () => (
    <g className="ms-tap">
      <Body />
      <Eyes dy={0} />
      <path className="ms-stroke ms-mid" d="M32 32 Q44 26 56 32" />
      <path className="ms-stroke ms-mid" d="M64 32 Q76 26 88 32" />
      <Cheeks />
      <Smile />
      <g className="ms-card">
        <rect className="ms-paper" x="100" y="18" width="42" height="50" rx="6" />
        <text className="ms-cardq" x="121" y="56">?</text>
      </g>
      <Arm d="M96 86 Q110 84 114 70" hx={114} hy={66} />
    </g>
  ),
};
export default pose;
