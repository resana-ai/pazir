import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

/**
 * Unit tests only for what runs without a request: pure helpers, client components with the real
 * providers (an action is a plain function that writes down what it got) and server helpers that
 * need neither Core nor the API. Pages, server actions, route handlers, the session and the sign-in
 * flow run against the compose stack with Resana Core in Playwright (e2e/).
 */
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
  test: {
    globals: true,
    // userEvent-driven dialogs take seconds on a loaded runner; 5 s (the default) timed them out
    testTimeout: 20_000,
    projects: [
      {
        extends: true,
        test: {
          name: "client",
          environment: "jsdom",
          setupFiles: ["./vitest.setup.ts"],
          include: ["src/**/*.test.{ts,tsx}"],
          exclude: ["src/**/*.server.test.ts"],
          // next-intl imports `next/navigation` without an extension, which Node's ESM loader
          // refuses and Next's bundler accepts: let Vite resolve it as Next would
          server: { deps: { inline: ["next-intl"] } },
        },
      },
      {
        extends: true,
        // server modules import `server-only`, which resolves to nothing under React's server
        // condition, as in Next's server bundle
        ssr: { resolve: { conditions: ["react-server", "node", "import", "default"] } },
        // and `next/navigation` is its server build there, as Next's bundler picks it
        resolve: {
          alias: { "next/navigation": "next/dist/client/components/navigation.react-server.js" },
        },
        test: {
          name: "server",
          environment: "node",
          include: ["src/**/*.server.test.ts"],
          server: { deps: { inline: ["server-only", "next-intl"] } },
        },
      },
    ],
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      exclude: [
        "src/**/*.test.{ts,tsx}",
        "src/test-utils.tsx",
        "src/lib/api/schema.d.ts",
        "src/i18n/**",
        // run in Playwright against the compose stack (e2e/): pages, layouts, route handlers,
        // server actions, the session and its gate on each step, and the API client
        "src/app/**",
        "src/lib/actions.ts",
        "src/lib/session.ts",
        "src/lib/steps.ts",
        "src/lib/api/client.ts",
        // the browser's own image decoding and canvas, which jsdom lacks: Chromium runs it in e2e/
        "src/lib/browser-image.ts",
        "src/instrumentation.ts",
      ],
      thresholds: { lines: 80, functions: 80, statements: 80, branches: 70 },
    },
  },
});
