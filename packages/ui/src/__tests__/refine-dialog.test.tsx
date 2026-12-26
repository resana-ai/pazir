import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { AiDraftButton } from "../ai";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "../dialog";
import { UIProvider } from "../provider";
import { RefineText } from "../refine";

afterEach(() => { vi.unstubAllGlobals(); });

function editor() {
  const dismiss = vi.fn();
  const escape = vi.fn();
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
  render(
    <UIProvider locale="en">
      <Dialog open onOpenChange={dismiss}>
        <DialogContent onEscapeKeyDown={escape}>
          <DialogTitle>Letter editor</DialogTitle>
          <DialogDescription>Prepare a message</DialogDescription>
          <textarea defaultValue="My draft" />
          <RefineText product="pazira" surface="message" locale="en" read={() => "My draft"} write={vi.fn()} />
          <AiDraftButton product="pazira" surface="message" locale="en" context={{}} onDraft={vi.fn()} label="Draft" />
        </DialogContent>
      </Dialog>
    </UIProvider>,
  );
  return { dismiss, escape };
}

it("leaves an unsaved dialog open on the first Escape and honors normal dismissal on the second", async () => {
  const { dismiss, escape } = editor();
  const open = screen.getByRole("button", { name: "Refine with AI" });
  fireEvent.click(open);
  const action = screen.getByRole("button", { name: "Clearer" });
  action.focus();
  fireEvent.click(action);
  const panel = screen.getByRole("region", { name: "What should change?" });
  expect(panel).toHaveFocus();
  fireEvent.keyDown(panel, { key: "Escape" });
  expect(open).toHaveFocus();
  expect(screen.getByRole("textbox")).toHaveValue("My draft");
  expect(dismiss).not.toHaveBeenCalled();
  expect(escape).not.toHaveBeenCalled();
  fireEvent.keyDown(open, { key: "Escape" });
  await waitFor(() => expect(dismiss).toHaveBeenCalledWith(false));
  expect(escape).toHaveBeenCalledOnce();
});

it("cancels a pending draft before dismissing the dialog", async () => {
  const { dismiss, escape } = editor();
  const draft = screen.getByRole("button", { name: "Draft" });
  draft.focus();
  fireEvent.click(draft);
  await waitFor(() => expect(draft).toHaveAttribute("data-drafting", "true"));
  fireEvent.keyDown(draft, { key: "Escape" });
  expect(draft).not.toHaveAttribute("data-drafting");
  expect(screen.getByRole("textbox")).toHaveValue("My draft");
  expect(dismiss).not.toHaveBeenCalled();
  expect(escape).not.toHaveBeenCalled();
  fireEvent.keyDown(draft, { key: "Escape" });
  await waitFor(() => expect(dismiss).toHaveBeenCalledWith(false));
  expect(escape).toHaveBeenCalledOnce();
});
