// @vitest-environment node
import "next/dist/server/node-environment-baseline";
import { adapter } from "next/dist/server/web/adapter";
import { getRelativeURL } from "next/dist/shared/lib/router/utils/relativize-url";
import { afterEach, expect, it, vi } from "vitest";
import config from "../next.config";
import { SESSION_COOKIE } from "./lib/constants";
import proxy from "./proxy";

afterEach(() => {
  vi.unstubAllEnvs();
});

it.each(["127.0.0.1", "[::1]", "localhost", "0.0.0.0"])("keeps locale routing internal on %s", async (host) => {
  // Mirror the build-time flag consumed by the Next.js adapter.
  vi.stubEnv("__NEXT_NO_MIDDLEWARE_URL_NORMALIZE", config.skipProxyUrlNormalize ? "1" : undefined);
  async function route(path: string, signedIn = true) {
    const url = `http://${host}:3000/welcome${path}`;
    const { response, waitUntil } = await adapter({
      page: "/proxy",
      handler: async (request) => proxy(request),
      request: {
        method: "GET",
        url,
        headers: {
          host: "product.example.test",
          ...(signedIn && { cookie: `${SESSION_COOKIE}=test` }),
          ...(path.includes("_rsc=") && { rsc: "1" }),
        },
        nextConfig: { basePath: config.basePath },
        signal: new AbortController().signal,
      },
    });
    await waitUntil;
    const target = response.headers.get("x-middleware-rewrite") ?? response.headers.get("location");
    return target ? getRelativeURL(target, url) : null;
  }

  expect(await route("/documents?q=abc")).toBe("/welcome/fa/documents?q=abc");
  expect(await route("/documents?_rsc=demo")).toBe("/welcome/fa/documents?_rsc=demo");
  expect(await route("/fa/documents?q=abc")).toBe("/welcome/documents?q=abc");
  // The portal's base path is put back by next-intl even when the locale is explicit.
  expect(await route("/en/documents")).toBe("/welcome/en/documents");
  expect(await route("/en/documents?q=abc", false)).toBe(
    "/welcome/api/auth/login?returnTo=%2Fen%2Fdocuments%3Fq%3Dabc",
  );
  expect(await route("/documents?q=abc", false)).toBe("/welcome/api/auth/login?returnTo=%2Fdocuments%3Fq%3Dabc");
});
