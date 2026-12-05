import { Arm, Body, Cheeks, Eyes, Smile, type Pose } from "../../base";

const pose: Pose = {
  id: "writing", n: 25, cat: "project", name: "Writes a note", wired: true, file: "poses/project/25-writing.tsx",
  trigger: "A project note is saved: scribbles on a small notepad.",
  Art: () => (
    <g>
      <Body />
      <Eyes dx={3} dy={6} />
      <Cheeks />
      <Smile />
      <ellipse className="ms-tongue" cx="65" cy="73" rx="2.6" ry="2.2" />
      <rect className="ms-paper" x="44" y="100" width="52" height="58" rx="5" />
      <rect className="ms-clip" x="61" y="96" width="18" height="8" rx="3" />
      <path className="ms-wline w1" d="M52 116 H88" />
      <path className="ms-wline w2" d="M52 128 H84" />
      <path className="ms-wline w3" d="M52 140 H76" />
      <Arm d="M24 86 Q20 128 42 142" hx={44} hy={143} />
      <g className="ms-scribble">
        <path className="ms-arm" d="M96 86 Q106 108 86 120" />
        <g transform="translate(82 124) rotate(25)">
          <rect className="ms-pencil" x="-3" y="-24" width="6" height="18" />
          <path className="ms-woodtip" d="M-3 -6 L0 2 L3 -6 Z" />
          <rect className="ms-eraser" x="-3" y="-29" width="6" height="5" />
        </g>
        <circle className="ms-hand" cx="86" cy="118" r="6" />
      </g>
    </g>
  ),
};
export default pose;
