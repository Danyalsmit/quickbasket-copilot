import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // No backend proxy; the frontend calls http://localhost:8000 directly
};

export default nextConfig;
