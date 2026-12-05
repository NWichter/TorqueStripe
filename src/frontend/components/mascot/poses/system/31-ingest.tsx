import { Arm, Body, Cheeks, Eyes, Smile, type Pose } from "../../base";

const Folder = ({ x, y }: { x: number; y: number }) => (
  <g>
    <path className="ms-folder-b" d={`M${x} ${y} h14 l4 -6 h22 v40 h-40 Z`} />
    <rect className="ms-folder-f" x={x} y={y + 8} width="40" height="32" rx="2" />
  </g>
);

const pose: Pose = {
  id: "ingest", n: 31, cat: "system", name: "Sorts the sheets", wired: false, file: "poses/system/31-ingest.tsx",
  trigger: "Ingest running: sorts sheets into folders (gallery only: no live ingest status in the chat).",
  Art: () => (
    <g>
      <Body />
      <Eyes dy={2} className="ms-lr" />
      <Cheeks />
      <Smile />
      <Arm d="M24 86 Q8 80 4 64" hx={4} hy={60} />
      <Arm d="M96 86 Q112 80 116 64" hx={116} hy={60} />
      <rect className="ms-paper ms-fly1" x="108" y="34" width="16" height="20" rx="2" />
      <rect className="ms-paper ms-fly2" x="-4" y="34" width="16" height="20" rx="2" />
      <Folder x={-38} y={152} />
      <Folder x={118} y={152} />
    </g>
  ),
};
export default pose;
