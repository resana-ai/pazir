import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { renderEn, renderFa } from "@/test-utils";
import { CompanionSettings } from "./companion-settings";

const core = "http://localhost:8080";
const assigned = {
  id: "one",
  name: "Design station",
  online: true,
  browser: "Firefox",
  version: "125",
  user_name: "Project owner",
  last_seen_at: null,
};
const offline = {
  id: "two",
  name: "Kitchen",
  online: false,
  browser: "Edge",
  version: null,
  user_name: "Operator",
  last_seen_at: new Date(Date.now() - 4_000_000).toISOString(),
};
const t = en.companion;

function listing(all = [assigned, offline]) {
  return Response.json({
    items: all,
    status: { devices: all.length, open_tasks: 2, online: all.filter((x) => x.online).length },
  });
}

function hello(paired: boolean) {
  act(() => {
    window.dispatchEvent(
      new MessageEvent("message", {
        source: window,
        origin: window.location.origin,
        data: { source: "resana-overlay", type: "hello", paired, version: "2.1" },
      }),
    );
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("renders a manager's device status and reloads after an intentional disconnect", async () => {
  const send = vi
    .fn()
    .mockResolvedValueOnce(listing())
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(listing([]));
  vi.stubGlobal("fetch", send);
  renderEn(<CompanionSettings coreUrl={core} manager />);
  expect(await screen.findByText(assigned.name)).toBeVisible();
  expect(screen.getByText(/Project owner/)).toHaveTextContent("Firefox 125");
  expect(screen.getByText(/Operator/)).toHaveTextContent("Edge");
  expect(screen.getByText(t.online)).toBeVisible();
  expect(screen.getByText(t.offline)).toBeVisible();
  expect(screen.getByRole("link", { name: t.servicesManage })).toHaveAttribute("href", core + "/integrations");
  expect(screen.getByRole("link", { name: t.servicesManage })).toHaveAttribute("rel", "noreferrer");
  const first = screen.getAllByRole("button", { name: t.unpair })[0];
  if (!first) throw new Error("Missing device action");
  fireEvent.click(first);
  expect(await screen.findByText(t.none)).toBeVisible();
  expect(send).toHaveBeenNthCalledWith(2, "/api/companion/devices/one", expect.objectContaining({ method: "DELETE" }));
  expect(screen.getByText("Design station is disconnected")).toBeVisible();
});

it("shows Persian recovery and no manager labels to an individual", async () => {
  const send = vi
    .fn()
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(listing());
  vi.stubGlobal("fetch", send);
  const copy = fa.companion;
  renderFa(<CompanionSettings coreUrl={core} manager={false} />);
  expect(await screen.findByText(copy.unreachable)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: copy.refresh }));
  expect(await screen.findByText(assigned.name)).toBeVisible();
  expect(screen.queryByText(copy.unreachable)).toBeNull();
  expect(screen.queryByText(/Project owner|Operator/)).toBeNull();
  hello(true);
  expect(screen.getByText(copy.pairedHere)).toBeVisible();
  expect(screen.queryByRole("button", { name: copy.pair })).toBeNull();
  expect(send).toHaveBeenCalledTimes(2);
});

it("keeps an explicit confirmation pending until the new device appears", async () => {
  const held = { code: "test-only", expires_at: new Date(Date.now() + 90_000).toISOString() };
  const send = vi
    .fn()
    .mockResolvedValueOnce(listing([]))
    .mockResolvedValueOnce(Response.json(held))
    .mockResolvedValueOnce(listing([]))
    .mockImplementation(async () => listing([assigned]));
  const post = vi.spyOn(window, "postMessage");
  vi.stubGlobal("fetch", send);
  renderEn(<CompanionSettings coreUrl={core} manager={false} />);
  expect(await screen.findByText(t.none)).toBeVisible();
  const pair = screen.getByRole("button", { name: t.pair });
  expect(pair).toBeDisabled();
  hello(false);
  expect(screen.getByText("Version 2.1")).toBeVisible();
  expect(send).toHaveBeenCalledOnce();
  fireEvent.click(pair);
  expect(await screen.findByText(t.confirmTitle)).toBeVisible();
  expect(screen.getByText(t.confirmBody)).toBeVisible();
  expect(pair).toBeDisabled();
  expect(send).toHaveBeenNthCalledWith(
    2,
    "/api/companion/pairings",
    expect.objectContaining({ method: "POST", body: "{}" }),
  );
  expect(post).toHaveBeenCalledWith(
    { source: "resana-web", type: "pair", core, code: held.code },
    window.location.origin,
  );
  await waitFor(() => expect(send).toHaveBeenCalledTimes(3));
  fireEvent.click(screen.getByRole("button", { name: t.refresh }));
  expect(await screen.findByText(t.pairedBody)).toBeVisible();
  expect(screen.queryByText(held.code)).toBeNull();
  expect(screen.getByText(assigned.name)).toBeVisible();
});

it("retains the existing device and a retry after an unsuccessful change", async () => {
  const send = vi
    .fn()
    .mockResolvedValueOnce(listing([offline]))
    .mockResolvedValueOnce(Response.json({ title: "Still in use" }, { status: 409 }))
    .mockResolvedValueOnce(Response.json({ detail: "Changes paused" }, { status: 503 }));
  vi.stubGlobal("fetch", send);
  renderEn(<CompanionSettings coreUrl={core} manager />);
  expect(await screen.findByText(offline.name)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: t.unpair }));
  expect(await screen.findByText("Still in use")).toBeVisible();
  expect(screen.getByText(offline.name)).toBeVisible();
  hello(false);
  const pair = screen.getByRole("button", { name: t.pair });
  fireEvent.click(pair);
  expect(await screen.findByText(/Changes paused/)).toBeVisible();
  expect(pair).toBeEnabled();
  expect(screen.queryByText(t.confirmTitle)).toBeNull();
});
