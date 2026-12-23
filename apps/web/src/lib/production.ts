const SECRETS: Record<string, number> = { SESSION_SECRET: 32 };

/**
 * Stops a production server whose secret is missing, short or a development value. A build is left
 * alone, and so is a local address unless ENVIRONMENT=production says that this is the real thing.
 */
export function checkProduction(env: Record<string, string | undefined> = process.env): void {
  if (env.NEXT_PHASE === "phase-production-build") return;
  const address = env.APP_URL ?? "";
  const url = URL.canParse(address) ? new URL(address) : null;
  const declared = env.ENVIRONMENT === "production";
  const local = !url || ["localhost", "127.0.0.1"].includes(url.hostname);
  if (!declared && (env.NODE_ENV !== "production" || local)) return;
  const wrong = Object.entries(SECRETS)
    .filter(([name, length]) => {
      const value = env[name]?.trim() ?? "";
      return value.length < length || /(^|[-_])dev([-_]|$)|change-?me/i.test(value);
    })
    .map(([name, length]) => `${name} must be a secret of its own, ${length} characters or longer`);
  if (declared && (local || url?.protocol !== "https:")) wrong.push("APP_URL must be the public https address");
  if (wrong.length) throw new Error(`The server does not start: ${wrong.join("; ")}`);
}
