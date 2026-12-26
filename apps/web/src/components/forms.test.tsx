import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { ActionResult } from "@/lib/action-result";
import { messages, recorder, renderFa, toasted, visits } from "@/test-utils";
import { HireForm } from "./hire-form";
import { ContractForm, EmployerForm, EquipmentForm, PortalForm, ProbationFormCard } from "./record-forms";

const label = (text: string) => new RegExp(text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
const answer = (result: ActionResult) => () => result;

describe("forms", () => {
  it("adds a new hire and opens their file", async () => {
    const create = recorder(answer({ ok: true, data: { id: "nh_1" } }));
    const router = visits();
    renderFa(
      <HireForm
        action={create.action}
        workplaces={[{ value: "wpl_hq", label: "دفتر مرکزی" }]}
        members={[
          { value: "usr_manager", label: "بهرام کریمی · مدیر مالی" },
          { value: "usr_buddy", label: "حامد نوری" },
        ]}
        defaultStart="2026-11-05"
      />,
      { router },
    );
    await userEvent.type(screen.getByLabelText(label(messages.hireForm.name)), "نیلوفر رضایی");
    await userEvent.type(screen.getByLabelText(label(messages.hireForm.mobile)), "09131234567");
    await userEvent.type(screen.getByLabelText(label(messages.hireForm.position)), "حسابدار");
    // the manager is a person picked by name; the buddy stays empty
    await userEvent.selectOptions(screen.getByLabelText(label(messages.hireForm.manager)), "بهرام کریمی · مدیر مالی");
    await userEvent.click(screen.getByRole("button", { name: messages.hireForm.submit }));
    await waitFor(() => expect(router.pushed).toEqual(["/new-hires/nh_1"]));
    const sent = create.forms[0];
    expect(sent?.get("name_fa")).toBe("نیلوفر رضایی");
    expect(sent?.get("workplace_id")).toBe("wpl_hq");
    expect(sent?.get("manager_user_id")).toBe("usr_manager");
    expect(sent?.get("buddy_user_id")).toBe("");
    expect(sent?.get("start_date")).toBe("2026-11-05");
    expect(String(sent?.get("idempotency_key"))).toMatch(/[0-9a-f-]{36}/);
    await toasted(messages.hireForm.created);
  });

  it("shows the API's problem when saving fails", async () => {
    const create = recorder(
      answer({
        ok: false,
        message: "شماره‌ی موبایل نامعتبر است",
        code: "validation_error",
        fields: { mobile: "نامعتبر" },
      }),
    );
    const router = visits();
    renderFa(<HireForm action={create.action} workplaces={[]} members={[]} defaultStart="2026-11-05" />, {
      router,
    });
    await userEvent.click(screen.getByRole("button", { name: messages.hireForm.submit }));
    expect((await screen.findAllByRole("alert"))[0]).toHaveTextContent("شماره‌ی موبایل نامعتبر است");
    expect(screen.getByText("نامعتبر")).toBeInTheDocument();
    expect(router.pushed).toEqual([]);
  });

  it("builds a contract and records equipment for the new hire", async () => {
    const contract = recorder(answer({ ok: true, data: { id: "ctr_1" } }));
    const equipment = recorder(answer({ ok: true, data: { id: "eq_1" } }));
    renderFa(
      <>
        <ContractForm action={contract.action} versions={[{ value: "tv_1", label: "قرارداد موقت — نسخه ۱" }]} />
        <EquipmentForm action={equipment.action} />
      </>,
    );
    const wage = screen.getByLabelText(label(messages.hire.contract.wage));
    await userEvent.type(wage, "۱۸");
    expect(screen.getByText(/خیلی کم/)).toBeInTheDocument();
    await userEvent.type(wage, "۰۰۰۰۰۰");
    expect(screen.getByText("۱۸ میلیون تومان در ماه")).toBeInTheDocument();
    expect(screen.queryByText(/خیلی کم/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: messages.hire.contract.create }));
    await waitFor(() => expect(contract.forms).toHaveLength(1));
    await userEvent.type(screen.getByLabelText(label(messages.hire.equipment.description)), "لپ‌تاپ");
    await userEvent.click(screen.getByRole("button", { name: messages.hire.equipment.add }));
    await waitFor(() => expect(equipment.forms).toHaveLength(1));
    expect(contract.forms[0]?.get("template_version_id")).toBe("tv_1");
    expect(contract.forms[0]?.get("monthly_wage")).toBe("۱۸۰۰۰۰۰۰");
    expect(equipment.forms[0]?.get("kind")).toBe("laptop");
    expect(equipment.forms[0]?.get("description")).toBe("لپ‌تاپ");
    await toasted(messages.hire.equipment.added);
  });

  it("saves the probation form and says when someone else changed it", async () => {
    const save = recorder(answer({ ok: false, code: "version_conflict", message: "تغییر کرده" }));
    renderFa(
      <ProbationFormCard
        action={save.action}
        values={{
          goals: "بستن دفاتر",
          progress: "",
          evidence: "",
          strengths: "",
          concerns: "",
          recommendation: "confirm",
        }}
      />,
    );
    expect(screen.getByDisplayValue("بستن دفاتر")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: messages.probation.saveForm }));
    expect(await screen.findByText(messages.probation.conflict)).toBeInTheDocument();
    expect(save.forms[0]?.get("goals")).toBe("بستن دفاتر");
    expect(save.forms[0]?.get("recommendation")).toBe("confirm");
  });

  it("saves the employer and portal settings", async () => {
    const employer = recorder(answer({ ok: true }));
    const portal = recorder(answer({ ok: true }));
    renderFa(
      <>
        <EmployerForm
          action={employer.action}
          values={{
            legal_name: "شرکت آریا",
            insurance_task_due_day: 15,
            workplaces: [{ id: "wpl_hq", name: "دفتر مرکزی" }],
            it_user_id: "usr_gone",
          }}
          members={[{ value: "usr_it", label: "جواد رحیمی" }]}
        />
        <PortalForm action={portal.action} values={{ welcome_fa: "خوش آمدید" }} />
      </>,
    );
    const [employerSave, portalSave] = screen.getAllByRole("button", { name: messages.common.save });
    await userEvent.click(employerSave as HTMLElement);
    await userEvent.click(portalSave as HTMLElement);
    await waitFor(() => expect([employer.forms.length, portal.forms.length]).toEqual([1, 1]));
    expect(employer.forms[0]?.get("legal_name")).toBe("شرکت آریا");
    // someone who left the organisation stays chosen until HR picks another person
    expect(employer.forms[0]?.get("it_user_id")).toBe("usr_gone");
    expect(JSON.parse(String(employer.forms[0]?.get("workplaces")))).toEqual([{ id: "wpl_hq", name: "دفتر مرکزی" }]);
    expect(portal.forms[0]?.get("welcome_fa")).toBe("خوش آمدید");
    await toasted(messages.settings.saved);
  });
});
