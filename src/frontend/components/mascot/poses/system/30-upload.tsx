import { Arm, Body, Cheeks, Eyes, type Pose } from "../../base";

const pose: Pose = {
  id: "upload", n: 30, cat: "system", name: "Carries the upload", wired: false, file: "poses/system/30-upload.tsx",
  trigger: "Document upload, progress bar fills (gallery only: the mascot is shown on the chat page).",
  Art: () => (
    <g>
      <rect className="ms-track" x="10" y="-28" width="100" height="10" rx="5" />
      <rect className="ms-fill" x="10" y="-28" width="100" height="10" rx="5" />
      <g className="ms-walk">
        <Body />
        <Eyes dy={3} />
        <Cheeks />
        <path className="ms-stroke" d="M54 71 L66 71" />
        <rect className="ms-box" x="22" y="100" width="76" height="46" rx="3" />
        <rect className="ms-tape" x="54" y="100" width="12" height="46" />
        <path className="ms-stroke-w" d="M60 134 V112 M52 120 L60 112 L68 120" />
        <Arm d="M24 86 Q8 112 20 124" hx={20} hy={126} />
        <Arm d="M96 86 Q112 112 100 124" hx={100} hy={126} />
      </g>
    </g>
  ),
};
export default pose;
