import { Arm, Body, Cheeks, HappyEyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "bow", n: 40, cat: "click", name: "Tips the hard hat", wired: true, file: "poses/click/40-bow.tsx",
  trigger: "Click on the mascot (random): lifts its hard hat and bows.",
  Art: () => (
    <g className="ms-bow">
      <Body />
      <HappyEyes />
      <Cheeks />
      <Smile />
      <g className="ms-tiphat">
        <path className="ms-hat" d="M16 36 C16 2 36 -8 60 -8 C84 -8 104 2 104 36 Z" />
        <path className="ms-hat-d" d="M53 -7 Q60 -9 67 -7 L67 34 L53 34 Z" />
        <rect className="ms-hat" x="6" y="31" width="108" height="8" rx="4" />
        <Arm d="M96 86 Q118 70 110 38" hx={110} hy={35} />
      </g>
    </g>
  ),
};
export default pose;
