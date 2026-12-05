import { Arm, Body, Cheeks, Eyes, type Pose } from "../../base";

const pose: Pose = {
  id: "sadbrave", n: 24, cat: "feedback", name: "Sad but brave", wired: true, file: "poses/feedback/24-sad-brave.tsx",
  trigger: "Negative feedback on an answer: droops for a moment, then perks up with a small fist.",
  Art: () => (
    <g className="ms-sb">
      <Body />
      <Cheeks />
      <g className="ms-sb-sad">
        <Eyes dx={0} dy={7} blink={false} />
        <path className="ms-stroke ms-mid" d="M32 38 L54 33" />
        <path className="ms-stroke ms-mid" d="M66 33 L88 38" />
        <path className="ms-stroke" d="M53 75 Q60 69 67 75" />
      </g>
      <g className="ms-sb-brave">
        <Eyes dy={2} />
        <path className="ms-stroke ms-mid" d="M32 32 L54 36" />
        <path className="ms-stroke ms-mid" d="M66 36 L88 32" />
        <path className="ms-stroke" d="M52 68 Q60 76 68 68" />
        <Arm className="ms-fist" d="M96 86 Q114 84 112 62" hx={112} hy={58} />
      </g>
    </g>
  ),
};
export default pose;
