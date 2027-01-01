import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createContract, saveEmployer } from "@/lib/actions";
import { en, messages, recorder, renderEn, renderFa, toasted } from "@/test-utils";
import { ContractForm, EmployerForm } from "./record-forms";

const post = vi.fn();
const put = vi.fn();
vi.mock("@/lib/api/client", () => ({ api: async () => ({ POST: post, PUT: put }) }));
vi.mock("@/lib/session", () => ({ getMe: vi.fn(), roles: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));

const versions = [
  { value: "first", label: "First" },
  { value: "second", label: "Second" },
];

beforeEach(() => {
  post.mockReset().mockResolvedValue({ data: { id: "contract" }, response: { ok: true } });
  put.mockReset().mockResolvedValue({ data: {}, response: { ok: true } });
});

describe.each(["en", "fa"] as const)("record numbers in %s", (locale) => {
  const render = locale === "fa" ? renderFa : renderEn;
  const t = locale === "fa" ? messages : en;

  it("rejects a malformed wage in place and submits the exact corrected amount", async () => {
    render(<ContractForm action={createContract.bind(null, "hire")} versions={versions} />);
    const amount = locale === "fa" ? "۱۸٬۰۰۰٬۰۰۰٫۵" : "18,000,000.5";
    const wage = screen.getByRole("textbox");
    const template = screen.getByRole("combobox");
    const submit = screen.getByRole("button", { name: t.hire.contract.create });
    await userEvent.selectOptions(template, "second");
    fireEvent.change(wage, { target: { value: "-18000000" } });
    await userEvent.click(submit);
    expect(post).not.toHaveBeenCalled();
    expect(wage).toHaveFocus();
    expect(wage).toHaveValue("-18000000");
    expect(wage).toHaveAccessibleDescription(t.hire.contract.invalidWage);
    expect(template).toHaveValue("second");

    fireEvent.change(wage, { target: { value: amount } });
    expect(screen.getByText((text) => text.includes(amount))).toBeVisible();
    await userEvent.click(submit);
    await waitFor(() => expect(post).toHaveBeenCalledOnce());
    expect(post.mock.calls[0]?.[1].body).toMatchObject({
      template_version_id: "second",
      variables: { monthly_wage: 180_000_005 },
    });
  });

  it("preserves the template and wage after a failed draft", async () => {
    const action = recorder(() => ({ ok: false, message: "Review the draft" }));
    render(<ContractForm action={action.action} versions={versions} />);
    await userEvent.selectOptions(screen.getByRole("combobox"), "second");
    await userEvent.type(screen.getByRole("textbox"), "18000000");
    await userEvent.click(screen.getByRole("button", { name: t.hire.contract.create }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Review the draft");
    expect(screen.getByRole("combobox")).toHaveValue("second");
    expect(screen.getByRole("textbox")).toHaveValue("18000000");
  });

  it("keeps a stored 31st, accepts local digits and distinguishes mistakes from clearing", async () => {
    const workplaces = [{ id: "site", name: "Store", address: "Central" }];
    render(
      <EmployerForm
        action={saveEmployer}
        values={{ legal_name: "Shop", insurance_task_due_day: 31, workplaces }}
        members={[]}
      />,
    );
    const day = screen.getByLabelText(t.settings.insuranceDay, { exact: false });
    const save = screen.getByRole("button", { name: t.common.save });
    await userEvent.click(save);
    await toasted(t.settings.saved);
    expect(put.mock.calls[0]?.[1].body).toMatchObject({ insurance_task_due_day: 31, workplaces });

    const name = screen.getByLabelText(t.settings.legalName, { exact: false });
    fireEvent.change(name, { target: { value: "Market" } });
    fireEvent.change(day, { target: { value: "۳۲" } });
    await userEvent.click(save);
    expect(day).toHaveFocus();
    expect(day).toHaveAccessibleDescription(t.settings.invalidInsuranceDay);
    expect(name).toHaveValue("Market");
    expect(put).toHaveBeenCalledOnce();
    fireEvent.change(day, { target: { value: locale === "fa" ? "۳۰" : "٣٠" } });
    await userEvent.click(save);
    await waitFor(() => expect(put).toHaveBeenCalledTimes(2));
    expect(put.mock.calls[1]?.[1].body).toMatchObject({ insurance_task_due_day: 30, legal_name: "Market" });

    fireEvent.change(day, { target: { value: "" } });
    await userEvent.click(save);
    await waitFor(() => expect(put).toHaveBeenCalledTimes(3));
    expect(put.mock.calls[2]?.[1].body).toMatchObject({ insurance_task_due_day: null, legal_name: "Market" });
  });
});

it.each([
  ["١٨ ٠٠٠ ٠٠٠٫٥", 180_000_005],
  ["18\u202f000\u202f000.1", 180_000_001],
  ["۰", 0],
] as const)("keeps all rial digits from %s", async (value, amount) => {
  const form = new FormData();
  form.set("monthly_wage", value);
  await createContract("hire", { ok: false }, form);
  expect(post.mock.calls[0]?.[1].body.variables.monthly_wage).toBe(amount);
});

it.each(["-12", "1e7", "18,00,000", "۱۲٫۳۴", "12 dollars", "900719925474100", ""])(
  "does not submit an invalid wage %s",
  async (value) => {
    const form = new FormData();
    form.set("monthly_wage", value);
    expect((await createContract("hire", { ok: false }, form)).ok).toBe(false);
    expect(post).not.toHaveBeenCalled();
  },
);

it.each(["0", "32", "1e1", "2.5", "ظ"])("does not clear the insurance day on bad input %s", async (value) => {
  const form = new FormData();
  form.set("insurance_task_due_day", value);
  expect((await saveEmployer({ ok: false }, form)).ok).toBe(false);
  expect(put).not.toHaveBeenCalled();
});
