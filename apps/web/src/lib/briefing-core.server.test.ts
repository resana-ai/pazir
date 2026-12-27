import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { afterEach, describe, expect, it, vi } from "vitest";
import { loadBriefing } from "@/lib/briefing-core";

const BRIEFING = {
  headline: "Two new hires start next week.",
  items: [{ title: "Finish Arman's documents", detail: "His ID card is missing.", goal: "Remind Arman" }],
};

/** The previous Core's briefing route, as a real HTTP server (Core v2 has none). */
async function previousCore(status: number, body: unknown) {
  const seen: { url: string; headers: Record<string, string | string[] | undefined> }[] = [];
  const server: Server = createServer((request, response) => {
    seen.push({ url: request.url ?? "", headers: request.headers });
    response.statusCode = status;
    response.setHeader("Content-Type", "application/json");
    response.end(JSON.stringify(body));
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  return { url: `http://127.0.0.1:${(server.address() as AddressInfo).port}`, seen, server };
}

describe("loadBriefing", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("asks the previous Core for this product's briefing as the person", async () => {
    const core = await previousCore(200, BRIEFING);
    try {
      vi.stubEnv("RESANA_CORE_URL", core.url);
      const briefing = await loadBriefing("token-1", "org_1", "pazira", "en");
      expect(briefing?.items).toHaveLength(1);
      expect(core.seen[0]?.url).toBe("/platform/v1/copilot/briefing?product=pazira&locale=en");
      expect(core.seen[0]?.headers.authorization).toBe("Bearer token-1");
      expect(core.seen[0]?.headers["x-resana-org"]).toBe("org_1");
    } finally {
      core.server.close();
    }
  });

  it("has nothing to show when Core says no, is away, or the person has no token", async () => {
    const refusing = await previousCore(503, {});
    try {
      vi.stubEnv("RESANA_CORE_URL", refusing.url);
      expect(await loadBriefing("token-1", "org_1", "pazira", "fa")).toBeNull();
      expect(await loadBriefing("", "org_1", "pazira", "fa")).toBeNull();
    } finally {
      refusing.server.close();
    }
    vi.stubEnv("RESANA_CORE_URL", "http://127.0.0.1:9");
    expect(await loadBriefing("token-1", "org_1", "pazira", "fa")).toBeNull();
  });
});
