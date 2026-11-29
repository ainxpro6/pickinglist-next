import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async rewrites() {
    if (process.env.VERCEL) {
      return [];
    }
    return [
      {
        source: "/api/process",
        destination: "/api/local-process",
      },
    ];
  },
};

export default nextConfig;
