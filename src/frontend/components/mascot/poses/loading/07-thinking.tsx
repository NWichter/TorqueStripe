import { Arm, Body, Cheeks, Eyes, type Pose } from "../../base";

const Gear = ({ x, y, r, rev }: { x: number; y: number; r: number; rev?: boolean }) => {
  const teeth = (2 * Math.PI * r) / (r > 7 ? 16 : 12);
  return (
    <g transform={`translate(${x} ${y})`}>
      <g className={`ms-gear${rev ? " rev" : ""}`}>
        <circle className="ms-teeth" r={r} strokeDasharray={`${teeth} ${teeth}`} />
        <circle className="ms-hub" r={r - 3.5} />
        <circle className="ms-ink" r="1.8" />
      </g>
    </g>
  );
};

const pose: Pose = {
  id: "thinking", n: 7, cat: "loading", name: "Thinking", wired: true, file: "poses/loading/07-thinking.tsx",
  trigger: "Loading, stage “understand”: reads the question, before the search starts.",
  Art: () => (
    <g>
      <g className="ms-ponder">
        <Body />
        <Eyes dx={5} dy={-5} r={7} />
        <path className="ms-stroke ms-mid" d="M66 32 Q77 26 88 31" />
        <Cheeks />
        <path className="ms-stroke" d="M54 72 Q58 70 66 73" />
        <Arm d="M24 86 Q28 100 44 86" hx={46} hy={84} />
      </g>
      <g className="ms-tdots">
        <circle cx="102" cy="26" r="3" /><circle cx="110" cy="14" r="4" />
      </g>
      <Gear x={126} y={-6} r={10} />
      <Gear x={143} y={-21} r={7} rev />
    </g>
  ),
};
export default pose;
