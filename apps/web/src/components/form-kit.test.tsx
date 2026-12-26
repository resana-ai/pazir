import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { ActionResult } from "@/lib/action-result";
import { renderFa, toasted, toasts } from "@/test-utils";
import { FormError, useActionForm } from "./form-kit";

type Action = (state: ActionResult, form: FormData) => Promise<ActionResult>;

function Form({ action, onSuccess }: { action: Action; onSuccess?: (result: ActionResult) => void }) {
  const { state, submit } = useActionForm(action, "ذخیره شد", onSuccess);
  return (
    <form action={submit}>
      <FormError state={state} />
      <button type="submit">ذخیره</button>
    </form>
  );
}

/** An action that writes down the forms it got and answers when the test says so. */
function later() {
  const forms: FormData[] = [];
  let answer: (result: ActionResult) => void = () => undefined;
  const action: Action = (_state, form) => {
    forms.push(form);
    return new Promise<ActionResult>((resolve) => {
      answer = resolve;
    });
  };
  return { action, forms, answer: (result: ActionResult) => answer(result) };
}

describe("useActionForm", () => {
  it("announces success, then runs the follow-up with the result", async () => {
    const { action, forms, answer } = later();
    const done: ActionResult[] = [];
    renderFa(<Form action={action} onSuccess={(result) => done.push(result)} />);
    await userEvent.click(screen.getByRole("button", { name: "ذخیره" }));
    await waitFor(() => expect(forms).toHaveLength(1));
    expect(String(forms[0]?.get("idempotency_key"))).toMatch(/[0-9a-f-]{36}/);
    await act(async () => answer({ ok: true, data: { id: "ltr_1" } }));
    await toasted("ذخیره شد");
    expect(done).toEqual([{ ok: true, data: { id: "ltr_1" } }]);
  });

  it("still announces success when the refreshed page no longer holds the form", async () => {
    const { action, forms, answer } = later();
    const done: ActionResult[] = [];
    const { rerender } = renderFa(<Form action={action} onSuccess={(result) => done.push(result)} />);
    await userEvent.click(screen.getByRole("button", { name: "ذخیره" }));
    await waitFor(() => expect(forms).toHaveLength(1));
    rerender(<p>پیش‌نویس ساخته شد</p>); // a dialog whose button goes away once its draft exists
    await act(async () => answer({ ok: true }));
    await toasted("ذخیره شد");
    expect(done).toEqual([]);
  });

  it("shows the problem instead of a success message and keeps the key for a retry", async () => {
    const { action, forms, answer } = later();
    renderFa(<Form action={action} />);
    await userEvent.click(screen.getByRole("button", { name: "ذخیره" }));
    await waitFor(() => expect(forms).toHaveLength(1));
    await act(async () => answer({ ok: false, message: "پیش‌نویس باز دیگری هست" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("پیش‌نویس باز دیگری هست");
    expect(toasts()).toEqual([]);
    await userEvent.click(screen.getByRole("button", { name: "ذخیره" }));
    await waitFor(() => expect(forms).toHaveLength(2));
    expect(forms[1]?.get("idempotency_key")).toBe(forms[0]?.get("idempotency_key"));
  });
});
