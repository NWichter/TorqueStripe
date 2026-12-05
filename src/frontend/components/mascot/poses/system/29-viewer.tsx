import { Body, Cheeks, Eyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "viewer", n: 29, cat: "system", name: "Shows the passage", wired: true, file: "poses/system/29-viewer.tsx",
  trigger: "Source viewer opened: points at the yellow highlight.",
  Art: () => (
    <g>
      <rect className="ms-paper" x="-38" y="44" width="56" height="78" rx="4" />
      <rect className="ms-found-static" x="-34" y="77" width="48" height="11" rx="4" />
      {[54, 66, 80, 94, 106].map((y, i) => (
        <rect key={y} className="ms-pline" x="-31" y={y} width={i % 2 ? 30 : 40} height="4" rx="2" />
      ))}
      <g transform="translate(30 0)">
        <Body />
        <Eyes dx={-5} dy={3} />
        <Cheeks />
        <Smile />
        <g className="ms-poke2">
          <path className="ms-arm" d="M24 86 Q8 84 -4 83" />
          <circle className="ms-hand" cx="-6" cy="83" r="6" />
          <path className="ms-arm ms-finger" d="M-12 83 L-20 83" />
        </g>
      </g>
    </g>
  ),
};
export default pose;
