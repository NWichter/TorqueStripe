import { Arm, Body, Cheeks, ClosedEyes, Eyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "wake", n: 5, cat: "idle", name: "Waking up", wired: true, file: "poses/idle/05-wake.tsx",
  trigger: "The tab becomes visible again after at least 30 s in the background.",
  Art: () => (
    <g className="ms-wk">
      <Body />
      <g className="ms-wk-sleep"><ClosedEyes /><text className="ms-z-static" x="98" y="16">z</text></g>
      <g className="ms-wk-open"><Eyes /><Smile /></g>
      <Cheeks />
      <g className="ms-wk-arms">
        <Arm d="M24 86 Q8 64 12 38" hx={12} hy={34} />
        <Arm d="M96 86 Q112 64 108 38" hx={108} hy={34} />
      </g>
      <ellipse className="ms-mouth ms-wk-yawn" cx="60" cy="72" rx="5" ry="6" />
    </g>
  ),
};
export default pose;
