import type { NextConfig } from "next";

// Cecil's web UI is a static export: plain HTML/JS/CSS with no Node server.
// The same `out/` folder can be served by Vercel, by the Pi (FastAPI), or by
// `npx serve out` locally. All data comes from the Cecil API at runtime, whose
// address is set with NEXT_PUBLIC_API_URL at build time ("" = same origin).
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
