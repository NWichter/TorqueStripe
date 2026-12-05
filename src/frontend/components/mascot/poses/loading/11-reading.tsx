import { Arm, Body, Cheeks, Eyes, Smile, type Pose } from "../../base";

const Lines = ({ x }: { x: number }) => (
  <>
    {[108, 118, 128, 138].map((y, i) => (
      <rect key={y} className="ms-pline" x={x + 6} y={y} width={i === 3 ? 20 : 32} height="3.5" rx="1.75" />
    ))}
  </>
);

const pose: Pose = {
  id: "reading", n: 11, cat: "loading", name: "Reading the datasheet", wired: true, file: "poses/loading/11-reading.tsx",
  trigger: "Loading, stage “rerank”: leafs through the best candidate pages.",
  Art: () => (
    <g>
      <Body />
      <Eyes dx={0} dy={6} className="ms-lines" />
      <Cheeks />
      <Smile />
      <rect className="ms-cover" x="12" y="95" width="96" height="62" rx="4" />
      <rect className="ms-paper" x="16" y="98" width="44" height="55" rx="2" />
      <rect className="ms-paper" x="60" y="98" width="44" height="55" rx="2" />
      <Lines x={16} />
      <Lines x={60} />
      <rect className="ms-paper ms-flip" x="60" y="98" width="44" height="55" rx="2" />
      <Arm d="M24 86 Q8 120 16 148" hx={16} hy={150} />
      <Arm d="M96 86 Q112 120 104 148" hx={104} hy={150} />
    </g>
  ),
};
export default pose;
