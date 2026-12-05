import { BigSmile, Body, Cheeks, HappyEyes, Spark, type Pose } from "../../base";

const pose: Pose = {
  id: "thumbsup", n: 23, cat: "feedback", name: "Thumbs up", wired: true, file: "poses/feedback/23-thumbs-up.tsx",
  trigger: "Positive feedback on an answer: thumbs up back.",
  Art: () => (
    <g className="ms-bob">
      <Body />
      <HappyEyes />
      <Cheeks y={66} />
      <BigSmile />
      <g className="ms-thumb">
        <path className="ms-arm" d="M96 86 Q112 82 112 68" />
        <rect className="ms-hand" x="103" y="54" width="18" height="15" rx="5" />
        <rect className="ms-hand" x="105" y="39" width="7" height="18" rx="3.5" />
      </g>
      <Spark x={134} y={34} s={0.7} />
    </g>
  ),
};
export default pose;
