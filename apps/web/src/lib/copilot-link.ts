/** Only use an operator-configured Core endpoint. No query, credentials or stale fragment. */
export function copilotEndpoint(raw?: string | null): string | null {
  if (!raw) return null;
  try {
    const endpoint = new URL(raw);
    const local = /^(localhost|127\.0\.0\.1|\[::1\]|[a-z0-9-]+\.localhost)$/i.test(endpoint.hostname);
    if (endpoint.protocol !== "https:" && !(local && endpoint.protocol === "http:")) return null;
    if (endpoint.username || endpoint.password || endpoint.search || endpoint.hash) return null;
    return /^\/copilot\/?$/.test(endpoint.pathname) ? endpoint.origin + "/copilot" : null;
  } catch {
    return null;
  }
}

const playbooks = ["onboarding_preview", "first_week"] as const;
export type Playbook = (typeof playbooks)[number];

export function reviewHref(
  endpoint: string | null,
  org: string | null | undefined,
  locale: string,
  book: Playbook,
  templateId?: string,
): string | null {
  const base = copilotEndpoint(endpoint);
  if (!base || !org || !/^org_[A-Za-z0-9_-]{3,60}$/.test(org) || !playbooks.includes(book)) return null;
  const url = new URL(base);
  url.search = new URLSearchParams({ org, lang: locale === "fa" ? "fa" : "en", playbook: book }).toString();
  if (book === "onboarding_preview" && templateId && /^otpl_[A-Za-z0-9_-]{1,60}$/.test(templateId)) {
    url.hash = new URLSearchParams({ onboarding_template_id: templateId }).toString();
  }
  return url.toString();
}

/** The assistant itself, in the person's organisation. No page data goes into the link. */
export function assistantHref(endpoint: string | null, org: string | null | undefined, locale: string): string | null {
  const base = copilotEndpoint(endpoint);
  if (!base || !org || !/^org_[A-Za-z0-9_-]{3,60}$/.test(org)) return null;
  return `${base}?${new URLSearchParams({ org, lang: locale === "fa" ? "fa" : "en" })}`;
}

export function assistantWorkspace(base: string | null, org: string | null | undefined, lang: "en" | "fa") {
  const endpoint = copilotEndpoint(base ?? undefined);
  if (!endpoint || !org || !/^org_[A-Za-z0-9_-]{3,60}$/.test(org)) return null;
  const url = new URL(endpoint);
  url.search = new URLSearchParams({ org, lang, playbook: "first_week", guidance: "actions" }).toString();
  return url.href;
}
