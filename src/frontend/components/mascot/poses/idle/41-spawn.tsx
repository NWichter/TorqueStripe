import { BigSmile, Body, Cheeks, Eyes, type Pose } from "../../base";

const pose: Pose = {
  id: "spawn", n: 41, cat: "idle", name: "Spawn", wired: true, file: "poses/idle/41-spawn.tsx",
  trigger: "First appearance on the chat page: screws itself up out of the floor with a spin and dust, the yellow stripe flashes, then it waves. Reduced motion: fades in.",
  Art: () => (
    <g>
      <g className="ms-spawn">
        <g className="ms-spawn-spin">
          <Body />
          <Eyes blink={false} />
          <Cheeks />
          <BigSmile />
        </g>
        <path className="ms-stripe ms-flash" d="M22 32 L98 22" />
      </g>
      <rect className="ms-insul" x="-10" y="176" width="140" height="24" rx="3" />
      <rect className="ms-insul-top" x="-10" y="170" width="140" height="8" rx="3" />
      <g className="ms-dust ms-sdust">
        <circle cx="40" cy="168" r="4" style={{ ["--dx" as string]: "-18px" }} />
        <circle cx="80" cy="168" r="4" style={{ ["--dx" as string]: "18px" }} />
        <circle cx="60" cy="168" r="3" style={{ ["--dx" as string]: "-4px" }} />
      </g>
    </g>
  ),
};
export default pose;
