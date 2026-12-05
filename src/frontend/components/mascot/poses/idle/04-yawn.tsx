import { Arm, Body, Cheeks, Eyes, type Pose } from "../../base";

const pose: Pose = {
  id: "yawn", n: 4, cat: "idle", name: "Long idle", wired: true, file: "poses/idle/04-yawn.tsx",
  trigger: "No interaction for 90 s on the chat page: yawns and stretches one arm.",
  Art: () => (
    <g className="ms-breathe">
      <Body />
      <Eyes blink={false} dy={4} className="ms-half" />
      <rect className="ms-steel-lid" x="29" y="37" width="30" height="16" rx="6" />
      <rect className="ms-steel-lid" x="61" y="37" width="30" height="16" rx="6" />
      <Cheeks />
      <ellipse className="ms-mouth ms-yawn" cx="60" cy="72" rx="6" ry="7" />
      <Arm className="ms-stretch" d="M96 86 Q112 70 110 44" hx={110} hy={40} />
    </g>
  ),
};
export default pose;
