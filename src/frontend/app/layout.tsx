import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "./globals.css";
import "./tokens.css";
import { BRAND } from "../lib/brand";
import { Toaster } from "../components/Toast";
import { Footer, Nav } from "../components/Chrome";

const TITLE = `${BRAND.name} – Product Knowledge Assistant`;
const DESCRIPTION = `${BRAND.claim}. Built on Apertus.`;
const URL = `https://${BRAND.site}`;

const inter = localFont({ src: "./fonts/inter-latin-wght-normal.woff2", variable: "--font-ui", weight: "100 900", display: "swap" });

const THEME_INIT = `try{var t=localStorage.getItem("aiv-theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

export const metadata: Metadata = {
  metadataBase: new globalThis.URL(URL),
  title: TITLE,
  description: DESCRIPTION,
  robots: { index: false, follow: false },
  openGraph: { type: "website", url: URL, siteName: BRAND.name, title: TITLE, description: DESCRIPTION },
  twitter: { card: "summary_large_image", title: TITLE, description: DESCRIPTION },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={inter.variable} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT }} />
        <script src="/mascot-config.js" />
      </head>
      <body>
        <Nav />
        <div id="main" tabIndex={-1}>{children}</div>
        <Footer />
        <Toaster />
      </body>
    </html>
  );
}
