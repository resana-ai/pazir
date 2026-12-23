import type { KeyboardEvent } from "react";

/** Keep native disclosure and Tab behavior while supporting long link lists. */
export function navigateResources(event: KeyboardEvent<HTMLDetailsElement>) {
  if (event.altKey || event.metaKey || event.ctrlKey || event.nativeEvent.isComposing) return;
  const panel = event.currentTarget;
  const key = event.key;
  if (key === "Escape" && panel.open) {
    event.preventDefault();
    panel.open = false;
    panel.querySelector("summary")?.focus();
    return;
  }
  const edge = key === "Home" || key === "End";
  if (edge && (!panel.open || event.target instanceof HTMLInputElement)) return;
  if (!edge && key !== "ArrowUp" && key !== "ArrowDown") return;
  const links = [...panel.querySelectorAll<HTMLElement>("input[type=search], a[href]")];
  if (!links.length) return;
  event.preventDefault();
  panel.open = true;
  const index = links.findIndex((node) => node === event.target);
  const last = links.length - 1;
  const next =
    key === "Home"
      ? 0
      : key === "End"
        ? last
        : key === "ArrowUp"
          ? index <= 0
            ? last
            : index - 1
          : (index + 1) % links.length;
  links[next]?.focus();
}
