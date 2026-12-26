import { fireEvent, render, screen } from "@testing-library/react";
import { Activity } from "react";
import { expect, it } from "vitest";
import { BoardFilters } from "./board-filters";

it("restores the committed query when a cached filter page becomes visible again", () => {
  const page = (mode: "visible" | "hidden") => (
    <Activity mode={mode}>
      <BoardFilters selection="{}">
        <input type="search" name="q" defaultValue="" />
      </BoardFilters>
    </Activity>
  );
  const { rerender } = render(page("visible"));
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Delta" } });
  expect(screen.getByRole("searchbox")).toHaveValue("Delta");
  rerender(page("hidden"));
  rerender(page("visible"));
  expect(screen.getByRole("searchbox")).toHaveValue("");
});
