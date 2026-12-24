const VARIABLE = /\{\{[^{}]+\}\}|\{[a-z][a-z0-9_.]*\}/g;

export function lostVariables(before: string, after: string): string[] {
  return [...new Set(before.match(VARIABLE) ?? [])].filter((name) => !after.includes(name));
}
