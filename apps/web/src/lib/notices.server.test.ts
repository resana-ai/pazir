import { afterEach, describe, expect, it, vi } from "vitest";
import { noticesUrl } from "@/lib/notices";

afterEach(() => vi.unstubAllEnvs());

describe("noticesUrl", () => {
  it("leads to the notice page of the Core people sign in to", () => {
    vi.stubEnv("RESANA_CORE_PUBLIC_URL", "https://core.example/");
    expect(noticesUrl()).toBe("https://core.example/account/notifications");
  });

  it("is absent without a Core", () => {
    vi.stubEnv("RESANA_CORE_PUBLIC_URL", "");
    vi.stubEnv("OIDC_ISSUER", "");
    expect(noticesUrl()).toBeNull();
  });
});
