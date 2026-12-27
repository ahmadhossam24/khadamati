import type { NextConfig } from "next";
const config: NextConfig = {
  trailingSlash: true,
  async rewrites() {
    const backend = process.env.DJANGO_INTERNAL_URL || "http://127.0.0.1:8000";
    return [
      { source: "/api/:path*/", destination: `${backend}/api/:path*/` },
      { source: "/ws/:path*/", destination: `${backend}/ws/:path*/` },
    ];
  },
};
export default config;
