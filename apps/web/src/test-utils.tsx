import { dismissToast, Toaster, toast } from "@resana/ui/toast";
import { render, waitFor } from "@testing-library/react";
import { AppRouterContext, type AppRouterInstance } from "next/dist/shared/lib/app-router-context.shared-runtime";
import { PathnameContext } from "next/dist/shared/lib/hooks-client-context.shared-runtime";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { expect } from "vitest";
import en from "@/i18n/messages/en.json";
import messages from "@/i18n/messages/fa.json";

/** Where a component sent the person (`push`) and how often it asked for fresh data (`refresh`). */
export interface Visits {
  router: AppRouterInstance;
  pushed: string[];
  refreshed: number;
}

/** A router for Next's own context that writes down what the component asked of it. */
export function visits(): Visits {
  const seen: Visits = {
    pushed: [],
    refreshed: 0,
    router: {
      back: () => {},
      forward: () => {},
      prefetch: () => {},
      push: (href) => void seen.pushed.push(href),
      replace: (href) => void seen.pushed.push(href),
      refresh: () => void (seen.refreshed += 1),
      bfcacheId: "test",
    },
  };
  return seen;
}

interface RenderOptions {
  router?: Visits;
  pathname?: string;
}

function renderIn(locale: "fa" | "en", ui: ReactNode, { router = visits(), pathname = "/" }: RenderOptions) {
  function Providers({ children }: { children: ReactNode }) {
    return (
      <AppRouterContext.Provider value={router.router}>
        <PathnameContext.Provider value={pathname}>
          <NextIntlClientProvider locale={locale} messages={locale === "fa" ? messages : en} timeZone="Asia/Tehran">
            <Toaster />
            {children}
          </NextIntlClientProvider>
        </PathnameContext.Provider>
      </AppRouterContext.Provider>
    );
  }
  return render(ui, { wrapper: Providers });
}

/**
 * Renders inside the Persian messages, as the default locale, with the real toaster and Next's
 * router and pathname contexts (the router writes down where it was sent). `rerender` keeps them.
 */
export function renderFa(ui: ReactNode, options: RenderOptions = {}) {
  return renderIn("fa", ui, options);
}

/** As {@link renderFa}, in English. */
export function renderEn(ui: ReactNode, options: RenderOptions = {}) {
  return renderIn("en", ui, options);
}

/**
 * A form action that writes down each form it gets and answers as told (in the app, the page
 * hands the component a server action with the ids it needs bound).
 */
export function recorder<R>(answer: (form: FormData) => R) {
  const forms: FormData[] = [];
  const action = async (_state: unknown, form: FormData): Promise<Awaited<R>> => {
    forms.push(form);
    return await answer(form);
  };
  return { action, forms };
}

/** The open toasts' text, as the person sees them. */
export function toasts(): string[] {
  return [...document.querySelectorAll('[role="region"] ol > li[data-state="open"]')].map(
    (item) => item.textContent ?? "",
  );
}

/** Waits until a toast with this text is on screen. */
export async function toasted(text: string): Promise<void> {
  await waitFor(() => expect(toasts().some((shown) => shown.includes(text))).toBe(true));
}

/** Closes every toast (the toaster's list outlives a test's render). */
export function clearToasts(): void {
  const last = toast({ title: "" });
  for (let id = 1; id <= last; id += 1) dismissToast(id);
}

export { en, messages };
