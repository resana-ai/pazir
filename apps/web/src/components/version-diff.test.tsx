import { render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { describe, expect, it } from "vitest";
import en from "@/i18n/messages/en.json";
import { changesOf, clausesOf } from "@/lib/diff";
import { messages, renderFa } from "@/test-utils";
import { VersionDiff } from "./version-diff";

const before = clausesOf([
  { id: "term", title: "مدت قرارداد", body: "از {{start_date}} به مدت یک سال." },
  { id: "old", title: "بند قدیمی", body: "حذف می‌شود." },
  { id: "pay", title: "مزد", body: "ماهانه." },
]);
const after = clausesOf([
  { id: "term", title: "مدت قرارداد", body: "از {{start_date}} به مدت دو سال." },
  { id: "pay", title: "مزد", body: "ماهانه." },
  { id: "remote", title: "دورکاری", body: "دو روز در هفته." },
]);
const changes = changesOf([
  {
    clause_id: "term",
    status: "changed",
    title: "مدت قرارداد",
    ops: [
      { op: "equal", text: "مدت قرارداد\nاز {{start_date}} به مدت " },
      { op: "delete", text: "یک" },
      { op: "insert", text: "دو" },
      { op: "equal", text: " سال." },
    ],
  },
  { clause_id: "pay", status: "unchanged", title: "مزد" },
  { clause_id: "remote", status: "added", title: "دورکاری" },
  { clause_id: "old", status: "removed", title: "بند قدیمی" },
]);

describe("version diff", () => {
  it("marks words and whole clauses, right to left, with labels for screen readers", () => {
    const { container } = renderFa(
      <VersionDiff
        changes={changes}
        before={before}
        after={after}
        language="fa"
        variables={{ added: ["remote_days"], removed: [] }}
        rules={{ added: [], removed: [], changed: ["min_wage"] }}
      />,
    );
    const d = messages.templates.diff;
    const ins = [...container.querySelectorAll("li ins")].map((node) => node.textContent);
    const del = [...container.querySelectorAll("li del")].map((node) => node.textContent);
    expect(ins).toEqual([`${d.srInsert} دو`, `${d.srInsert} دورکاری\nدو روز در هفته.`]);
    expect(del).toEqual([`${d.srDelete} یک`, `${d.srDelete} بند قدیمی\nحذف می‌شود.`]);
    for (const block of container.querySelectorAll("li [lang=fa]")) expect(block).toHaveAttribute("dir", "rtl");
    expect(screen.getByText("جای خالی جدید: remote_days")).toBeInTheDocument();
    expect(screen.getByText("قانون تغییرکرده: min_wage")).toBeInTheDocument();
    expect(screen.getByText("۱ بند بدون تغییر", { selector: "summary" })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: d.summary })).toHaveTextContent("۱ بند تغییر کرده");
  });

  it("keeps a Persian contract right to left on the English panel and says when nothing changed", () => {
    const { container } = render(
      <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
        <VersionDiff
          changes={changes.filter((c) => c.status === "unchanged")}
          before={before}
          after={after}
          language="fa"
        />
      </NextIntlClientProvider>,
    );
    expect(screen.getByText(en.templates.diff.same)).toBeInTheDocument();
    expect(container.querySelector("details ul")).toHaveAttribute("dir", "rtl");
    expect(screen.getByText("1 unchanged clause", { selector: "summary" })).toBeInTheDocument();
  });
});
