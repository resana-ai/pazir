/** Core's page where a person chooses, once for every product, what also reaches their e-mail, chats and phone. */
export function noticesUrl(): string | null {
  const core = (process.env.RESANA_CORE_PUBLIC_URL || process.env.OIDC_ISSUER || "").replace(/\/+$/, "");
  return core ? `${core}/account/notifications` : null;
}
