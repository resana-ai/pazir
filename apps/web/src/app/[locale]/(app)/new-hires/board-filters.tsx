"use client";

import { type ReactNode, useEffect, useRef } from "react";

/** Restoring a cached route also restores its edited, uncontrolled inputs.
 * Restore the committed server defaults on activation and after removing a filter. */
export function BoardFilters({ selection, children }: { selection: string; children: ReactNode }) {
  const ref = useRef<HTMLFormElement>(null);
  useEffect(() => {
    ref.current?.reset();
  }, [selection]);
  return (
    <form ref={ref} key={selection} className="mb-5 flex flex-wrap items-end gap-3" role="search">
      {children}
    </form>
  );
}
