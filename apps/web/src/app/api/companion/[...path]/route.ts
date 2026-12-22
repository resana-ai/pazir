import { validSegments } from "@/lib/route-segments";
import { cookies } from "next/headers";
import type { NextRequest } from "next/server";
import { coreBase } from "@/components/company-theme";
import { ORG_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { legacyCore } from "@/lib/legacy-core";
import { getMe } from "@/lib/session";

/**
 * `/api/companion/*` → Resana Core, for Settings → Browser companion: start a pairing, list and
 * unpair the company's browsers, read their status. Nothing else passes, and every call carries the
 * signed-in person's own token and organisation, so Core decides what they may see and change.
 */
type Method = "GET" | "POST" | "DELETE";

const ROUTES: { method: Method; pattern: RegExp; target: (match: RegExpMatchArray) => string }[] = [
  { method: "POST", pattern: /^pairings$/, target: () => "/platform/v1/companion/pairings" },
  { method: "GET", pattern: /^devices$/, target: () => "/platform/v1/companion/devices" },
  {
    method: "DELETE",
    pattern: /^devices\/(cdv_[0-9A-Z]{26})$/,
    target: (match) => `/platform/v1/companion/devices/${match[1]}`,
  },
  { method: "GET", pattern: /^status$/, target: () => "/platform/v1/companion/status" },
];

function problem(status: number, title: string): Response {
  return new Response(JSON.stringify({ type: "about:blank", title, status }), {
    status,
    headers: { "Content-Type": "application/problem+json", "Cache-Control": "no-store" },
  });
}

/** A browser sends Origin with every POST and DELETE; it must be this site's own. */
function sameOrigin(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return request.headers.get("sec-fetch-site") === "same-origin";
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

async function handle(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const base = coreBase();
  if (!legacyCore() || !base) return problem(404, "Not found");
  const { path } = await params;
  if (!validSegments(path)) return problem(404, "Not found");
  const joined = path.join("/");
  let match: RegExpMatchArray | null = null;
  const route = ROUTES.find((candidate) => {
    if (candidate.method !== request.method) return false;
    match = joined.match(candidate.pattern);
    return match !== null;
  });
  if (!route || !match) return problem(404, "Not found");
  if (request.method !== "GET" && !sameOrigin(request)) return problem(403, "Cross-site request refused");
  const jar = await cookies();
  const token = jar.get(SESSION_COOKIE)?.value;
  if (!token) return problem(401, "Sign in first");
  const headers: Record<string, string> = { Authorization: `Bearer ${token}`, Accept: "application/json" };
  const org = jar.get(ORG_COOKIE)?.value ?? (await getMe())?.org_id;
  if (org) headers["X-Resana-Org"] = org;
  if (request.method === "POST") headers["Content-Type"] = "application/json";
  try {
    const upstream = await fetch(`${base}${route.target(match)}`, {
      method: request.method,
      headers,
      ...(request.method === "POST" ? { body: "{}" } : {}),
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
    if (upstream.status === 204) return new Response(null, { status: 204, headers: { "Cache-Control": "no-store" } });
    return new Response(await upstream.text(), {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("content-type") ?? "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return problem(504, "Resana Core did not answer in time");
  }
}

export { handle as DELETE, handle as GET, handle as POST };
