import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { ActionResult } from "@/lib/action-result";
import { messages, recorder, renderFa, toasted } from "@/test-utils";
import { LetterBody } from "./letter-body";
import { LetterDialog, LetterPanel } from "./letter-forms";

const answer = (result: ActionResult) => () => result;

/** The probation letter's issuing action, as the page binds it: it writes down each call. */
function issuing(result: ActionResult) {
  const calls: number[] = [];
  return { calls, issueLetter: async () => (calls.push(1), result) };
}

const m = messages.letters;

describe("letters", () => {
  it("writes the organisation's own wording as a draft, starting from the letter in use", async () => {
    const create = recorder(answer({ ok: true, data: { id: "ltp_1" } }));
    renderFa(
      <LetterDialog
        action={create.action}
        kind="probation_confirmed"
        title="نامه‌ی تأیید"
        body="{{employee_name}} گرامی"
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: m.write }));
    const dialog = await screen.findByRole("dialog", { name: m.writeTitle });
    expect(dialog).toHaveTextContent("{{employee_name}}، {{employer_legal_name}}، {{position_title}}، {{date}}");
    const body = screen.getByRole("textbox", { name: new RegExp(`^${m.fieldBody}`) });
    expect(body).toHaveValue("{{employee_name}} گرامی");
    await userEvent.type(body, " عزیز");
    await userEvent.click(screen.getByRole("button", { name: messages.common.save }));
    await waitFor(() => expect(create.forms).toHaveLength(1));
    const form = create.forms[0] as FormData;
    expect(form.get("kind")).toBe("probation_confirmed");
    expect(form.get("title")).toBe("نامه‌ی تأیید");
    expect(form.get("body")).toBe("{{employee_name}} گرامی عزیز");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await toasted(m.created);
  });

  it("edits a draft and shows the API's problem, keeping the dialog open", async () => {
    const update = recorder(answer({ ok: false, message: "فقط پیش‌نویس تغییر می‌کند" }));
    renderFa(<LetterDialog action={update.action} kind="welcome" editing title="خوش آمدید" body="متن" />);
    await userEvent.click(screen.getByRole("button", { name: m.edit }));
    await userEvent.click(await screen.findByRole("button", { name: messages.common.save }));
    expect(await screen.findByRole("alert")).toHaveTextContent("فقط پیش‌نویس تغییر می‌کند");
    expect(update.forms[0]?.get("body")).toBe("متن");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("issues the outcome letter, shows it and points to the personnel file", async () => {
    const issue = issuing({
      ok: true,
      data: { id: "ltr_1", body_html: '<article dir="rtl"><h1>نامه‌ی تأیید</h1><p>گرامی</p></article>' },
    });
    renderFa(<LetterPanel issueLetter={issue.issueLetter} hireId="nh_1" issued={false} canIssue />);
    expect(screen.getByText(m.issueHint)).toBeVisible();
    expect(screen.queryByRole("link", { name: m.personnelFile })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: m.issue }));
    expect(await screen.findByRole("article", { name: m.issuedTitle })).toBeVisible();
    expect(screen.queryByText(m.issueHint)).not.toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "نامه‌ی تأیید" })).toBeInTheDocument();
    expect(issue.calls).toHaveLength(1);
    expect(screen.getByRole("link", { name: m.personnelFile })).toHaveAttribute("href", "/api/new-hires/nh_1/export");
    await toasted(m.issued);
  });

  it("explains a refusal, an issued letter and who issues it", async () => {
    const refused = issuing({ ok: false, message: "هنوز تصمیمی ثبت نشده" });
    const first = renderFa(<LetterPanel issueLetter={refused.issueLetter} hireId="nh_1" issued={false} canIssue />);
    await userEvent.click(screen.getByRole("button", { name: m.issue }));
    expect(await screen.findByRole("alert")).toHaveTextContent("هنوز تصمیمی ثبت نشده");
    first.unmount();
    const second = renderFa(<LetterPanel issueLetter={refused.issueLetter} hireId="nh_1" issued canIssue />);
    expect(screen.getByText(m.issuedTitle)).toBeInTheDocument();
    second.unmount();
    renderFa(<LetterPanel issueLetter={refused.issueLetter} hireId="nh_2" issued={false} canIssue={false} />);
    expect(screen.queryByRole("button", { name: m.issue })).toBeNull();
    expect(screen.getByText(m.notIssued)).toBeInTheDocument();
  });

  it("shows placeholders apart, left to right inside the Persian text", () => {
    const { container } = renderFa(<LetterBody body={"{{employee_name}} عزیز،\n\nخوش آمدید."} />);
    expect(container.querySelector("p")).toHaveAttribute("dir", "rtl");
    expect(container.querySelector("code")).toHaveAttribute("dir", "ltr");
    expect(container.querySelector("code")).toHaveTextContent("{{employee_name}}");
  });
});
