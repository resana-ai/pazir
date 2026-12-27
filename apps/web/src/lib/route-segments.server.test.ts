import { expect, it } from "vitest";

import { validPagePath, validSegments } from "@/lib/route-segments";

it("keeps allowed page and API segments intact", () => {
  expect(validSegments(["v1", "jobs", "job_a-b.c", "stage:2"])).toBe(true);
  expect(validSegments(["people", "مینا رضایی"])).toBe(true);
  for (const path of ["/", "/fa/jobs/", "/templates/offer-v2.pdf", "/en/notes/" + encodeURIComponent("نام همکار")]) {
    expect(validPagePath(path)).toBe(true);
  }
});

it("rejects empty, ambiguous and split path components before dispatch", () => {
  expect(validSegments([])).toBe(false);
  for (const part of ["", ".", "..", "a/b", "a\\b", "a?b", "a#b", "a%2Fb", "a\nb", "a\u007fb", " a"]) {
    expect(validSegments(["jobs", part])).toBe(false);
    expect(validPagePath("/fa/jobs/" + encodeURIComponent(part) + "/view")).toBe(false);
  }
  for (const path of ["", "//jobs", "jobs", "/fa/jobs/%", "/fa/jobs/%AD", "/jobs/a//b"]) {
    expect(validPagePath(path)).toBe(false);
  }
});
