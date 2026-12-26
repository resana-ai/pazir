import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { Refine } from "@/components/refine";

vi.mock("next-intl", () => ({ useLocale: () => "en" }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function Controlled() {
  const [value, setValue] = useState("short");
  return (
    <>
      <textarea readOnly value={value} />
      <Refine surface="message" field="Body" value={value} maxLength={8} onChange={setValue} />
    </>
  );
}

async function offer(proposal: string) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify({ status: "ok", proposal }))),
  );
  fireEvent.click(screen.getByRole("button", { name: "Refine with AI" }));
  fireEvent.click(screen.getByRole("button", { name: "Clearer" }));
  return screen.findByRole("button", { name: "Use this text" });
}

function native(initial = "short") {
  render(
    <form>
      <fieldset>
        <textarea name="body" defaultValue={initial} maxLength={120} />
      </fieldset>
      <Refine surface="message" field="Body" target="body" />
    </form>,
  );
  return screen.getByRole("textbox") as HTMLTextAreaElement;
}

function expectUntouched(field: HTMLTextAreaElement) {
  expect(field.value).toBe("short");
  expect(screen.queryByRole("button", { name: "Bring back my text" })).toBeNull();
}

it("preserves a controlled value when a proposed edit exceeds the field limit", async () => {
  render(<Controlled />);
  const field = screen.getByRole("textbox") as HTMLTextAreaElement;
  fireEvent.click(await offer("1234567🙂"));
  expectUntouched(field);
});

it("uses the current native field limit and never writes part of a character", async () => {
  const field = native();
  const accept = await offer("1234567🙂");
  field.maxLength = 8;
  fireEvent.click(accept);
  expectUntouched(field);
});

it("keeps a native field untouched if it became read-only during review", async () => {
  const field = native();
  const accept = await offer("new copy");
  field.readOnly = true;
  fireEvent.click(accept);
  expectUntouched(field);
});

it("leaves a field alone after its fieldset is disabled", async () => {
  const field = native();
  const accept = await offer("new copy");
  field.closest("fieldset")!.disabled = true;
  fireEvent.click(accept);
  expectUntouched(field);
});

it("preserves required template variables", async () => {
  const field = native("Hello {name}");
  fireEvent.click(await offer("Hi"));
  expect(field.value).toBe("Hello {name}");
  expect(screen.getByRole("alert").textContent).toContain("{name}");
});

it("supports exact-limit acceptance and restoring the original", async () => {
  render(<Controlled />);
  const field = screen.getByRole("textbox") as HTMLTextAreaElement;
  fireEvent.click(await offer("12345678"));
  expect(field.value).toBe("12345678");
  fireEvent.click(screen.getByRole("button", { name: "Bring back my text" }));
  expect(field.value).toBe("short");
});
