import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { ActionResult } from "@/lib/action-result";
import type { ImportJob } from "@/lib/import";
import { messages, renderFa, toasted, visits } from "@/test-utils";
import { ImportWizard, InviteImported } from "./import-actions";
import { ImportReport } from "./import-report";

/** The import action as the page passes it: it writes down each form and gives the next answer. */
function importing(...answers: ActionResult[]) {
  const forms: FormData[] = [];
  const importFile = async (form: FormData) => {
    forms.push(form);
    return answers[forms.length - 1] ?? { ok: false, message: "no answer left" };
  };
  return { forms, importFile };
}

// The browser saves the error file and the sample; e2e/import.spec.ts downloads both for real.

const m = messages.import;
const job: ImportJob = {
  id: "imp_1",
  filename: "people.csv",
  dry_run: true,
  rows_total: 3,
  rows_ok: 2,
  rows_failed: 1,
  report: [
    { row: 2, ok: true, errors: [], name: "مهسا یزدانی" },
    { row: 3, ok: false, errors: ["invalid_mobile", "made_up_code"], name: "کاوه رستمی" },
    { row: 4, ok: true, errors: [], name: "پریا شاکری" },
  ],
  created_new_hire_ids: [],
};

async function choose(name = "people.csv", type = "text/csv") {
  const user = userEvent.setup({ applyAccept: false });
  const input = document.querySelector("input[type=file]") as HTMLInputElement;
  await user.upload(input, new File(["name,mobile\n"], name, { type }));
  return user;
}

describe("CSV import", () => {
  it("checks the file, lists every rejected row and imports the valid ones", async () => {
    const run = importing({ ok: true, data: { ...job } }, { ok: true, data: { ...job, id: "imp_2", dry_run: false } });
    const router = visits();
    renderFa(<ImportWizard importFile={run.importFile} />, { router });
    expect(screen.getByRole("button", { name: m.check })).toBeDisabled();
    const user = await choose();
    await user.click(screen.getByRole("button", { name: m.check }));
    expect(await screen.findByText(messages.import.errors.invalid_mobile)).toBeInTheDocument();
    expect(screen.getByText("made_up_code")).toBeInTheDocument();
    const sent = run.forms[0] as FormData;
    expect(sent.get("dry_run")).toBe("true");
    expect((sent.get("file") as File).name).toBe("people.csv");
    expect(String(sent.get("idempotency_key"))).toMatch(/[0-9a-f-]{36}/);
    expect(screen.getByRole("button", { name: m.errorFile })).toBeEnabled();

    const commit = screen.getByRole("button", { name: /ثبت ۲ ردیف/ });
    await waitFor(() => expect(commit).toBeEnabled());
    expect(run.forms).toHaveLength(1);
    await user.click(commit);
    await waitFor(() => expect(router.pushed).toEqual(["/new-hires/import/imp_2"]));
    const imported = run.forms[1] as FormData;
    expect(imported.get("dry_run")).toBe("false");
    expect(imported.get("file")).toEqual(sent.get("file"));
    // a new key: the import is another request than the check
    expect(imported.get("idempotency_key")).not.toBe(sent.get("idempotency_key"));
    await toasted("۲");
  });

  it("explains a refused file and a file with nothing to import", async () => {
    const run = importing(
      { ok: false, message: "فایل باید UTF-8 باشد" },
      { ok: true, data: { ...job, rows_ok: 0, rows_failed: 1, report: [job.report[1]] } },
    );
    renderFa(<ImportWizard importFile={run.importFile} />);
    const user = await choose();
    await user.click(screen.getByRole("button", { name: m.check }));
    expect(await screen.findByRole("alert")).toHaveTextContent("فایل باید UTF-8 باشد");
    await user.click(screen.getByRole("button", { name: m.check }));
    expect(await screen.findByText(m.nothingToImport)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /ثبت/ })).toBeNull();
  });

  it("refuses other file types before sending anything, and offers a sample", async () => {
    const run = importing();
    renderFa(<ImportWizard importFile={run.importFile} />);
    await choose("people.pdf", "application/pdf");
    expect(await screen.findByRole("alert")).toHaveTextContent(m.wrongType);
    expect(screen.getByRole("button", { name: m.check })).toBeDisabled();
    expect(screen.getByRole("button", { name: m.sample })).toBeEnabled();
    expect(run.forms).toHaveLength(0);
  });

  it("says when every row is valid", () => {
    renderFa(<ImportReport job={{ ...job, rows_failed: 0, report: [job.report[0]!] }} />);
    expect(screen.getByText(m.noErrors)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: m.errorFile })).toBeNull();
  });

  it("invites everyone an import created, after a confirmation", async () => {
    let invited = 0;
    const invite = async (): Promise<ActionResult> => {
      invited += 1;
      return {
        ok: true,
        data: {
          results: [
            { new_hire_id: "nh_1", ok: true },
            { new_hire_id: "nh_2", ok: false, error: "x" },
          ],
        },
      };
    };
    renderFa(<InviteImported invite={invite} count={2} />);
    await userEvent.click(screen.getByRole("button", { name: m.inviteAll }));
    expect(await screen.findByRole("alertdialog")).toHaveTextContent("۲");
    expect(invited).toBe(0);
    await userEvent.click(screen.getByRole("button", { name: messages.common.confirm }));
    await toasted("۱ دعوت فرستاده شد و ۱ دعوت فرستاده نشد");
    expect(invited).toBe(1);
  });
});
