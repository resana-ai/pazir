import { type NextRequest, NextResponse } from "next/server";
import { BASE_PATH, IDLE_SECONDS, OIDC_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { appUrl, env } from "@/lib/env";
import { discover, safeReturnTo, serverUrl, signInFailed, unseal } from "@/lib/oidc";

interface Pending {
  state: string;
  verifier: string;
  returnTo: string;
}

export async function GET(request: NextRequest) {
  const { APP_URL, OIDC_CLIENT_ID, OIDC_CLIENT_SECRET } = env();
  const pending = await unseal<Pending>(request.cookies.get(OIDC_COOKIE)?.value);
  const code = request.nextUrl.searchParams.get("code");
  if (!pending || !code || request.nextUrl.searchParams.get("state") !== pending.state) {
    return NextResponse.redirect(signInFailed(pending?.returnTo));
  }

  const found = await discover().catch(() => undefined);
  if (!found) return NextResponse.redirect(signInFailed(pending.returnTo));
  const body = new URLSearchParams({
    grant_type: "authorization_code",
    code,
    redirect_uri: appUrl("/api/auth/callback"),
    client_id: OIDC_CLIENT_ID,
    code_verifier: pending.verifier,
  });
  if (OIDC_CLIENT_SECRET) body.set("client_secret", OIDC_CLIENT_SECRET);
  const tokenResponse = await fetch(serverUrl(found.token_endpoint), { method: "POST", body, cache: "no-store" }).catch(
    () => undefined,
  );
  if (!tokenResponse?.ok) return NextResponse.redirect(signInFailed(pending.returnTo));
  const tokens = (await tokenResponse.json()) as { access_token: string; expires_in?: number };

  const response = NextResponse.redirect(appUrl(safeReturnTo(pending.returnTo)));
  response.cookies.set(SESSION_COOKIE, tokens.access_token, {
    httpOnly: true,
    secure: APP_URL.startsWith("https://"),
    sameSite: "lax",
    path: BASE_PATH,
    maxAge: Math.min(tokens.expires_in ?? IDLE_SECONDS, IDLE_SECONDS),
  });
  response.cookies.delete({ name: OIDC_COOKIE, path: `${BASE_PATH}/api/auth` });
  return response;
}
