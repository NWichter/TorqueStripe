import { BigSmile, Body, Cheeks, Eyes, Spark, type Pose } from "../../base";

const pose: Pose = {
  id: "jump", n: 37, cat: "click", name: "Big jump", wired: true, file: "poses/click/37-jump.tsx",
  trigger: "Click on the mascot (random): big jump, a little star pops at the top.",
  Art: () => (
    <g>
      <g className="ms-jump">
        <Body />
        <Eyes dy={-2} blink={false} />
        <Cheeks />
        <BigSmile />
      </g>
      <g className="ms-jstar">
        <Spark x={60} y={-28} s={1.3} />
      </g>
    </g>
  ),
};
export default pose;
