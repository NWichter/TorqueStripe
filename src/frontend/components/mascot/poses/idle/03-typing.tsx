import { Body, Cheeks, Eyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "typing", n: 3, cat: "idle", name: "Reading along", wired: true, file: "poses/idle/03-typing.tsx",
  trigger: "The user types in the composer: eyes follow the text, head nods.",
  Art: () => (
    <g className="ms-nod">
      <Body />
      <Eyes dx={-3} dy={5} className="ms-read" />
      <Cheeks />
      <Smile />
      <g className="ms-dots">
        <circle cx="-14" cy="150" r="4" /><circle cx="0" cy="150" r="4" /><circle cx="14" cy="150" r="4" />
      </g>
    </g>
  ),
};
export default pose;
