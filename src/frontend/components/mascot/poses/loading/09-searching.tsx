import { Body, Eyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "searching", n: 9, cat: "loading", name: "Checking the source", wired: true, file: "poses/loading/09-searching.tsx",
  trigger: "Loading, stages “answer”, “check”, “verify”: candidate passages found and being checked.",
  Art: () => (
    <g>
      <rect className="ms-paper" x="84" y="48" width="70" height="104" rx="5" />
      <rect className="ms-found" x="88" y="82" width="62" height="11" rx="4" />
      {[58, 72, 86, 100, 114, 128].map((y, i) => (
        <rect key={y} className="ms-pline" x="92" y={y} width={i % 3 === 2 ? 36 : i % 2 ? 46 : 54} height="4" rx="2" />
      ))}
      <g transform="translate(-30 6) scale(.95)">
        <Body />
        <Eyes dx={8} dy={0} />
        <Smile />
      </g>
      <g className="ms-scan">
        <circle className="ms-lens" cx="118" cy="88" r="17" />
        <line className="ms-stroke ms-handle" x1="130" y1="100" x2="145" y2="117" />
      </g>
    </g>
  ),
};
export default pose;
