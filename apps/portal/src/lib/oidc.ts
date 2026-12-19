import "server-only";
import { appUrl, env } from "./env";

/** "Sign in with Resana": OIDC Authorization Code + PKCE, run entirely on the server (BFF). */

interface Discovery {
  issuer: string;
  authorization_endpoint: string;
  token_endpoint: string;
  end_session_endpoint?: string;
}

let discovery: Promise<Discovery> | undefined;

const trimmed = (url: string) => url.replace(/\/+$/, "");

export function discover(): Promise<Discovery> {
  const { OIDC_ISSUER, OIDC_INTERNAL_URL } = env();
  discovery ??= fetch(`${trimmed(OIDC_INTERNAL_URL ?? OIDC_ISSUER)}/.well-known/openid-configuration`, {
    cache: "no-store",
    signal: AbortSignal.timeout(10_000),
  })
    .then(async (response) => {
      if (!response.ok) throw new Error(`OIDC discovery failed: ${response.status}`);
      return trusted((await response.json()) as Discovery, OIDC_ISSUER);
    })
    .catch((error: unknown) => {
      discovery = undefined; // a failed answer is not kept: the next person asks Core again
      throw error;
    });
  return discovery;
}

/**
 * The discovery document, if it names the issuer we trust (`OIDC_ISSUER`), wherever this server
 * fetched it from; tokens are then checked against that issuer.
 */
export function trusted(found: Discovery, issuer: string): Discovery {
  if (trimmed(found.issuer ?? "") !== trimmed(issuer)) {
    throw new Error(`OIDC discovery names another issuer: ${found.issuer}`);
  }
  return found;
}

/**
 * An issuer endpoint this server calls itself (the token endpoint), on the in-cluster origin when
 * OIDC_INTERNAL_URL is set: Core's discovery names its public address.
 */
export function serverUrl(url: string): string {
  const { OIDC_ISSUER, OIDC_INTERNAL_URL } = env();
  if (!OIDC_INTERNAL_URL) return url;
  const target = new URL(url);
  if (target.origin !== new URL(OIDC_ISSUER).origin) return url;
  return `${new URL(OIDC_INTERNAL_URL).origin}${target.pathname}${target.search}`;
}

const encoder = new TextEncoder();

function base64url(bytes: Uint8Array): string {
  return Buffer.from(bytes).toString("base64url");
}

export function randomToken(bytes = 32): string {
  return base64url(crypto.getRandomValues(new Uint8Array(bytes)));
}

export async function pkceChallenge(verifier: string): Promise<string> {
  return base64url(new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(verifier))));
}

async function hmacKey(): Promise<CryptoKey> {
  return crypto.subtle.importKey(
    "raw",
    encoder.encode(env().SESSION_SECRET),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign", "verify"],
  );
}

/** Signs a small JSON value for a cookie: `<payload>.<signature>` (both base64url). */
export async function seal(value: unknown): Promise<string> {
  const payload = base64url(encoder.encode(JSON.stringify(value)));
  const signature = new Uint8Array(await crypto.subtle.sign("HMAC", await hmacKey(), encoder.encode(payload)));
  return `${payload}.${base64url(signature)}`;
}

export async function unseal<T>(sealed: string | undefined): Promise<T | null> {
  if (!sealed) return null;
  const [payload, signature] = sealed.split(".");
  if (!payload || !signature) return null;
  const ok = await crypto.subtle.verify(
    "HMAC",
    await hmacKey(),
    Buffer.from(signature, "base64url"),
    encoder.encode(payload),
  );
  return ok ? (JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as T) : null;
}

/** Only same-origin relative paths may be used as post-login destinations (no open redirects). */
export function safeReturnTo(value: string | null | undefined): string {
  // The URL parser drops tabs and newlines and reads a backslash as "/", so it decides what stays on this site.
  const own = "http://own.invalid";
  if (
    typeof value !== "string" ||
    !value.startsWith("/") ||
    value.startsWith("//") ||
    /[\\\t\r\n]/.test(value) ||
    !URL.canParse(value, own) ||
    new URL(value, own).origin !== own
  ) {
    return "/";
  }
  return value;
}

/** A local page determines the requested UI language. Never send its address to Core. */
export function signInLocale(returnTo: string): "fa" | "en" {
  return /^\/en(?:[/?#]|$)/.test(returnTo) ? "en" : "fa";
}

/** Where somebody lands when signing in did not work: the signed-out page of their language, which says so. */
export function signInFailed(returnTo = "/"): string {
  return appUrl(`${signInLocale(returnTo) === "en" ? "/en" : ""}/signed-out?auth=failed`);
}
