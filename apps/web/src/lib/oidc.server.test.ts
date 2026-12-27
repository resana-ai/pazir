import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { pkceChallenge, randomToken, safeReturnTo, seal, serverUrl, trusted, unseal } from "./oidc";

/** The settings `env()` reads once; set before the first call and put back afterwards. */
const SETTINGS = {
  SESSION_SECRET: "test-session-secret-test-session-secret",
  OIDC_ISSUER: "http://localhost:8080",
  OIDC_INTERNAL_URL: "http://core:8080",
};
const before: Record<string, string | undefined> = {};

beforeAll(() => {
  for (const [name, value] of Object.entries(SETTINGS)) {
    before[name] = process.env[name];
    process.env[name] = value;
  }
});
afterAll(() => {
  for (const [name, value] of Object.entries(before)) {
    if (value === undefined) delete process.env[name];
    else process.env[name] = value;
  }
});

// Discovery and the code exchange run against Resana Core in the end-to-end tests (e2e/auth.spec.ts).
describe("oidc helpers", () => {
  it("only allows same-origin relative return paths", () => {
    expect(safeReturnTo("/dashboard?x=1")).toBe("/dashboard?x=1");
    expect(safeReturnTo("https://evil.test")).toBe("/dashboard");
    expect(safeReturnTo("//evil.test")).toBe("/dashboard");
    expect(safeReturnTo("//own.invalid/path")).toBe("/dashboard");
    expect(safeReturnTo("/\\evil.test")).toBe("/dashboard");
    for (const bad of ["/\t/evil.test", "/\n/evil.test", "/\r/evil.test", "/\t\\evil.test", "/a\\b"]) {
      expect(safeReturnTo(bad)).toBe("/dashboard");
    }
    expect(safeReturnTo(null)).toBe("/dashboard");
  });

  it("signs and verifies cookie payloads", async () => {
    const sealed = await seal({ state: "s1", verifier: "v1" });
    expect(await unseal(sealed)).toEqual({ state: "s1", verifier: "v1" });
    const [payload] = sealed.split(".");
    expect(await unseal(`${payload}.AAAA`)).toBeNull();
    expect(await unseal(undefined)).toBeNull();
    expect(await unseal("garbage")).toBeNull();
  });

  it("builds an RFC 7636 S256 challenge", async () => {
    // RFC 7636 appendix B test vector
    expect(await pkceChallenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk")).toBe(
      "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
    );
    expect(randomToken()).toMatch(/^[\w-]{43}$/);
  });

  it("calls the issuer's endpoints on the in-cluster origin, and nothing else", () => {
    expect(serverUrl("http://localhost:8080/oauth/token?x=1")).toBe("http://core:8080/oauth/token?x=1");
    expect(serverUrl("https://other.test/a")).toBe("https://other.test/a");
  });

  it("trusts only a discovery document that names the configured issuer", () => {
    const document = { issuer: "http://localhost:8080/", authorization_endpoint: "a", token_endpoint: "t" };
    expect(trusted(document, "http://localhost:8080")).toBe(document);
    expect(() => trusted({ ...document, issuer: "http://core:8080" }, "http://localhost:8080")).toThrow(
      "another issuer",
    );
  });
});
