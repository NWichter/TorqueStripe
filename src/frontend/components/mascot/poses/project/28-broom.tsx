import { Body, Cheeks, Eyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "broom", n: 28, cat: "project", name: "Sweeps for a new chat", wired: true, file: "poses/project/28-broom.tsx",
  trigger: "New chat: sweeps the old conversation away with a broom.",
  Art: () => (
    <g>
      <Body />
      <Eyes dx={-3} dy={6} />
      <Cheeks />
      <Smile />
      <g className="ms-sweep">
        <line className="ms-stick" x1="100" y1="64" x2="52" y2="180" />
        <path className="ms-bristle" d="M40 174 L64 184 L56 200 L26 190 Z" />
        <path className="ms-arm" d="M96 86 Q106 76 100 66" />
        <circle className="ms-hand" cx="100" cy="64" r="6" />
      </g>
      <g className="ms-dust">
        <circle cx="20" cy="194" r="4" style={{ ["--dx" as string]: "-16px" }} />
        <circle cx="30" cy="198" r="3" style={{ ["--dx" as string]: "-8px" }} />
        <circle cx="12" cy="198" r="3" style={{ ["--dx" as string]: "-22px" }} />
      </g>
    </g>
  ),
};
export default pose;
