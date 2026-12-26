import { fireEvent, screen, waitFor } from "@testing-library/react";
import { expect, it } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { canCopyTemplate } from "@/lib/template-access";
import type { Me } from "@/lib/session";
import { renderEn, renderFa } from "@/test-utils";
import { CopyTemplate } from "./copy-template";

const owner = {
  id: "usr_owner",
  org_id: "org_qa",
  relations: ["owner"],
  scopes: ["pazira.templates:write"],
  is_agent: false,
} satisfies Pick<Me, "id" | "org_id" | "relations" | "scopes" | "is_agent">;

it("only offers a human editor a copy in the same organization", () => {
  expect(canCopyTemplate(owner, "org_qa", "usr_owner")).toBe(true);
  for (const role of ["pazira_people_ops", "pazira_legal_reviewer"]) {
    expect(canCopyTemplate({ ...owner, relations: [role] }, "org_qa", "usr_owner")).toBe(true);
  }
  for (const workspace of ["org_other", ""]) expect(canCopyTemplate(owner, workspace, "usr_owner")).toBe(false);
  expect(canCopyTemplate(owner, "org_qa", "usr_other")).toBe(false);
  for (const overrides of [{ is_agent: true }, { relations: ["member"] }, { scopes: [] }, { org_id: null }]) {
    expect(canCopyTemplate({ ...owner, ...overrides }, "org_qa", "usr_owner")).toBe(false);
  }
});

it("waits for an explicit request, preserves the key after interruption and offers a draft link once", async () => {
  const receipts: string[] = [];
  renderEn(
    <CopyTemplate
      action={async (_, form) => {
        receipts.push(String(form.get("idempotency_key")));
        return receipts.length === 1
          ? { ok: false, code: "unconfirmed" }
          : { ok: true, data: { id: "tpl_one", version: "tv_one" } };
      }}
    />,
  );
  const button = screen.getByRole("button", { name: en.templates.copy.create });
  expect(receipts).toHaveLength(0);
  fireEvent.click(button);
  expect(await screen.findByRole("alert")).toHaveTextContent(en.templates.copy.retry);
  fireEvent.click(button);
  const link = await screen.findByRole("link", { name: en.templates.copy.open });
  expect(link).toHaveAttribute("href", "/en/templates/tpl_one/versions/tv_one");
  expect(receipts).toHaveLength(2);
  expect(receipts[1]).toBe(receipts[0]);
  expect(receipts[0]).toMatch(/^[a-f0-9-]{36}$/);
  await waitFor(() => expect(button).not.toBeInTheDocument());
});

it("explains a plan refusal in Persian without claiming success or revealing provider text", async () => {
  renderFa(<CopyTemplate action={async () => ({ ok: false, code: "plan-limit-reached", message: "private body" })} />);
  fireEvent.click(screen.getByRole("button", { name: fa.templates.copy.create }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent(fa.templates.copy.limit);
  expect(alert).not.toHaveTextContent("private body");
  expect(screen.queryByRole("link")).toBeNull();
});
