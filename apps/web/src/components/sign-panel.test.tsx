import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { ActionResult } from "@/lib/action-result";
import { messages, renderFa, toasted, visits } from "@/test-utils";
import { SignPanel } from "./sign-panel";
import { TabNav } from "./tab-nav";

/** The two signature steps as the page binds them, writing down what the panel sent. */
function signature(code: ActionResult, signed: ActionResult = { ok: true }) {
  const asked: number[] = [];
  const signs: [string, string][] = [];
  return {
    asked,
    signs,
    askCode: async () => {
      asked.push(asked.length + 1);
      return code;
    },
    sign: async (challengeId: string, entered: string) => {
      signs.push([challengeId, entered]);
      return signed;
    },
  };
}

describe("employer signature", () => {
  it("needs the whole text read and a code on the signatory's mobile, then goes back to the list", async () => {
    const steps = signature({ ok: true, data: { challenge_id: "chl_1", destination_masked: "0913***0006" } });
    const router = visits();
    renderFa(<SignPanel askCode={steps.askCode} sign={steps.sign} />, { router });
    const ask = screen.getByRole("button", { name: messages.signatures.getCode });
    expect(ask).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(ask);
    expect(await screen.findByText(/0913\*\*\*0006/)).toBeInTheDocument();
    expect(steps.asked).toEqual([1]);
    await userEvent.click(screen.getByLabelText(`${messages.signatures.code} — 1`));
    await userEvent.paste("123456");
    await userEvent.click(screen.getByRole("button", { name: messages.signatures.signNow }));
    await waitFor(() => expect(router.pushed).toEqual(["/signatures"]));
    expect(steps.signs).toEqual([["chl_1", "123456"]]);
    await toasted(messages.signatures.signed);
  });

  it("explains a refused code", async () => {
    const steps = signature({ ok: false, message: "سقف ارسال کد پر شده" });
    renderFa(<SignPanel askCode={steps.askCode} sign={steps.sign} />);
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(screen.getByRole("button", { name: messages.signatures.getCode }));
    expect(await screen.findByRole("alert")).toHaveTextContent("سقف ارسال کد پر شده");
    expect(steps.signs).toEqual([]);
  });

  it("marks the current section of a record", () => {
    renderFa(
      <TabNav
        label="بخش‌ها"
        tabs={[
          { href: "/new-hires/nh_1", label: "نمای کلی" },
          { href: "/new-hires/nh_1/documents", label: "مدارک" },
        ]}
      />,
      { pathname: "/new-hires/nh_1/documents" },
    );
    expect(screen.getByRole("link", { name: "مدارک" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "نمای کلی" })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: "مدارک" })).toHaveAttribute("href", "/new-hires/nh_1/documents");
  });
});
