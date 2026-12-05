import { Arm, BigSmile, Body, Cheeks, HappyEyes, Spark, type Pose } from "../../base";

const pose: Pose = {
  id: "reply", n: 20, cat: "outcome", name: "Engineer replied", wired: true, file: "poses/outcome/20-reply.tsx",
  trigger: "A simulated engineer reply arrives: an envelope flies in, happy hop.",
  Art: () => (
    <g>
      <g className="ms-hop2">
        <Body />
        <HappyEyes />
        <Cheeks y={66} />
        <BigSmile />
        <Arm d="M96 86 Q114 80 114 58" hx={114} hy={54} />
      </g>
      <g transform="translate(100 30)">
        <g className="ms-env">
          <rect className="ms-paper" x="0" y="0" width="30" height="21" rx="2" />
          <path className="ms-stroke" d="M1 1 L15 12 L29 1" />
        </g>
      </g>
      <Spark x={142} y={18} s={0.7} className="d2" />
    </g>
  ),
};
export default pose;
