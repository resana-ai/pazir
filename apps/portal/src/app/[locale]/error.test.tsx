import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { messages, renderFa } from "@/test-utils";
import ErrorPage from "./error";

describe("error page", () => {
  it("offers a retry and shows the support code", async () => {
    let retried = 0;
    renderFa(
      <ErrorPage error={Object.assign(new Error("x"), { digest: "abc123" })} retry={() => void (retried += 1)} />,
    );
    expect(screen.getByText("abc123")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: messages.errors.retry }));
    expect(retried).toBe(1);
  });
});
