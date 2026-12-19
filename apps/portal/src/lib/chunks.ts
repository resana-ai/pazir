/** The pieces of a resumable upload still to send, given what the API already has. */
export function missingChunks(total: number, received: readonly number[]): number[] {
  const have = new Set(received);
  return Array.from({ length: total }, (_, index) => index).filter((index) => !have.has(index));
}

export const MAX_BYTES = 10 * 1024 * 1024;
export const TYPES = ["application/pdf", "image/jpeg", "image/png"] as const;
export const ACCEPT = TYPES.join(",");

/** Why a file cannot be sent, before anything leaves the phone. */
export function rejectFile(file: { size: number; type: string }): "size" | "type" | null {
  if (file.size > MAX_BYTES) return "size";
  if (!(TYPES as readonly string[]).includes(file.type)) return "type";
  return null;
}
