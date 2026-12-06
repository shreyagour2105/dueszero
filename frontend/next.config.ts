import type { NextConfig } from "next";

if (process.env.RENDER === "true") {
  const configured = process.env.NEXT_PUBLIC_API_URL;
  const api = configured ? new URL(configured) : null;
  if (!api || api.protocol !== "https:" || api.pathname !== "/" || api.search || api.hash ||
      api.username || api.password || ["localhost", "127.0.0.1", "0.0.0.0", "[::1]"].includes(api.hostname)) {
    throw new Error("Set NEXT_PUBLIC_API_URL to the public HTTPS backend origin.");
  }
}

const nextConfig: NextConfig = {
  outputFileTracingRoot: __dirname,
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "X-Frame-Options", value: "DENY" },
      ],
    }];
  },
  webpack(config) {
    config.module.rules.push({
      test: /globals\.css$/,
      include: /[\/]app[\/]/,
      enforce: "pre",
      use: ["@tailwindcss/turbopack"],
    });
    return config;
  },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    root: __dirname,
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
