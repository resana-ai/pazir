import path from "node:path";
import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

/** The new-hire portal: a phone-first PWA under /welcome on the product's domain. */
const config: NextConfig = {
  // Keep numeric loopback origins intact so locale rewrites stay in this server.
  skipProxyUrlNormalize: true,
  basePath: "/welcome",
  output: "standalone",
  outputFileTracingRoot: path.join(import.meta.dirname, "../.."),
  transpilePackages: ["@resana/ui"],
  reactCompiler: true,
  cacheComponents: true,
  typedRoutes: true,
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Strict-Transport-Security", value: "max-age=31536000" },
          { key: "Referrer-Policy", value: "same-origin" },
          { key: "Permissions-Policy", value: "camera=(self), geolocation=(), microphone=()" },
          { key: "X-Frame-Options", value: "DENY" },
          // personal data: never kept by the browser or a proxy (product doc §4 pazira-portal)
          { key: "Cache-Control", value: "no-store" },
          {
            key: "Content-Security-Policy",
            value: [
              "default-src 'self'",
              "script-src 'self' 'unsafe-inline'",
              "style-src 'self' 'unsafe-inline'",
              "img-src 'self' data: blob:",
              "font-src 'self'",
              "connect-src 'self'",
              "frame-ancestors 'none'",
              "form-action 'self' http://localhost:* https://*.resana.ai",
              "base-uri 'self'",
            ].join("; "),
          },
        ],
      },
    ];
  },
};

export default withNextIntl(config);
