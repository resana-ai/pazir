import { expect, it } from "vitest";
import { assistantWorkspace } from "@/lib/copilot-link";

const base = "https://core.example.test/copilot";
const organization = "org_0123456789AB";
const href = base + "?org=org_0123456789AB&lang=fa&playbook=first_week&guidance=actions";

it("links only to the configured assistant with a scoped handoff", () => {
  expect(assistantWorkspace(base, organization, "fa")).toBe(href);
  expect(assistantWorkspace(base, null, "en")).toBeNull();
  expect(assistantWorkspace(base, "org_bad/name", "fa")).toBeNull();
  expect(assistantWorkspace(base + "?goal=private", organization, "en")).toBeNull();
  expect(assistantWorkspace("http://external.example.test/copilot", organization, "fa")).toBeNull();
});
