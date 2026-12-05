import { Body, Wavy, type Pose } from "../../base";

const pose: Pose = {
  id: "confused", n: 15, cat: "outcome", name: "Not in the documents", wired: true, file: "poses/outcome/15-confused.tsx",
  trigger: "No answer (not in the documents, out of scope): tilts the head, a question mark appears.",
  Art: () => (
    <g>
      <g className="ms-tilt">
        <Body />
        <circle className="ms-eyew" cx="44" cy="52" r="15" />
        <circle className="ms-eyew" cx="76" cy="52" r="13" />
        <circle className="ms-ink" cx="42" cy="49" r="7" />
        <circle className="ms-ink" cx="74" cy="49" r="6" />
        <circle className="ms-shine" cx="45" cy="46" r="2.4" />
        <circle className="ms-shine" cx="77" cy="46" r="2.2" />
        <path className="ms-stroke ms-mid" d="M30 34 L54 40" />
        <Wavy />
      </g>
      <text className="ms-q" x="112" y="10">?</text>
    </g>
  ),
};
export default pose;
