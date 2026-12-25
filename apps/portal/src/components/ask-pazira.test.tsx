import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { messages, renderFa } from "@/test-utils";
import { AskPazira } from "./ask-pazira";

const askPazira = vi.fn();
vi.mock("@/lib/actions", () => ({ askPazira: (...a: unknown[]) => askPazira(...a) }));

const t = messages.ask;
const SUGGESTIONS = ["روز اول کجا پارک کنم؟", "ناهار چه ساعتی است؟"];

describe("AskPazira", () => {
  beforeEach(() => {
    askPazira.mockReset();
  });

  it("answers a suggestion from the handbook, with its sources and the AI badge", async () => {
    askPazira.mockResolvedValue({
      ok: true,
      data: {
        answer: "پارکینگ طبقه‌ی منفی یک است.",
        found: true,
        ai: true,
        sources: [{ id: "hb_1", title: "راهنمای روز اول" }],
        passages: [],
      },
    });
    renderFa(<AskPazira suggestions={SUGGESTIONS} />);
    await userEvent.click(screen.getByRole("button", { name: SUGGESTIONS[0] }));
    await waitFor(() => expect(screen.getByText("پارکینگ طبقه‌ی منفی یک است.")).toBeInTheDocument());
    expect(askPazira).toHaveBeenCalledWith(SUGGESTIONS[0], "fa");
    expect(screen.getByText(t.aiBadge)).toBeInTheDocument();
    expect(screen.getByText("راهنمای روز اول")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: SUGGESTIONS[1] })).toBeNull();
    expect(screen.queryByText(t.askHr)).toBeNull();
  });

  it("shows the closest handbook passages as they are when no model answered", async () => {
    askPazira.mockResolvedValue({
      ok: true,
      data: {
        answer: null,
        found: true,
        ai: false,
        sources: [],
        passages: [{ title: "ناهار", text: "ناهار از ساعت ۱۲ تا ۱۴ سرو می‌شود." }],
      },
    });
    renderFa(<AskPazira suggestions={SUGGESTIONS} />);
    const box = screen.getByRole("textbox", { name: t.placeholder });
    await userEvent.type(box, "ناهار کی است؟");
    await userEvent.click(screen.getByRole("button", { name: new RegExp(t.submit) }));
    await waitFor(() => expect(screen.getByText(t.closest)).toBeInTheDocument());
    expect(screen.getByText("ناهار از ساعت ۱۲ تا ۱۴ سرو می‌شود.")).toBeInTheDocument();
    expect(screen.queryByText(t.aiBadge)).toBeNull();
    expect(screen.queryByText(t.sources)).toBeNull();
  });

  it("says so plainly when the handbook has nothing, and points to people ops", async () => {
    askPazira.mockResolvedValue({
      ok: true,
      data: { answer: null, found: false, ai: true, sources: [], passages: [] },
    });
    renderFa(<AskPazira suggestions={SUGGESTIONS} />);
    await userEvent.click(screen.getByRole("button", { name: SUGGESTIONS[1] }));
    await waitFor(() => expect(screen.getByText(t.notFound)).toBeInTheDocument());
    expect(screen.getByText(t.askHr)).toBeInTheDocument();
  });

  it("reports a failure and keeps the question so it can be sent again", async () => {
    askPazira.mockResolvedValueOnce({ ok: false, message: "سرویس در دسترس نیست" }).mockResolvedValueOnce({ ok: false });
    renderFa(<AskPazira suggestions={SUGGESTIONS} />);
    const box = screen.getByRole("textbox", { name: t.placeholder });
    const send = screen.getByRole("button", { name: new RegExp(t.submit) });
    expect(send).toBeDisabled();
    await userEvent.type(box, "آ");
    expect(send).toBeDisabled();
    await userEvent.type(box, "یا بیمه دارم؟");
    await userEvent.click(send);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("سرویس در دسترس نیست"));
    expect(box).toHaveValue("آیا بیمه دارم؟");
    await userEvent.click(screen.getByRole("button", { name: new RegExp(t.submit) }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(t.error));
    expect(askPazira).toHaveBeenCalledTimes(2);
  });
});
