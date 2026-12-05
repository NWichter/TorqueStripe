import { Body, HappyEyes, Spark, type Pose } from "../../base";

const pose: Pose = {
  id: "found", n: 14, cat: "outcome", name: "Found it", wired: true, file: "poses/outcome/14-found.tsx",
  trigger: "Answer with sources: hops, the yellow torque stripe is painted over the head, then idle.",
  Art: () => (
    <g>
      <g className="ms-hop">
        <Body />
        <HappyEyes />
        <ellipse className="ms-cheek" cx="30" cy="66" rx="7" ry="4" />
        <ellipse className="ms-cheek" cx="90" cy="66" rx="7" ry="4" />
        <path className="ms-mouth" d="M50 66 Q60 80 70 66 Z" />
        <path className="ms-stripe ms-paint" d="M22 32 L98 22" />
      </g>
      <Spark x={-12} y={40} />
      <Spark x={130} y={14} s={0.8} className="d2" />
      <Spark x={126} y={96} s={0.7} className="d3" />
    </g>
  ),
};
export default pose;
