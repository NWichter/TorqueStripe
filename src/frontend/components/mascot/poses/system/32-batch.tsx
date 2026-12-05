import { MiniScrew, type Pose } from "../../base";

const pose: Pose = {
  id: "batch", n: 32, cat: "system", name: "Batch march", wired: false, file: "poses/system/32-batch.tsx",
  trigger: "Batch mode: a row of small screws marches through (gallery only: the batch page has its own progress).",
  Art: () => (
    <g>
      <line className="ms-ground" x1="-40" y1="170" x2="160" y2="170" />
      {[0, 1, 2, 3].map((i) => (
        <g key={i} className="ms-march" style={{ animationDelay: `${-i * 1.6}s` }}>
          <g className="ms-step" style={{ animationDelay: `${-i * 0.2}s` }}>
            <MiniScrew x={-40} y={100} s={0.34} stripe={i === 3} />
          </g>
        </g>
      ))}
    </g>
  ),
};
export default pose;
