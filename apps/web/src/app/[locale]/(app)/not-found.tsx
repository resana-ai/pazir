import { Button } from "@resana/ui/button";
import { EmptyState } from "@resana/ui/empty-state";
import { Undo2 } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { Link } from "@/i18n/navigation";
import { BRAND_ID } from "@/lib/constants";

/** An unknown page inside the console keeps the menu around it, so the way back is one click. */
export default async function NotFound() {
  const t = await getTranslations("errors");
  return (
    <div className="grid min-h-[60dvh] place-items-center">
      <EmptyState
        heading="h1"
        art="search"
        product={BRAND_ID}
        title={t("notFoundTitle")}
        description={t("notFoundBody")}
        actions={
          <Button asChild variant="outline">
            <Link href="/dashboard">
              <Undo2 aria-hidden />
              {t("home")}
            </Link>
          </Button>
        }
      />
    </div>
  );
}
