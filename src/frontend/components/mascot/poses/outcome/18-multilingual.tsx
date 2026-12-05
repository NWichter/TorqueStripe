import { Body, Cheeks, Eyes, type Pose } from "../../base";

const WORDS = ["Hoi", "Bonjour", "Ciao", "Allegra", "Hello"];

const pose: Pose = {
  id: "multilingual", n: 18, cat: "outcome", name: "Speaks five languages", wired: true, file: "poses/outcome/18-multilingual.tsx",
  trigger: "No answer because the language is not supported: speech bubble cycles Hoi, Bonjour, Ciao, Allegra, Hello.",
  Art: () => (
    <g>
      <g className="ms-bob">
        <Body />
        <Eyes />
        <Cheeks />
        <ellipse className="ms-mouth ms-talk" cx="60" cy="71" rx="5" ry="4.5" />
      </g>
      <path className="ms-paper" d="M96 -28 H148 Q160 -28 160 -16 V-6 Q160 6 148 6 H108 L96 18 L100 6 H96 Q84 6 84 -6 V-16 Q84 -28 96 -28 Z" />
      {WORDS.map((w) => (
        <text key={w} className="ms-word" x="122" y="-6">{w}</text>
      ))}
    </g>
  ),
};
export default pose;
