import { Arm, Body, Cheeks, Eyes, Wavy, type Pose } from "../../base";

const pose: Pose = {
  id: "oops", n: 21, cat: "outcome", name: "Oops", wired: true, file: "poses/outcome/21-oops.tsx",
  trigger: "Network or language model error: sweat drop, scratches its head, apologetic.",
  Art: () => (
    <g className="ms-sorry">
      <Body />
      <Eyes dx={-2} dy={5} r={7} />
      <path className="ms-stroke ms-mid" d="M30 37 L54 30" />
      <path className="ms-stroke ms-mid" d="M66 30 L90 37" />
      <Cheeks />
      <Wavy />
      <Arm className="ms-scratch" d="M96 86 Q120 72 108 42" hx={106} hy={38} />
      <path className="ms-drop" d="M14 16 Q21 27 14 31 Q7 27 14 16 Z" />
    </g>
  ),
};
export default pose;
