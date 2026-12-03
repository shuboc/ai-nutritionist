import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // 前端打 /api/*，由 Next.js 轉給本機的 FastAPI：瀏覽器只跟同一個 origin 溝通，不用處理 CORS
  async rewrites() {
    return [{ source: "/api/:path*", destination: "http://127.0.0.1:8000/:path*" }];
  },
  experimental: {
    // rewrites 代理預設 30 秒逾時；一次評分（tool loop + 可能的 retry）可能超過 30 秒
    proxyTimeout: 120_000,
  },
};

export default nextConfig;
