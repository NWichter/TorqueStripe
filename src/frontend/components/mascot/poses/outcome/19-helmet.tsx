import { Arm, Body, Cheeks, Eyes, type Pose } from "../../base";

const pose: Pose = {
  id: "helmet", n: 19, cat: "outcome", name: "Engineer on call", wired: true, file: "poses/outcome/19-helmet.tsx",
  trigger: "Ask an engineer is suggested, the engineer dialog opens or a message is prepared: hard hat on, salutes.",
  Art: () => (
    <g className="ms-stand">
      <Body />
      <Eyes dx={1} dy={4} />
      <Cheeks />
      <path className="ms-stroke" d="M52 68 Q60 76 68 68" />
      <path className="ms-hat" d="M16 36 C16 2 36 -8 60 -8 C84 -8 104 2 104 36 Z" />
      <path className="ms-hat-d" d="M53 -7 Q60 -9 67 -7 L67 34 L53 34 Z" />
      <rect className="ms-hat" x="6" y="31" width="108" height="8" rx="4" />
      <Arm className="ms-salute" d="M24 86 Q2 74 8 44" hx={9} hy={40} />
    </g>
  ),
};
export default pose;
