import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The site is static with daily revalidation. Keep the build from opening more
  // database connections than the web_reader role allows (CONNECTION LIMIT 20).
  experimental: { cpus: 3 },
};

export default nextConfig;
