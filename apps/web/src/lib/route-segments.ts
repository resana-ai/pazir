export function validSegments(parts: readonly string[]): boolean {
  return (
    parts.length > 0 &&
    parts.every((part) => {
      if (!part || part.trim() !== part || part === "." || part === "..") return false;
      if (/[\\/%?#]/u.test(part)) return false;
      for (const char of part) {
        const code = char.charCodeAt(0);
        if (code < 32 || (code >= 127 && code <= 159)) return false;
      }
      return true;
    })
  );
}

export function validPagePath(pathname: string): boolean {
  if (pathname === "/") return true;
  if (!pathname.startsWith("/") || pathname.startsWith("//")) return false;
  try {
    return validSegments(pathname.slice(1).replace(/\/$/, "").split("/").map(decodeURIComponent));
  } catch {
    return false;
  }
}
