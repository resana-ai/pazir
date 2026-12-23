import type { ReactNode } from "react";
import { Link } from "@/i18n/navigation";

/** PageHeader breadcrumbs as locale-aware links, so `/en/…` pages lead back to `/en/…`. */
export function crumbLink(crumb: { href: string }, children: ReactNode) {
  return (
    <Link href={crumb.href} className="rounded-sm hover:text-fg">
      {children}
    </Link>
  );
}
