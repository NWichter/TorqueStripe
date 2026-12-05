import { Body, Eyes, Flat, type Pose } from "../../base";

const pose: Pose = {
  id: "pop", n: 39, cat: "click", name: "Screws down, pops up", wired: true, file: "poses/click/39-pop.tsx",
  trigger: "Click on the mascot (random): screws itself into the ground and pops back up.",
  Art: () => (
    <g>
      <g className="ms-pop">
        <Body />
        <Eyes className="ms-squint" dx={0} r={7} blink={false} />
        <Flat />
      </g>
      <rect className="ms-insul" x="-10" y="176" width="140" height="24" rx="3" />
      <rect className="ms-insul-top" x="-10" y="170" width="140" height="8" rx="3" />
    </g>
  ),
};
export default pose;
