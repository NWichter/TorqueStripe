import { Body, Cheeks, Eyes, Paper, Wavy, type Pose } from "../../base";

const pose: Pose = {
  id: "conflicting", n: 17, cat: "outcome", name: "Sources disagree", wired: true, file: "poses/outcome/17-conflicting.tsx",
  trigger: "Answer with evidence level conflicting: looks back and forth between two sheets.",
  Art: () => (
    <g>
      <Paper x={-38} y={34} w={40} h={52} lines={4} />
      <rect className="ms-mark-y" x="-34" y="52" width="32" height="8" rx="3" />
      <Paper x={118} y={34} w={40} h={52} lines={4} />
      <rect className="ms-mark-r" x="122" y="52" width="32" height="8" rx="3" />
      <g className="ms-turn">
        <Body />
        <Eyes dy={2} className="ms-lr" />
        <path className="ms-stroke ms-mid" d="M30 36 L54 32" />
        <path className="ms-stroke ms-mid" d="M66 32 L90 36" />
        <Cheeks />
        <Wavy />
      </g>
    </g>
  ),
};
export default pose;
