import "@resana/ui/fonts.css";
import "@/styles/globals.css";
import { UIProvider } from "@resana/ui/provider";
import { themeScript } from "@resana/ui/theme-script";
import { Toaster } from "@resana/ui/toast";
import type { Metadata, Viewport } from "next";
import { notFound } from "next/navigation";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { routing } from "@/i18n/routing";
import { BASE_PATH, PRODUCT } from "@/lib/constants";

export function generateStaticParams() {
  return routing.locales.map((locale) => ({ locale }));
}

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "meta" });
  return {
    title: { default: t("title"), template: `%s · ${t("name")}` },
    description: t("description"),
    applicationName: t("name"),
    icons: { icon: `${BASE_PATH}/icon.svg`, apple: `${BASE_PATH}/apple-touch-icon.png` },
    manifest: `${BASE_PATH}/manifest.webmanifest`,
    robots: { index: false, follow: false }, // personal pages; never indexed
    appleWebApp: { capable: true, title: t("name") },
  };
}

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#090909" },
  ],
};

export default async function LocaleLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  return (
    <html
      data-theme="dark"
      lang={locale}
      dir={locale === "fa" ? "rtl" : "ltr"}
      data-product={PRODUCT}
      suppressHydrationWarning
    >
      <head>
        {locale === "fa" && (
          <link
            rel="preload"
            as="font"
            type="font/woff2"
            href={BASE_PATH + "/fonts/Estedad.woff2"}
            crossOrigin="anonymous"
          />
        )}
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-dvh bg-bg font-sans text-fg antialiased">
        <NextIntlClientProvider>
          <UIProvider locale={locale}>
            {children}
            <Toaster />
          </UIProvider>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
