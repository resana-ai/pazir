import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { messages, renderFa } from "@/test-utils";
import { Shell } from "./shell";

describe("Shell", () => {
  it("keeps the full active workspace visible in the account menu on compact screens", async () => {
    const organizationName = "شرکت پژوهشی و توسعهٔ نرم‌افزار شمال · Research";
    renderFa(
      <Shell
        copilotOwner="test-user"
        organization="org_visible"
        organizationName={organizationName}
        brand="پذیرا"
        userName="نگار احمدی"
      >
        <p>محتوا</p>
      </Shell>,
    );
    const account = screen.getByRole("button", { name: messages.shell.account });
    fireEvent.keyDown(account, { key: "Enter" });
    const menu = await screen.findByRole("menu");
    expect(within(menu).getByText(organizationName)).toBeInTheDocument();
    expect(within(menu).getByText("نگار احمدی")).toBeInTheDocument();
    expect(menu).not.toHaveTextContent("org_visible");
    fireEvent.keyDown(menu, { key: "Escape" });
  });

  it("renders the product navigation in Persian with the current page marked", () => {
    renderFa(
      <Shell copilotOwner="test-user" brand={<span>برند</span>} userName="نگار احمدی">
        <p>محتوا</p>
      </Shell>,
      { pathname: "/dashboard" },
    );
    const nav = screen.getAllByRole("navigation", { name: messages.shell.navigation })[0] as HTMLElement;
    expect(within(nav).getByRole("link", { name: messages.shell.dashboard })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("button", { name: messages.shell.account })).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveTextContent("محتوا");
    expect(within(nav).getByRole("link", { name: messages.shell.letters })).toHaveAttribute("href", "/letters");
    expect(within(nav).queryByRole("link", { name: messages.shell.signatures })).toBeNull();
  });

  it("shows the personal queue to a signatory without HR access even when empty", () => {
    renderFa(
      <Shell copilotOwner="test-user" brand={<span>برند</span>} userName="نگار احمدی" hr={false} signatory>
        <p>محتوا</p>
      </Shell>,
    );
    const nav = screen.getAllByRole("navigation", { name: messages.shell.navigation })[0] as HTMLElement;
    expect(within(nav).getByRole("link", { name: messages.shell.signatures })).toHaveAttribute("href", "/signatures");
  });

  it("shows legal reviewers the templates and letters they approve", () => {
    renderFa(
      <Shell copilotOwner="test-user" brand={<span>برند</span>} userName="لیلا امینی" hr={false} legal>
        <p>محتوا</p>
      </Shell>,
      { pathname: "/letters" },
    );
    const nav = screen.getAllByRole("navigation", { name: messages.shell.navigation })[0] as HTMLElement;
    expect(within(nav).getByText(messages.shell.sectionLegal)).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: messages.shell.templates })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: messages.shell.letters })).toBeInTheDocument();
    expect(within(nav).queryByRole("link", { name: messages.shell.settings })).toBeNull();
  });

  it("uses the same private handoff in the Persian toolbar and the open assistant", () => {
    renderFa(
      <Shell
        copilotOwner="test-user"
        organization="org_PaziraDemo"
        brand="پذیرا"
        userName="نام آزمایشی"
        copilotUrl="https://core.example.test/copilot"
      >
        <p>محتوا</p>
      </Shell>,
      { pathname: "/new-hires" },
    );
    const launcher = screen.getByRole("link", { name: "دستیار هوشمند" });
    fireEvent.click(launcher);
    const field = screen.getByRole("textbox", { name: /.+/ });
    const panel = field.closest(".rai-dock");
    expect(panel).toHaveAttribute("data-open", "true");
    const handoff = panel?.querySelector('a[target="_blank"]');
    for (const link of [launcher, handoff]) {
      expect(link).toHaveAttribute(
        "href",
        "https://core.example.test/copilot?org=org_PaziraDemo&lang=fa&playbook=first_week&guidance=actions",
      );
      expect(link).toHaveAttribute("rel", "noopener noreferrer");
    }
    fireEvent.keyDown(field, { key: "Escape" });
    expect(launcher).toHaveFocus();
  });

  it("puts the command field in the top bar and lists the menu's pages behind it", () => {
    renderFa(
      <Shell
        copilotOwner="test-user"
        brand={<span>برند</span>}
        userName="نگار احمدی"
        copilotUrl="http://core.localhost:8080/copilot"
      >
        <p>محتوا</p>
      </Shell>,
      { pathname: "/dashboard" },
    );
    const [field] = screen.getAllByRole("button", { name: "از دستیار بپرسید یا نام صفحه را بنویسید…" });
    fireEvent.click(field as HTMLElement);
    const dialog = screen.getByRole("dialog", { name: "جست‌وجو و دستیار" });
    const pages = within(within(dialog).getByRole("group", { name: "برو به" })).getAllByRole("option");
    expect(pages.map((page) => page.textContent)).toContain(messages.shell.newHires);
    expect(dialog.querySelector(".rcp-enter svg")).toBeInTheDocument();
    expect(within(dialog).getByText("Enter")).toBeInTheDocument();
  });
});
