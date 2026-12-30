"use client";

import { cn } from "@resana/ui/cn";
import type { ComponentProps } from "react";
import { Link, usePathname } from "@/i18n/navigation";

/** Section links of a record (each tab is its own URL, so it can be shared and reloaded). */
export function TabNav({ label, tabs }: { label: string; tabs: { href: string; label: string }[] }) {
  const pathname = usePathname();
  return (
    <nav aria-label={label} className="-mx-1 mb-6 overflow-x-auto border-b border-line">
      <ul className="flex flex-wrap gap-1 px-1">
        {tabs.map((tab, index) => {
          const active = index === 0 ? pathname === tab.href : pathname.startsWith(tab.href);
          return (
            <li key={tab.href}>
              <Link
                href={tab.href as ComponentProps<typeof Link>["href"]}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative inline-flex h-11 items-center px-3 text-sm font-medium transition-colors max-sm:px-2",
                  active
                    ? "text-product-fg after:absolute after:inset-x-2 after:bottom-0 after:h-0.5 after:rounded-full after:bg-product"
                    : "text-muted hover:text-fg",
                )}
              >
                {tab.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
