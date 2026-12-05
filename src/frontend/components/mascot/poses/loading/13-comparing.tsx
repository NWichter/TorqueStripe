import { Body, Cheeks, Eyes, Flat, MiniScrew, type Pose } from "../../base";

const pose: Pose = {
  id: "comparing", n: 13, cat: "loading", name: "Comparing two products", wired: true, file: "poses/loading/13-comparing.tsx",
  trigger: "Loading a comparison question (vs, compare, difference, Unterschied …), instead of screwing in.",
  Art: () => (
    <g>
      <Body />
      <Eyes dy={3} className="ms-lr" />
      <Cheeks />
      <Flat />
      <g className="ms-tip">
        <line className="ms-stroke ms-thick" x1="-2" y1="106" x2="122" y2="106" />
        <path className="ms-stroke" d="M2 106 L-14 138 M2 106 L18 138 M118 106 L102 138 M118 106 L134 138" />
        <path className="ms-pan" d="M-18 138 Q2 150 22 138 Z" />
        <path className="ms-pan" d="M98 138 Q118 150 138 138 Z" />
        <MiniScrew x={-8} y={104} s={0.17} />
        <MiniScrew x={108} y={104} s={0.17} stripe />
      </g>
      <circle className="ms-hub" cx="60" cy="106" r="4.5" />
    </g>
  ),
};
export default pose;
