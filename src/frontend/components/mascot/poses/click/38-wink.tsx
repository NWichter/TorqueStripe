import { Body, Cheeks, type Pose } from "../../base";

const pose: Pose = {
  id: "wink", n: 38, cat: "click", name: "Wink", wired: true, file: "poses/click/38-wink.tsx",
  trigger: "Click on the mascot (random): winks and gives a thumbs up.",
  Art: () => (
    <g className="ms-bob">
      <Body />
      <path className="ms-stroke ms-thick" d="M31 55 Q44 45 57 55" />
      <circle className="ms-eyew" cx="76" cy="52" r="15" />
      <circle className="ms-ink" cx="78" cy="54" r="7.5" />
      <circle className="ms-shine" cx="81" cy="51" r="2.6" />
      <Cheeks />
      <path className="ms-stroke" d="M50 68 Q60 77 70 66" />
      <g className="ms-wthumb">
        <path className="ms-arm" d="M96 86 Q112 82 112 68" />
        <rect className="ms-hand" x="103" y="54" width="18" height="15" rx="5" />
        <rect className="ms-hand" x="105" y="39" width="7" height="18" rx="3.5" />
      </g>
    </g>
  ),
};
export default pose;
