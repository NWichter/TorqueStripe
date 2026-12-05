import { Arm, BigSmile, Body, Cheeks, Eyes, type Pose } from "../../base";

const pose: Pose = {
  id: "wave", n: 2, cat: "idle", name: "Waving hello", wired: true, file: "poses/idle/02-wave.tsx",
  trigger: "Empty chat on page load, then idle.",
  Art: () => (
    <g className="ms-bob">
      <Body />
      <Eyes />
      <Cheeks />
      <BigSmile />
      <Arm className="ms-wave" d="M96 86 Q114 80 116 60" hx={116} hy={56} />
    </g>
  ),
};
export default pose;
