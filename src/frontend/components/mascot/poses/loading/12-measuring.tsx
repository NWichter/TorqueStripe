import { Arm, Body, Cheeks, Eyes, type Pose } from "../../base";

const pose: Pose = {
  id: "measuring", n: 12, cat: "loading", name: "Measuring", wired: true, file: "poses/loading/12-measuring.tsx",
  trigger: "Loading a dimension question (mm, length, diameter, Länge …), instead of screwing in.",
  Art: () => (
    <g>
      <Body />
      <Eyes dx={2} dy={7} />
      <Cheeks />
      <ellipse className="ms-mouth" cx="60" cy="72" rx="3.5" ry="4" />
      <rect className="ms-metal" x="-8" y="98" width="134" height="13" rx="2" />
      <rect className="ms-metal" x="39" y="98" width="10" height="38" rx="1.5" />
      <g className="ms-jaw">
        <rect className="ms-metal" x="71" y="98" width="10" height="38" rx="1.5" />
      </g>
      <rect className="ms-lcd" x="6" y="100" width="28" height="9" rx="1.5" />
      <text className="ms-lcdt" x="20" y="107.6">6.0</text>
      <Arm d="M24 86 Q0 86 -8 100" hx={-8} hy={104} />
    </g>
  ),
};
export default pose;
