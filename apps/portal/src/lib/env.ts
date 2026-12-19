import "server-only";
import { z } from "zod";

/** Server-side configuration, validated once. Values come from the Helm ConfigMap / ExternalSecret. */
const schema = z.object({
  API_INTERNAL_URL: z.url().default("http://localhost:8000"),
  /** Public address of the portal including its base path, e.g. https://pazira.resana.ai/welcome */
  APP_URL: z.url().default("http://localhost:3002/welcome"),
  /** Resana Core's issuer as it names itself (`iss`); the browser signs in there. */
  OIDC_ISSUER: z.url().default("http://localhost:8080"),
  /** Where this server reaches Core when the issuer's address is not reachable from here (Core's
   * CORE_INTERNAL_URL, as in local compose); discovery and the token exchange go there. */
  OIDC_INTERNAL_URL: z.url().optional(),
  OIDC_CLIENT_ID: z.string().default("pazira-portal"),
  OIDC_CLIENT_SECRET: z.string().optional(),
  OIDC_SCOPES: z.string().default("openid profile pazira.portal:read pazira.portal:write"),
  SESSION_SECRET: z.string().min(32).default("dev-only-session-secret-change-me-000000"),
});

export type Env = z.infer<typeof schema>;

let cached: Env | undefined;

export function env(): Env {
  cached ??= schema.parse(process.env);
  return cached;
}

/** An absolute URL inside the portal (APP_URL already carries the base path). */
export function appUrl(path: string): string {
  return `${env().APP_URL.replace(/\/$/, "")}${path.startsWith("/") ? path : `/${path}`}`;
}
