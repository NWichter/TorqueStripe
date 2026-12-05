import { Body, Cheeks, ClosedEyes, type Pose } from "../../base";

const pose: Pose = {
  id: "sleepy", n: 10, cat: "loading", name: "Taking longer", wired: true, file: "poses/loading/10-sleepy.tsx",
  trigger: "Loading for more than 8 s: dozes off until the answer arrives.",
  Art: () => (
    <g>
      <g className="ms-breathe">
        <Body />
        <ClosedEyes />
        <Cheeks y={66} />
        <ellipse className="ms-ink" cx="60" cy="71" rx="4" ry="3" />
      </g>
      <text className="ms-z" x="96" y="20">z</text>
      <text className="ms-z" x="96" y="20">z</text>
      <text className="ms-z" x="96" y="20">Z</text>
    </g>
  ),
};
export default pose;
