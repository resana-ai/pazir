import { ProductIcon } from "@resana/ui/product-icon";
import { type ReactNode, Suspense } from "react";
import { WelcomeLanguage } from "@/components/welcome-language";
import { BRAND_ID } from "@/lib/constants";

/** The two public entry pages need neither the dashboard navigation nor its client-side panels. */
export function WelcomeShell({ children }: { children: ReactNode }) {
  return (
    <div className="relative flex min-h-dvh flex-col overflow-x-clip">
      <header className="mx-auto flex w-full max-w-md items-center justify-between gap-3 px-4 pt-6 pb-2">
        <ProductIcon product={BRAND_ID} size={48} />
        <Suspense fallback={null}>
          <WelcomeLanguage />
        </Suspense>
      </header>
      <main id="main" className="mx-auto w-full max-w-md flex-1 px-4 py-4">
        {children}
      </main>
    </div>
  );
}
