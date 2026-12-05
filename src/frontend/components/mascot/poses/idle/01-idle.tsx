import { Body, Cheeks, Eyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "idle", n: 1, cat: "idle", name: "Ready", wired: true, file: "poses/idle/01-idle.tsx",
  trigger: "Default rest pose: after the wave, after an answer, whenever nothing else is going on.",
  Art: () => (
    <g className="ms-bob">
      <Body />
      <Eyes className="ms-look" />
      <Cheeks />
      <Smile />
    </g>
  ),
};
export default pose;
