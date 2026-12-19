import type { MetadataRoute } from "next";

/** Installable on the phone: the portal opens like an app from the home screen. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "پذیرا — پرتال نیروی جدید",
    short_name: "پذیرا",
    start_url: "/welcome",
    scope: "/welcome",
    display: "standalone",
    background_color: "#ffffff",
    theme_color: "#090909",
    dir: "rtl",
    lang: "fa",
    icons: [
      { src: "/welcome/icon.svg", type: "image/svg+xml", sizes: "any" },
      { src: "/welcome/icon-512.png", type: "image/png", sizes: "512x512" },
    ],
  };
}
