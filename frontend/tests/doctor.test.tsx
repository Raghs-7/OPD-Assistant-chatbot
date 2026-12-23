import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { Portal } from "../src/features/team/Portal";
import type { Report } from "../src/features/doctor/api";

const fetcher = vi.fn<typeof fetch>();
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const access = () =>
  Response.json({
    role: "doctor",
    access_token: "visit-token",
    expires_in: 300,
  });
const ravi: Report = {
  id: "a",
  name: "Ravi",
  gender: "Male",
  age: 35,
  created_at: "2026-12-20T08:08:00Z",
  reviewed_at: null,
  urgent: false,
  urgent_reason: null,
  history: null,
  medications: "None",
  lifestyle: null,
  symptoms: [
    {
      name: "headache",
      frequency: "Frequently",
      frequency_detail: "3 times per week",
      severity: 7,
      duration: "three days",
      notes: "After exercise",
    },
    {
      name: "dizziness",
      frequency: null,
      frequency_detail: null,
      severity: null,
      duration: null,
      notes: null,
    },
  ],
};
const alert: Report = {
  ...ravi,
  id: "b",
  name: null,
  urgent: true,
  urgent_reason: "Sudden weakness",
  symptoms: [],
};

beforeEach(() => {
  fetcher.mockReset();
  vi.stubGlobal("fetch", fetcher);
  render(<Portal area="doctor" />);
});

async function signIn() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Username"), "doctor");
  await user.type(screen.getByLabelText("Password"), "sample");
  await user.click(button("Sign in"));
  return user;
}

test("failed sign-in clears credentials and cannot load the queue", async () => {
  fetcher.mockResolvedValueOnce(new Response(null, { status: 401 }));
  await signIn();
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Check your username",
  );
  expect(screen.getByLabelText("Password")).toHaveValue("");
  expect(fetcher).toHaveBeenCalledTimes(1);
});

test("urgent alerts appear first and search never shows an unrelated report", async () => {
  fetcher
    .mockResolvedValueOnce(access())
    .mockResolvedValueOnce(Response.json([ravi, alert]))
    .mockResolvedValueOnce(Response.json(alert))
    .mockResolvedValueOnce(Response.json(ravi));
  const user = await signIn();
  expect(await screen.findByRole("alert")).toHaveTextContent("Sudden weakness");
  expect(screen.getByRole("article")).toHaveTextContent("No symptoms recorded");
  expect(fetcher).toHaveBeenLastCalledWith(
    "/api/v1/reports/b",
    expect.objectContaining({
      headers: { Authorization: "Bearer visit-token" },
    }),
  );
  await user.type(screen.getByRole("searchbox"), "Ravi");
  expect(screen.queryByRole("article")).toBeNull();
  await user.click(button(/Ravi/));
  const report = within(await screen.findByRole("article"));
  expect(report.getByText(/13:38 IST/)).toBeVisible();
  expect(report.getByRole("row", { name: /headache/i })).toHaveTextContent(
    "3 times per week",
  );
  expect(report.getByRole("row", { name: /headache/i })).toHaveTextContent(
    "7/10",
  );
  expect(report.getByRole("row", { name: /dizziness/i })).not.toHaveTextContent(
    "7/10",
  );
  expect(report.getByText("After exercise")).toBeVisible();
});

test("marks a report reviewed and clears clinical data on logout", async () => {
  fetcher
    .mockResolvedValueOnce(access())
    .mockResolvedValueOnce(Response.json([ravi]))
    .mockResolvedValueOnce(Response.json(ravi))
    .mockResolvedValueOnce(
      Response.json({ ...ravi, reviewed_at: ravi.created_at }),
    )
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  const user = await signIn();
  await user.click(
    await screen.findByRole("button", { name: "Mark reviewed" }),
  );
  expect(await screen.findByText(/0 awaiting review/)).toBeVisible();
  expect(fetcher).toHaveBeenLastCalledWith(
    "/api/v1/reports/a/review",
    expect.objectContaining({ method: "POST" }),
  );
  expect(screen.queryByRole("button", { name: "Mark reviewed" })).toBeNull();
  await user.click(button("Sign out"));
  expect(fetcher).toHaveBeenLastCalledWith(
    "/api/v1/auth/logout",
    expect.objectContaining({ method: "POST" }),
  );
  expect(screen.queryByRole("article")).toBeNull();
  expect(localStorage.length + sessionStorage.length).toBe(0);
});

test("the handoff links each treatment response to its concern and keeps pending details separate", async () => {
  const report: Report = {
    ...ravi,
    symptoms: [],
    observations: [
      {
        kind: "description",
        text: "My fingers buzz.",
        concern: null,
        treatment: null,
      },
      {
        kind: "visit",
        text: "I saw a doctor twice",
        concern: null,
        treatment: null,
      },
      {
        kind: "response",
        text: "It lasted two hours",
        concern: "Buzzing",
        treatment: "An unknown tablet",
      },
      {
        kind: "recurrence",
        text: "It came back <b>yesterday</b>",
        concern: "Buzzing",
        treatment: null,
      },
    ],
    clarify: ["Exact tablet name"],
  };
  fetcher
    .mockResolvedValueOnce(access())
    .mockResolvedValueOnce(Response.json([ravi]))
    .mockResolvedValueOnce(Response.json(report));
  await signIn();
  const detail = within(await screen.findByRole("article"));
  expect(detail.queryByText(/No symptoms recorded/)).toBeNull();
  expect(detail.getByText("My fingers buzz.")).toBeVisible();
  expect(detail.getByText("I saw a doctor twice")).toBeVisible();
  expect(
    detail.getByText("It lasted two hours").closest("dd"),
  ).toHaveTextContent("Buzzing · An unknown tablet");
  expect(detail.getByText("It came back <b>yesterday</b>")).toBeVisible();
  expect(
    detail.getByRole("region", { name: "Clarify with the patient" }),
  ).toHaveTextContent("Exact tablet name");
  expect(
    screen.getByRole("complementary", { name: "Patient queue" }),
  ).not.toHaveTextContent("Exact tablet name");
});

test("expired PDF authorization returns to sign-in", async () => {
  fetcher
    .mockResolvedValueOnce(access())
    .mockResolvedValueOnce(Response.json([ravi]))
    .mockResolvedValueOnce(Response.json(ravi))
    .mockResolvedValueOnce(new Response(null, { status: 401 }));
  const user = await signIn();
  await user.click(await screen.findByRole("button", { name: "Download PDF" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "session has ended",
  );
  expect(document.body.textContent).not.toContain("After exercise");
  expect(fetcher).toHaveBeenLastCalledWith(
    "/api/v1/reports/a/pdf",
    expect.objectContaining({
      headers: { Authorization: "Bearer visit-token" },
    }),
  );
});

test("queue failure can be retried and is distinct from a successful empty queue", async () => {
  fetcher
    .mockResolvedValueOnce(access())
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce(Response.json([]));
  const user = await signIn();
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Unable to load reports",
  );
  await user.click(button("Refresh queue"));
  expect(await screen.findByText("No screenings yet")).toBeVisible();
});
