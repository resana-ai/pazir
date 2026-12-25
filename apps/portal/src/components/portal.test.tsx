import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { ActionResult } from "@/lib/action-result";
import { messages, recorder, renderFa, toasted, visits } from "@/test-utils";
import { ActionButton } from "./action-kit";
import { CheckinForm } from "./checkin-form";
import { ContractSigner } from "./contract-signer";
import { AwaitingInvitation, PortalShell } from "./portal-shell";
import { AcknowledgeItem, DataRequest } from "./small-steps";
import { BankForm, ProfileForm } from "./step-forms";
import { Uploader } from "./uploader";

/**
 * An action as the page binds it to its record: it writes down what each call was given and gives
 * the next answer in turn (the last one again once they run out).
 */
function bound<A extends unknown[]>(...answers: ActionResult[]) {
  const calls: A[] = [];
  const action = async (...args: A): Promise<ActionResult> => {
    calls.push(args);
    return answers[Math.min(calls.length, answers.length) - 1] ?? { ok: true };
  };
  return { action, calls };
}

const ok: ActionResult = { ok: true };

it.each(["/ask", "/letters"])("offers account controls on %s without an invitation", async (pathname) => {
  const user = userEvent.setup();
  renderFa(<AwaitingInvitation />, { pathname });
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(messages.claim.title);
  expect(screen.getByText(messages.claim.noInvitation)).toBeVisible();
  expect(screen.queryByRole("navigation")).toBeNull();
  const logout = screen.getByRole("button", { name: messages.shell.signOut });
  expect(logout.closest("form")).toHaveAttribute("action", "/welcome/api/auth/logout");
  expect(logout.closest("form")).toHaveAttribute("method", "post");
  const language = screen.getByRole("button", { name: "زبان" });
  language.focus();
  await user.keyboard("{Enter}");
  expect(await screen.findByRole("menuitem", { name: "English" })).toHaveAttribute("href", "/welcome/en" + pathname);
  await user.keyboard("{Escape}");
  await waitFor(() => expect(language).toHaveFocus());
});

describe("contract signing on the phone", () => {
  it("opens signing only after the text was read to the end", async () => {
    const ask = bound<[]>({ ok: true, data: { challenge_id: "chl_1", destination_masked: "0913***4567" } });
    const sign = bound<[string, string]>(ok);
    const router = visits();
    renderFa(
      <ContractSigner
        html="<p>بند ۱</p>"
        canSign
        askCode={ask.action}
        sign={sign.action}
        requestChange={bound<[string]>(ok).action}
      />,
      { router },
    );
    const getCode = screen.getByRole("button", { name: messages.contract.getCode });
    expect(getCode).toBeDisabled();
    const article = screen.getByRole("article", { name: messages.contract.title });
    Object.defineProperty(article, "scrollHeight", { value: 1000 });
    Object.defineProperty(article, "clientHeight", { value: 400 });
    article.scrollTop = 600;
    fireEvent.scroll(article);
    expect(await screen.findByText(messages.contract.reachedEnd)).toBeInTheDocument();
    await userEvent.click(getCode);
    expect(await screen.findByText(/0913\*\*\*4567/)).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText(`${messages.contract.code} — 1`));
    await userEvent.paste("123456");
    await userEvent.click(screen.getByRole("button", { name: messages.contract.sign }));
    await waitFor(() => expect(router.pushed).toEqual(["/"]));
    expect(sign.calls).toEqual([["chl_1", "123456"]]);
    await toasted(messages.contract.signed);
  });

  it("sends a change request and shows refused codes", async () => {
    const change = bound<[string]>(ok);
    const ask = bound<[]>({ ok: false, message: "مهلت امضا گذشته" });
    renderFa(
      <ContractSigner
        html="<p>بند</p>"
        canSign
        askCode={ask.action}
        sign={bound<[string, string]>(ok).action}
        requestChange={change.action}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: messages.contract.requestChange }));
    await userEvent.type(await screen.findByRole("textbox"), "  تاریخ شروع اشتباه است ");
    await userEvent.click(screen.getByRole("button", { name: messages.common.continue }));
    await toasted(messages.contract.requestSent);
    expect(change.calls).toEqual([["تاریخ شروع اشتباه است"]]);
  });
});

