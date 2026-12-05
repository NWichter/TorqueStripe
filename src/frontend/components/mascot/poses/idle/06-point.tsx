import { Body, Cheeks, Eyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "point", n: 6, cat: "idle", name: "Points at the input", wired: true, file: "poses/idle/06-point.tsx",
  trigger: "An example question is picked: points at the composer for a moment.",
  Art: () => (
    <g>
      <Body />
      <Eyes dx={-4} dy={5} />
      <Cheeks />
      <Smile />
      <g className="ms-poke">
        <path className="ms-arm" d="M24 86 Q6 100 -4 124" />
        <circle className="ms-hand" cx="-5" cy="126" r="6" />
        <path className="ms-arm ms-finger" d="M-8 131 L-14 142" />
      </g>
    </g>
  ),
};
export default pose;
