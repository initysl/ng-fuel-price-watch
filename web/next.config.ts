import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The dashboard is a standalone app inside the repository. Pin the root so
  // Turbopack doesn't walk up to unrelated lockfiles in the user's home dir.
  turbopack: { root: process.cwd() },
  // The site is static with daily revalidation. Keep the build from opening more
  // database connections than the web_reader role allows (CONNECTION LIMIT 20).
  experimental: { cpus: 3 },
};

export default nextConfig;
