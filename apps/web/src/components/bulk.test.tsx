import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { messages, recorder, renderFa, toasted, visits } from "@/test-utils";
import { AutoRefresh } from "./auto-refresh";
import { BulkPicker, ConfirmBulk } from "./bulk-forms";

const m = messages.bulk;
const contracts = [
  { id: "ct_1", name: "مهسا یزدانی", kind: "temporary", startDate: "2026-11-12", blocked: null },
  { id: "ct_2", name: "کاوه رستمی", kind: "temporary", startDate: "2026-11-12", blocked: null },
  { id: "ct_3", name: "پریا شاکری", kind: "permanent", startDate: null, blocked: m.blocked.pdf },
];

describe("bulk contract send", () => {
  it("previews the ready contracts that are still chosen, with the chosen channels", async () => {
    const preview = recorder(() => ({ ok: true, data: { id: "bsb_1" } }));
    const router = visits();
    renderFa(<BulkPicker preview={preview.action} contracts={contracts} />, { router });
    expect(screen.getByRole("checkbox", { name: "پریا شاکری" })).toBeDisabled();
    expect(screen.getByText(m.blocked.pdf)).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "کاوه رستمی" })).not.toBeChecked();
    await userEvent.click(screen.getByRole("checkbox", { name: "مهسا یزدانی" }));
    expect(screen.getByRole("checkbox", { name: m.selectAll })).toHaveAttribute("data-state", "indeterminate");
    await userEvent.click(screen.getByRole("checkbox", { name: m.sms }));
    await userEvent.type(screen.getByRole("textbox", { name: new RegExp(m.message) }), "خوش آمدید");
    await userEvent.click(screen.getByRole("button", { name: "پیش‌نمایش ۱ قرارداد" }));
    await waitFor(() => expect(router.pushed).toEqual(["/bulk/bsb_1"]));
    const form = preview.forms[0];
    expect(form?.getAll("contract_ids")).toEqual(["ct_1"]);
    expect(form?.getAll("channels")).toEqual(["email"]);
    expect(form?.get("message")).toBe("خوش آمدید");
  });

  it("selects everything ready at once and needs at least one contract and channel", async () => {
    const preview = recorder(() => ({ ok: true }));
    renderFa(<BulkPicker preview={preview.action} contracts={contracts} />);
    const all = screen.getByRole("checkbox", { name: m.selectAll });
    expect(screen.getByRole("button", { name: /قرارداد انتخاب کنید/ })).toBeDisabled();
    await userEvent.click(all);
    expect(screen.getByRole("checkbox", { name: "مهسا یزدانی" })).toBeChecked();
    await userEvent.click(screen.getByRole("checkbox", { name: m.sms }));
    await userEvent.click(screen.getByRole("checkbox", { name: m.email }));
    expect(screen.getByRole("button", { name: "پیش‌نمایش ۲ قرارداد" })).toBeDisabled();
    expect(preview.forms).toEqual([]);
  });

  it("keeps explicit choices across filters and restores only eligible recipients", async () => {
    const preview = recorder(() => ({ ok: true, data: { id: "bsb_2" } }));
    const router = visits();
    const pick = renderFa(<BulkPicker preview={preview.action} contracts={contracts} />, { router });
    const search = screen.getByRole("searchbox");
    await userEvent.type(search, "ct_1");
    await userEvent.click(screen.getByRole("checkbox", { name: "مهسا یزدانی" }));
    await userEvent.clear(search);
    await userEvent.type(search, "ct_2");
    expect(screen.getByRole("status")).toHaveTextContent("۱ پنهان");
    expect(screen.getByRole("status")).toHaveTextContent("۱ مسدود");
    await userEvent.click(screen.getByRole("checkbox", { name: "کاوه رستمی" }));
    await userEvent.click(screen.getByRole("button", { name: "پیش‌نمایش ۲ قرارداد" }));
    await waitFor(() => expect(router.pushed).toEqual(["/bulk/bsb_2"]));
    expect(preview.forms[0]?.getAll("contract_ids")).toEqual(["ct_1", "ct_2"]);
    pick.unmount();
    const restored = { ids: ["ct_1", "ct_2", "ct_3", "gone"], channels: ["email"], message: "مرحبا" };
    const changed = contracts.map((c) => (c.id === "ct_1" ? { ...c, blocked: m.blocked.pdf } : c));
    renderFa(<BulkPicker preview={preview.action} contracts={changed} restored={restored} />);
    expect(screen.getByRole("checkbox", { name: "مهسا یزدانی" })).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: "کاوه رستمی" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: m.sms })).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: m.email })).toBeChecked();
    expect(screen.getByRole("textbox", { name: new RegExp(m.message) })).toHaveValue("مرحبا");
    await userEvent.click(screen.getByRole("button", { name: "پیش‌نمایش ۱ قرارداد" }));
    await waitFor(() => expect(preview.forms[1]?.getAll("contract_ids")).toEqual(["ct_2"]));
  });

  it("confirms exactly the previewed list once", async () => {
    let confirmed = 0;
    const confirm = async () => {
      confirmed += 1;
      return { ok: true, data: { status: "queued" } };
    };
    renderFa(<ConfirmBulk confirm={confirm} count={2} />);
    await userEvent.click(screen.getByRole("button", { name: "ارسال ۲ قرارداد" }));
    await userEvent.click(await screen.findByRole("button", { name: messages.common.confirm }));
    await toasted(m.queued);
    expect(confirmed).toBe(1);
  });

  it("re-reads the page while the worker sends, and stops when it leaves", async () => {
    const router = visits();
    const view = renderFa(<AutoRefresh label={m.sending} every={20} />, { router });
    expect(screen.getByRole("status")).toHaveTextContent(m.sending);
    await waitFor(() => expect(router.refreshed).toBeGreaterThanOrEqual(2));
    view.unmount();
    const after = router.refreshed;
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(router.refreshed).toBe(after);
  });
});
