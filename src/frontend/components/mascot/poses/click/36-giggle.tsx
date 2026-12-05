import { BigSmile, Body, Cheeks, HappyEyes, type Pose } from "../../base";

const pose: Pose = {
  id: "giggle", n: 36, cat: "click", name: "Tickled", wired: true, file: "poses/click/36-giggle.tsx",
  trigger: "Click on the mascot (random): giggles and spins once.",
  Art: () => (
    <g>
      <g className="ms-giggle">
        <Body />
        <HappyEyes />
        <Cheeks y={66} />
        <BigSmile />
      </g>
      <text className="ms-hehe" x="118" y="14">hehe</text>
    </g>
  ),
};
export default pose;
