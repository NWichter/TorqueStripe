export const dynamic = "force-dynamic";

export default function LongVideoPage() {
  return (
    <main id="main" className="wrap">
      <h1>Video (long)</h1>
      <p className="muted">The full walkthrough of the live app, about 3 to 4 minutes. The short demo video is <a href="/video">here</a>.</p>
      <video src="/api/media/demo-long.mp4" controls playsInline style={{ width: "100%", borderRadius: 12 }} />
      <p><a href="/pitch/">Back to the pitch</a></p>
    </main>
  );
}
