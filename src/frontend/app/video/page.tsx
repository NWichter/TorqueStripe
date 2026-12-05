export const dynamic = "force-dynamic";

export default function VideoPage() {
  const src = process.env.DEMO_VIDEO_URL || "/api/media/demo.mp4";
  return (
    <main id="main" className="wrap">
      <h1>Demo video</h1>
      {src ? (
        src.includes("youtube.com/embed") ? (
          <iframe src={src} title="TorqueStripe demo" style={{ width: "100%", aspectRatio: "16 / 9", border: 0, borderRadius: 12 }} allow="fullscreen; picture-in-picture" allowFullScreen />
        ) : (
          <video src={src} controls playsInline style={{ width: "100%", borderRadius: 12 }} />
        )
      ) : (
        <p className="muted">The demo video follows with the submission.</p>
      )}
      <p><a href="/video/long">Video (long)</a>, the full walkthrough of the live app.</p>
      <p><a href="/pitch/">Back to the pitch</a></p>
    </main>
  );
}
