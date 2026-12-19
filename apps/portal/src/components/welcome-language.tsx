"use client";

import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { usePathname } from "@/i18n/navigation";
import { BASE_PATH } from "@/lib/constants";

/** Keep invitation codes inside this portal when the new hire changes language. */
export function WelcomeLanguage() {
  const path = usePathname();
  if (!/^\/(?:signed-out|[\w-]{8,128})$/.test(path)) return null;
  return (
    <LocaleSwitcher
      options={[
        { locale: "fa", href: BASE_PATH + path },
        { locale: "en", href: BASE_PATH + "/en" + path },
      ]}
    />
  );
}
