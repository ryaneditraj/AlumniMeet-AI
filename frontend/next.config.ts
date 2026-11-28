import type { NextConfig } from "next";

const BACKEND =
  process.env.BACKEND_URL ||
  (process.env.VERCEL
    ? "https://alumnimeet-api-ryaneditraj2-1084s-projects.vercel.app"
    : "http://localhost:8000");

const nextConfig: NextConfig = {
  async rewrites() {
    // All /api/* traffic is proxied server-side to FastAPI.
    // The browser never talks to the AI provider directly.
    return [
      {
        source: "/api/:path*",
        destination: `${BACKEND}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
