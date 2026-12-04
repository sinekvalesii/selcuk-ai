import type { NextConfig } from "next";

// Sunucuda Caddy /api isteklerini backend'e yönlendirir (aynı origin, CORS yok).
// Yerel geliştirmede `npm run dev` için /api → BACKEND_URL yeniden yazılır.
const backend = process.env.BACKEND_URL || "http://localhost:8000";

const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  async rewrites() {
    return process.env.NODE_ENV === "development" ? [{ source: "/api/:path*", destination: `${backend}/api/:path*` }] : [];
  },
};
export default config;
