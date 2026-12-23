import "server-only";
import { copilotEndpoint } from "./copilot-link";

/**
 * Core's copilot address on the Resana Hire Stack, or null when the product runs on its own.
 * Read at request time, never baked into the build; anything that is not http(s) is ignored.
 */
export function copilotUrl(): string | null {
  return copilotEndpoint(process.env.RESANA_COPILOT_URL);
}

/** Ordered playbooks work independently of the optional inline briefing and chat services. */
export function workflowsUrl(): string | null {
  return copilotEndpoint(process.env.RESANA_WORKFLOWS_URL ?? process.env.RESANA_COPILOT_URL);
}

/**
 * Core's assistant as a link. With this address set, the dashboard opens the assistant in Core and
 * never asks for the inline briefing, which only the previous Core served.
 */
export function hireCopilotUrl(): string | null {
  return copilotEndpoint(process.env.RESANA_HIRE_COPILOT_URL);
}
