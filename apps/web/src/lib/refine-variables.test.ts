import { expect, test } from "vitest";
import { lostVariables } from "@/lib/refine-variables";

test("a refined template must keep every variable of the original", () => {
  expect(lostVariables("Hi {{name}}, see {{ portal.url }}", "Hello {{name}}")).toEqual(["{{ portal.url }}"]);
  expect(lostVariables("Hi {name}", "Dear {name}")).toEqual([]);
  expect(lostVariables("No variables", "Still none")).toEqual([]);
});
