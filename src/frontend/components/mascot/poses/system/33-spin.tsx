import { Body, Cheeks, Eyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "spin", n: 33, cat: "system", name: "3D spin", wired: true, file: "poses/system/33-spin.tsx",
  trigger: "A 3D model is opened from an answer: spins once around its axis.",
  Art: () => (
    <g>
      <ellipse className="ms-orbit" cx="60" cy="194" rx="48" ry="8" />
      <path className="ms-stroke" d="M100 199 L110 198 L104 190" />
      <g className="ms-spin">
        <Body />
        <g className="ms-face3d">
          <Eyes />
          <Cheeks />
          <Smile />
        </g>
      </g>
      <text className="ms-label" x="132" y="6">3D</text>
    </g>
  ),
};
export default pose;
