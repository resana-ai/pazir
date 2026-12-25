import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { renderFa } from "@/test-utils";
import { WelcomeLanguage } from "./welcome-language";

it.each(["/AB12CD34", "/signed-out"])("changes language within the portal at %s", async (pathname) => {
  const user = userEvent.setup();
  renderFa(<WelcomeLanguage />, { pathname });
  const trigger = screen.getByRole("button", { name: "زبان" });
  trigger.focus();
  await user.keyboard("{Enter}");
  expect(await screen.findByRole("menuitem", { name: "English" })).toHaveAttribute("href", "/welcome/en" + pathname);
  await user.keyboard("{Escape}");
  await waitFor(() => expect(trigger).toHaveFocus());
});

it("never offers the invitation selector for a nested or malformed path", () => {
  renderFa(<WelcomeLanguage />, { pathname: "/AB12CD34/extra" });
  expect(screen.queryByRole("button", { name: "زبان" })).toBeNull();
});
