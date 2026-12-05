export const dynamic = "force-dynamic";

export function GET() {
  const v = (process.env.MASCOT ?? "right").trim().toLowerCase();
  const mode = v === "off" || v === "left" ? v : "right";
  const z = (process.env.MASCOT_SIZE ?? "l").trim().toLowerCase();
  const size = z === "s" || z === "m" ? z : "l";
  const d3 = (process.env.SHOW_3D ?? "on").trim().toLowerCase() === "off" ? "off" : "on";
  return new Response(`document.documentElement.dataset.mascot=${JSON.stringify(mode)};document.documentElement.dataset.mascotSize=${JSON.stringify(size)};document.documentElement.dataset.show3d=${JSON.stringify(d3)};`, {
    headers: { "Content-Type": "text/javascript; charset=utf-8", "Cache-Control": "no-store" },
  });
}
