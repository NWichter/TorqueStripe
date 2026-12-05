import type { Metadata } from "next";

export const metadata: Metadata = { title: "Internal", robots: { index: false, follow: false } };

export const dynamic = "force-static";

export default function TeamInternal() {
  return (
    <main style={{ maxWidth: 560, margin: "20vh auto", padding: "0 1rem", textAlign: "center" }}>
      <h1>Internal</h1>
      <p>These pages are team working notes and are not part of the submission.</p>
      <p>
        <a href="/chat">Open the assistant</a>
      </p>
    </main>
  );
}
