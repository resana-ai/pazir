"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { useEffect, useState, useSyncExternalStore } from "react";
import { Button } from "./button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "./dropdown-menu";
import { THEME_COOKIE } from "./theme-script";
import { useUI } from "./provider";

export type ThemePreference = "light" | "dark" | "system";

export { THEME_COOKIE };

function apply(pref: ThemePreference) {
  const dark = pref === "dark" || (pref === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document.cookie = `${THEME_COOKIE}=${pref}; path=/; max-age=31536000; samesite=lax`;
}

/** Light / dark / system menu. Remembers the choice in a cookie so the server renders it next time. */
export function ThemeToggle({ initial }: { initial?: ThemePreference }) {
  const { t } = useUI();
  const saved = useSyncExternalStore(
    () => () => {},
    () => document.cookie.split("; ").find((item) => item.startsWith(THEME_COOKIE + "="))?.split("=")[1],
    () => undefined,
  );
  const [choice, setPref] = useState<ThemePreference | undefined>(initial);
  const pref = choice ?? (saved === "system" || saved === "light" ? saved : "dark");

  useEffect(() => {
    if (pref !== "system") return;
    const media = matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => apply("system");
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, [pref]);

  const Icon = pref === "dark" ? Moon : pref === "light" ? Sun : Monitor;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={t("theme")}>
          <Icon />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent
        onCloseAutoFocus={(event) => {
          // The exit animation can outlast the next tap. Keep the newly focused control.
          const menu = event.target;
          if (!(menu instanceof HTMLElement)) return;
          const { activeElement, body, documentElement } = menu.ownerDocument;
          if (activeElement && activeElement !== body && activeElement !== documentElement && !menu.contains(activeElement)) {
            event.preventDefault();
          }
        }}
      >
        <DropdownMenuRadioGroup
          value={pref}
          onValueChange={(value) => {
            const next = value as ThemePreference;
            setPref(next);
            apply(next);
          }}
        >
          <DropdownMenuRadioItem value="light">
            <Sun /> {t("themeLight")}
          </DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="dark">
            <Moon /> {t("themeDark")}
          </DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="system">
            <Monitor /> {t("themeSystem")}
          </DropdownMenuRadioItem>
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
