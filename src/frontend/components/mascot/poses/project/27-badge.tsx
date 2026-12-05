import { Arm, BigSmile, Body, Cheeks, Eyes, Spark, type Pose } from "../../base";

const pose: Pose = {
  id: "badge", n: 27, cat: "project", name: "Name badge", wired: true, file: "poses/project/27-badge.tsx",
  trigger: "Signed in as a demo user: pins on a name badge.",
  Art: () => (
    <g>
      <Body />
      <Eyes dx={1} dy={3} />
      <Cheeks />
      <BigSmile />
      <g className="ms-pin">
        <rect className="ms-paper" x="56" y="94" width="38" height="27" rx="4" />
        <rect className="ms-badgehead" x="56" y="94" width="38" height="9" rx="4" />
        <rect className="ms-pline" x="61" y="107" width="24" height="3.5" rx="1.75" />
        <rect className="ms-pline" x="61" y="114" width="15" height="3.5" rx="1.75" />
      </g>
      <Arm d="M96 86 Q112 100 100 116" hx={98} hy={118} />
      <Spark x={118} y={96} s={0.6} className="d3" />
    </g>
  ),
};
export default pose;
