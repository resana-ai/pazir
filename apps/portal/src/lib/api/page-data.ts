type ReadResult<T> = { response: Response; data?: T };

/** Only offers and contracts may legitimately be absent. Other failures belong on the retry screen. */
export function pageData<T>(result: ReadResult<T>): NonNullable<T>;
export function pageData<T>(result: ReadResult<T>, mode: "optional"): NonNullable<T> | null;
export function pageData<T>({ response, data }: ReadResult<T>, mode?: "optional"): NonNullable<T> | null {
  if (mode === "optional" && response.status === 404) return null;
  if (!response.ok || data == null) throw new Error("Portal data unavailable");
  return data;
}
