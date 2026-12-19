import { type NextRequest, NextResponse } from "next/server";
import { BASE_PATH, OIDC_COOKIE } from "@/lib/constants";
import { appUrl, env } from "@/lib/env";
import { discover, pkceChallenge, randomToken, safeReturnTo, seal, signInFailed, signInLocale } from "@/lib/oidc";

/** Sign in with Resana on the new hire's own mobile (Authorization Code + PKCE, run on the server). */
export async function GET(request: NextRequest) {
  const { APP_URL, OIDC_CLIENT_ID, OIDC_SCOPES } = env();
  const state = randomToken();
  const verifier = randomToken(48);
  const returnTo = safeReturnTo(request.nextUrl.searchParams.get("returnTo"));
  const found = await discover().catch(() => undefined);
  if (!found) return NextResponse.redirect(signInFailed(returnTo)); // Core does not answer

  const authorize = new URL(found.authorization_endpoint);
  authorize.search = new URLSearchParams({
    response_type: "code",
    client_id: OIDC_CLIENT_ID,
    redirect_uri: appUrl("/api/auth/callback"),
    scope: OIDC_SCOPES,
    ui_locales: signInLocale(returnTo),
    state,
    code_challenge: await pkceChallenge(verifier),
    code_challenge_method: "S256",
    // the portal asks for the code on the mobile HR registered (product doc §4 pazira-portal)
    prompt: "login",
  }).toString();

  const response = NextResponse.redirect(authorize);
  response.headers.set("Referrer-Policy", "no-referrer");
  response.cookies.set(OIDC_COOKIE, await seal({ state, verifier, returnTo }), {
    httpOnly: true,
    secure: APP_URL.startsWith("https://"),
    sameSite: "lax",
    path: `${BASE_PATH}/api/auth`,
    maxAge: 600,
  });
  return response;
}
