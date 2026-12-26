import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import type { ActionResult } from "@/lib/action-result";
import { messages, renderFa, toasted, toasts } from "@/test-utils";
import { ActionButton, ReasonButton } from "./action-button";

/** An action that writes down the reasons it got and answers as told. */
function action(answer: ActionResult) {
  const reasons: string[] = [];
  return {
    reasons,
    run: async (reason?: string) => {
      reasons.push(reason ?? "");
      return answer;
    },
  };
}

const open = window.open;
afterEach(() => {
  window.open = open;
});

describe("action buttons", () => {
  it("runs the action, says it worked and opens the document link in a new tab", async () => {
    const opened: unknown[][] = [];
    window.open = (...args: unknown[]) => {
      opened.push(args);
      return null;
    };
    const view = action({ ok: true, data: { url: "https://files/doc" } });
    renderFa(<ActionButton action={view.run} label="مشاهده" success="باز شد" openUrl />);
    await userEvent.click(screen.getByRole("button", { name: "مشاهده" }));
    await toasted("باز شد");
    expect(view.reasons).toHaveLength(1);
    expect(opened).toEqual([["https://files/doc", "_blank", "noopener,noreferrer"]]);
  });

  it("shows the API's message when it fails", async () => {
    const refused = action({ ok: false, message: "مجاز نیست" });
    renderFa(<ActionButton action={refused.run} label="تأیید" success="شد" />);
    await userEvent.click(screen.getByRole("button", { name: "تأیید" }));
    await toasted("مجاز نیست");
    expect(toasts()).toHaveLength(1);
  });

  it("asks for a reason before a consequential action", async () => {
    const waive = action({ ok: true });
    renderFa(<ReasonButton action={waive.run} label="بخشودن" title="بخشوده شود؟" success="بخشوده شد" />);
    await userEvent.click(screen.getByRole("button", { name: "بخشودن" }));
    const confirm = await screen.findByRole("button", { name: messages.common.confirm });
    expect(confirm).toBeDisabled();
    await userEvent.type(screen.getByRole("textbox"), "در پرونده‌ی قبلی هست");
    await userEvent.click(confirm);
    await toasted("بخشوده شد");
    expect(waive.reasons).toEqual(["در پرونده‌ی قبلی هست"]);
    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull()); // closed once it worked
  });

  it("offers a closed list of reasons and stays open when it fails", async () => {
    const withdraw = action({ ok: false, message: "نشد" });
    renderFa(
      <ReasonButton
        action={withdraw.run}
        label="انصراف"
        title="ثبت انصراف؟"
        success="ثبت شد"
        choices={[
          { value: "no_show", label: "نیامد" },
          { value: "offer_declined", label: "رد کرد" },
        ]}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "انصراف" }));
    await userEvent.selectOptions(await screen.findByRole("combobox"), "offer_declined");
    await userEvent.click(screen.getByRole("button", { name: messages.common.confirm }));
    await toasted("نشد");
    expect(withdraw.reasons).toEqual(["offer_declined"]);
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
  });
});
