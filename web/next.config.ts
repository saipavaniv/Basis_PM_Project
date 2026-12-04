import type { NextConfig } from "next";

const api = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const dev = process.env.NODE_ENV !== "production";
// Hosted with the API behind a Cloudflare quick tunnel: allow the tunnel and the file that says where it is.
const discovery = (process.env.NEXT_PUBLIC_BACKEND_DISCOVERY || "").split(",").map((u) => u.trim()).filter(Boolean);
const tunnel = discovery.length ? ["https://*.trycloudflare.com", ...discovery.map((u) => new URL(u).origin)] : [];

// Content-Security-Policy: scripts only from this app, network calls only to the Basis API, no framing.
// (Next.js needs inline scripts for hydration; 'unsafe-eval' only in development for fast refresh.)
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob: https:",          // app icons from Play / App Store / GitHub
  "font-src 'self' data:",
  `connect-src 'self' ${api} ${api.replace("127.0.0.1", "localhost")}${tunnel.length ? " " + tunnel.join(" ") : ""}${dev ? " ws: http://localhost:* http://127.0.0.1:*" : ""}`,
  "frame-ancestors 'none'",
  "form-action 'self'",
  "base-uri 'self'",
  "object-src 'none'",
].join("; ");

const config: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  images: { unoptimized: true },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
        ],
      },
    ];
  },
};

export default config;