describe("documents", () => {
  const pick = async (file: File) => {
    const input = document.querySelector("input[type=file]") as HTMLInputElement;
    await userEvent.upload(input, file);
  };

  it("resumes an upload the API already has whole, and completes it", async () => {
    const start = bound<[string, string, number]>({
      ok: true,
      data: { upload_id: "upl_1", chunk_size: 4, chunks_total: 3, received: [0, 1, 2] },
    });
    const complete = bound<[string]>(ok);
    renderFa(<Uploader startUpload={start.action} completeUpload={complete.action} />);
    await pick(new File(["%PDF-1.4 abc"], "card.pdf", { type: "application/pdf" }));
    await userEvent.click(await screen.findByRole("button", { name: messages.documents.upload }));
    await toasted(messages.documents.uploaded);
    expect(start.calls).toEqual([["card.pdf", "application/pdf", 12]]);
    expect(complete.calls).toEqual([["upl_1"]]);
    expect(screen.queryByRole("button", { name: messages.documents.upload })).toBeNull();
  });

  it("explains a refused upload and an upload that could not be put together", async () => {
    const start = bound<[string, string, number]>(
      { ok: false, message: "سقف ۳۰ فایل" },
      { ok: true, data: { upload_id: "upl_2", chunk_size: 4, chunks_total: 1, received: [0] } },
    );
    const complete = bound<[string]>({ ok: false, message: "فایل ناقص است" });
    renderFa(<Uploader startUpload={start.action} completeUpload={complete.action} />);
    await pick(new File(["x"], "a.pdf", { type: "application/pdf" }));
    await userEvent.click(await screen.findByRole("button", { name: messages.documents.upload }));
    expect(await screen.findByRole("alert")).toHaveTextContent("سقف ۳۰ فایل");
    await userEvent.click(screen.getByRole("button", { name: messages.documents.upload }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("فایل ناقص است"));
  });

  it("sends a photo the phone cannot shrink as it is", async () => {
    // jsdom decodes no image: the photo goes as chosen (Chromium shrinks one in e2e/portal.spec.ts)
    const start = bound<[string, string, number]>({ ok: false, message: "—" });
    renderFa(<Uploader startUpload={start.action} completeUpload={bound<[string]>(ok).action} />);
    await pick(new File([new Uint8Array(600 * 1024)], "national-id.png", { type: "image/png" }));
    await userEvent.click(await screen.findByRole("button", { name: messages.documents.upload }));
    await waitFor(() => expect(start.calls).toEqual([["national-id.png", "image/png", 600 * 1024]]));
  });

  it("refuses a file that is still too large, before sending anything", async () => {
    const start = bound<[string, string, number]>(ok);
    renderFa(<Uploader startUpload={start.action} completeUpload={bound<[string]>(ok).action} />);
    await pick(new File([new Uint8Array(10 * 1024 * 1024 + 1)], "scan.pdf", { type: "application/pdf" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(messages.documents.tooBig);
    expect(screen.queryByRole("button", { name: messages.documents.upload })).toBeNull();
    expect(start.calls).toEqual([]);
  });
});

describe("check-ins, equipment and my data", () => {
  it("needs the required answers before sending", async () => {
    const answer = bound<[Record<string, unknown>, boolean]>(ok);
    const router = visits();
    renderFa(
      <CheckinForm
        questions={[
          { id: "role_clarity", type: "scale", text_fa: "نقشتان چقدر روشن است؟", required: true },
          { id: "workload", type: "choice", text_fa: "حجم کار", options: ["کم", "مناسب", "زیاد"] },
          { id: "anything_else", type: "text", text_fa: "چیز دیگری؟" },
        ]}
        answer={answer.action}
      />,
      { router },
    );
    const submit = screen.getByRole("button", { name: messages.checkins.submit });
    expect(submit).toBeDisabled();
    const radios = screen.getAllByRole("radio"); // five on the scale, then the three choices
    await userEvent.click(radios[3] as HTMLElement);
    await userEvent.click(radios[7] as HTMLElement);
    await userEvent.type(screen.getByRole("textbox"), "خوب بود");
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(submit);
    await waitFor(() => expect(router.pushed).toEqual(["/"]));
    expect(answer.calls).toEqual([[{ role_clarity: 4, workload: "زیاد", anything_else: "خوب بود" }, true]]);
  });

  it("asks for a code before acknowledging a valuable item", async () => {
    const acknowledge = bound<[string?, string?]>(
      { ok: true, data: { status: "code_required", challenge_id: "chl_9" } },
      { ok: true, data: { status: "acknowledged" } },
    );
    renderFa(<AcknowledgeItem itemId="eq_1" acknowledge={acknowledge.action} />);
    await userEvent.click(screen.getByRole("button", { name: messages.equipment.acknowledge }));
    expect(await screen.findByText(messages.equipment.needsCode)).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText(`${messages.equipment.code} — 1`));
    await userEvent.paste("654321");
    await userEvent.click(screen.getByRole("button", { name: messages.equipment.confirm }));
    await toasted(messages.equipment.acknowledged);
    expect(acknowledge.calls).toEqual([
      [undefined, undefined],
      ["chl_9", "654321"],
    ]);
  });

  it("offers a copy of my data and says what the law keeps", async () => {
    const request = bound<["export" | "erase"]>(
      { ok: true, data: { status: "ready", url: "https://files/export.zip" } },
      { ok: true, data: { status: "forwarded", retained: ["قرارداد امضاشده"] } },
      { ok: false, message: "درخواست قبلی هنوز باز است" },
    );
    renderFa(<DataRequest request={request.action} />);
    await userEvent.click(screen.getByRole("button", { name: messages.myData.export }));
    expect(await screen.findByRole("link", { name: messages.myData.download })).toHaveAttribute(
      "href",
      "https://files/export.zip",
    );
    await userEvent.click(screen.getByRole("button", { name: messages.myData.erase }));
    expect(await screen.findByText(messages.myData.forwarded)).toBeInTheDocument();
    expect(screen.getByText(/قرارداد امضاشده/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: messages.myData.erase }));
    expect(await screen.findByRole("alert")).toHaveTextContent("درخواست قبلی هنوز باز است");
    expect(request.calls).toEqual([["export"], ["erase"], ["erase"]]);
  });
});

describe("shell, buttons and forms", () => {
  it("shows the portal tabs with the current one marked", () => {
    renderFa(
      <PortalShell brand={<span>آریا</span>} pending={{ contract: 1 }}>
        <p>محتوا</p>
      </PortalShell>,
      { pathname: "/contract" },
    );
    expect(screen.getByRole("link", { name: new RegExp(messages.shell.contract) })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("button", { name: messages.shell.signOut })).toBeInTheDocument();
  });

  it("runs an action and continues to the next step, or says why not", async () => {
    const router = visits();
    renderFa(<ActionButton action={async () => ok} label="موافقم" success="ثبت شد" then="/" />, { router });
    await userEvent.click(screen.getByRole("button", { name: "موافقم" }));
    await waitFor(() => expect(router.pushed).toEqual(["/"]));
    await toasted("ثبت شد");
    renderFa(
      <ActionButton action={async () => ({ ok: false, message: "نسخه‌ی متن عوض شده" })} label="دوباره" success="—" />,
    );
    await userEvent.click(screen.getByRole("button", { name: "دوباره" }));
    await toasted("نسخه‌ی متن عوض شده");
  });

  it("saves the profile and the bank account, then returns home", async () => {
    const profile = recorder(() => ok);
    const bank = recorder(() => ({ ok: false, message: "شبا نامعتبر است", fields: { sheba: "نامعتبر" } }));
    const router = visits();
    renderFa(
      <>
        <ProfileForm
          action={profile.action}
          values={{ name_on_card: "نیلوفر رضایی" }}
          purposes={{ national_id: "برای قرارداد" }}
        />
        <BankForm action={bank.action} current="IR82********9002" />
      </>,
      { router },
    );
    expect(screen.getByText("برای قرارداد")).toBeInTheDocument();
    const [saveProfileButton, saveBankButton] = screen.getAllByRole("button", { name: messages.common.save });
    await act(async () => {
      await userEvent.click(saveProfileButton as HTMLElement);
    });
    await waitFor(() => expect(router.pushed).toEqual(["/"]));
    expect(profile.forms[0]?.get("name_on_card")).toBe("نیلوفر رضایی");
    await userEvent.click(saveBankButton as HTMLElement);
    expect((await screen.findAllByRole("alert"))[0]).toHaveTextContent("شبا نامعتبر است");
    expect(screen.getByText("نامعتبر")).toBeInTheDocument();
  });
});
