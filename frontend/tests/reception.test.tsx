import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { authorized } from "../src/api/team";
import { Appointments } from "../src/features/reception/Appointments";
import { Notifications } from "../src/features/kiosk/Notifications";
import { Kiosk } from "../src/features/kiosk/Kiosk";

test("public Hindi guide requires no patient information", async () => {
  const user = userEvent.setup();
  const fetch = vi.fn<typeof window.fetch>().mockResolvedValueOnce(
    Response.json({
      items: [{ id: "wait", question: "इंतज़ार?", answer: "20 मिनट" }],
    }),
  );
  vi.stubGlobal("fetch", fetch);
  render(<Kiosk />);
  await user.selectOptions(screen.getByRole("combobox"), "hi");
  await user.click(screen.getByRole("button", { name: "रिसेप्शन" }));
  await user.click(await screen.findByText("इंतज़ार?"));
  expect(screen.getByText("20 मिनट")).toBeVisible();
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([
    "/api/v1/reception?language=hi",
  ]);
  expect(fetch.mock.calls[0]?.[1]?.headers).toBeUndefined();
});

test("a slot conflict reloads the current schedule with no stale booking", async () => {
  const user = userEvent.setup();
  const initial = "2026-12-20T04:30:00Z";
  const next = "2026-12-20T05:00:00Z";
  const fetch = vi
    .fn<typeof window.fetch>()
    .mockResolvedValueOnce(
      Response.json({ appointment: null, slots: [initial] }),
    )
    .mockResolvedValueOnce(new Response(null, { status: 409 }))
    .mockResolvedValueOnce(Response.json({ appointment: null, slots: [next] }));
  vi.stubGlobal("fetch", fetch);
  render(<Appointments api={authorized("demo", () => {})} />);
  await user.selectOptions(await screen.findByRole("combobox"), initial);
  await user.click(screen.getByRole("button", { name: "Reserve" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "schedule changed",
  );
  expect(
    await screen.findByRole("option", { name: /10:30 IST/ }),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Reserve" })).toBeDisabled();
  expect(fetch).toHaveBeenCalledTimes(3);
});

test("notification consent is channel-specific and never sends patient details", async () => {
  const user = userEvent.setup();
  const fetch = vi
    .fn<typeof window.fetch>()
    .mockResolvedValueOnce(Response.json({ channels: ["email", "whatsapp"] }))
    .mockResolvedValueOnce(
      Response.json({ status: "accepted" }, { status: 202 }),
    )
    .mockResolvedValueOnce(new Response(null, { status: 502 }));
  vi.stubGlobal("fetch", fetch);
  render(<Notifications token="sample" language="en" />);
  const email = await screen.findByRole("button", { name: "Email demo inbox" });
  expect(fetch).toHaveBeenCalledTimes(1);
  await user.click(email);
  await waitFor(() => expect(email).toBeDisabled());
  expect(screen.getByRole("status")).toHaveTextContent("Request accepted");
  expect(fetch.mock.calls[1]?.[1]?.body).toEqual(
    '{"channel":"email","consent":true}',
  );
  await user.click(
    screen.getByRole("button", { name: "Notify demo WhatsApp" }),
  );
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Delivery is unconfirmed",
  );
  expect(fetch.mock.calls[2]?.[1]?.body).toEqual(
    '{"channel":"whatsapp","consent":true}',
  );
});
