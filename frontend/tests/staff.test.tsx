import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { Portal } from "../src/features/team/Portal";

const api = vi.fn<typeof fetch>();
const button = (name: string) => screen.getByRole("button", { name });
const auth = { Authorization: "Bearer session-token" };
const reportId = "aa1702ea-3b70-4eef-83a6-bd4fa39e23a5";
const activity = () =>
  Response.json({
    screenings: 7,
    reviews: 3,
    ratings: 4,
    average_rating: 4.25,
  });
const audit = () =>
  Response.json([
    {
      id: "a",
      at: "2026-12-20T08:10:00Z",
      role: "doctor",
      actor_id: "doctor-1",
      action: "report.read",
      record_id: reportId,
      outcome: "success",
    },
    {
      id: "b",
      at: "2026-12-20T08:12:00Z",
      role: "anonymous",
      actor_id: null,
      action: "login",
      record_id: null,
      outcome: "denied",
    },
  ]);
const noContent = () => new Response(null, { status: 204 });

beforeEach(() => {
  api.mockReset();
  vi.stubGlobal("fetch", api);
  render(<Portal area="staff" />);
});

async function signIn(role: string, ...responses: Response[]) {
  const user = userEvent.setup();
  api.mockResolvedValueOnce(
    Response.json({ role, access_token: "session-token", expires_in: 300 }),
  );
  for (const response of responses) api.mockResolvedValueOnce(response);
  await user.type(screen.getByLabelText("Username"), role);
  await user.type(screen.getByLabelText("Password"), "sample");
  await user.click(button("Sign in"));
  return user;
}

test("staff only fetch aggregate usage and cannot see audit or deletion controls", async () => {
  const user = await signIn("staff", activity());
  expect(await screen.findByText("4.3 / 5")).toBeVisible();
  expect(screen.getByText("Doctor reviews")).toBeVisible();
  expect(screen.queryByRole("table")).toBeNull();
  expect(screen.queryByLabelText("Report ID")).toBeNull();
  expect(api).toHaveBeenCalledTimes(2);
  expect(api).toHaveBeenLastCalledWith(
    "/api/v1/operations/usage",
    expect.objectContaining({ headers: auth }),
  );
  api.mockResolvedValueOnce(
    Response.json({
      screenings: 1,
      reviews: 0,
      ratings: 0,
      average_rating: null,
    }),
  );
  await user.click(button("Refresh activity"));
  expect(await screen.findByText("—")).toBeVisible();
  expect(screen.queryByText("4.3 / 5")).toBeNull();
});

test("a doctor arriving at staff sign-in is signed out before any activity request", async () => {
  await signIn("doctor", noContent());
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "does not have access",
  );
  expect(api).toHaveBeenCalledTimes(2);
  expect(api).toHaveBeenLastCalledWith(
    "/api/v1/auth/logout",
    expect.objectContaining({ headers: auth, method: "POST" }),
  );
  expect(screen.queryByText("Screenings")).toBeNull();
});

test("administrators see latest audit events first and must confirm a valid report ID", async () => {
  const user = await signIn("admin", activity(), audit());
  const log = await screen.findByRole("table");
  expect(api).toHaveBeenLastCalledWith(
    "/api/v1/operations/audit",
    expect.objectContaining({ headers: auth }),
  );
  expect(within(log).getAllByRole("row")[1]).toHaveTextContent("denied");
  expect(within(log).getByText(/13:42 IST/)).toBeVisible();
  const input = screen.getByLabelText("Report ID");
  await user.type(input, "bad-id");
  await user.click(button("Delete report"));
  expect(screen.getByRole("alert")).toHaveTextContent("UUID");
  await user.clear(input);
  await user.type(input, reportId);
  await user.click(button("Delete report"));
  expect(screen.getByRole("dialog")).toHaveTextContent(reportId);
  await user.click(button("Cancel"));
  expect(api).toHaveBeenCalledTimes(3);
  api
    .mockResolvedValueOnce(noContent())
    .mockResolvedValueOnce(activity())
    .mockResolvedValueOnce(Response.json([]));
  await user.click(button("Delete report"));
  await user.click(button("Confirm deletion"));
  expect(api).toHaveBeenNthCalledWith(
    4,
    "/api/v1/operations/reports/" + reportId,
    expect.objectContaining({ headers: auth, method: "DELETE" }),
  );
  expect(await screen.findByText("Report deleted.")).toBeVisible();
  expect(await screen.findByText("No activity recorded.")).toBeVisible();
  expect(input).toHaveValue("");
});

test("a failed deletion keeps the report ID and gives no success notice", async () => {
  const user = await signIn("admin", activity(), audit());
  const input = screen.getByLabelText("Report ID");
  await user.type(input, reportId);
  await user.click(button("Delete report"));
  api.mockResolvedValueOnce(new Response(null, { status: 404 }));
  await user.click(button("Confirm deletion"));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Report not found",
  );
  expect(screen.queryByText("Report deleted.")).toBeNull();
  expect(input).toHaveValue(reportId);
});

test("an expired session clears audit data on return to the dashboard", async () => {
  await signIn("admin", activity(), audit());
  expect(await screen.findByText(reportId)).toBeVisible();
  vi.spyOn(Date, "now").mockReturnValue(Date.now() + 301_000);
  act(() => {
    document.dispatchEvent(new Event("visibilitychange"));
  });
  expect(screen.getByRole("status")).toHaveTextContent("session has ended");
  expect(screen.queryByText(reportId)).toBeNull();
  expect(localStorage.length + sessionStorage.length).toBe(0);
});

test("a delayed authorization failure cannot sign out the next user", async () => {
  const user = await signIn("staff", activity());
  let resolve!: (response: Response) => void;
  api
    .mockReturnValueOnce(
      new Promise<Response>((accept) => {
        resolve = accept;
      }),
    )
    .mockResolvedValueOnce(noContent());
  await user.click(button("Refresh activity"));
  await user.click(button("Sign out"));
  await signIn("admin", activity(), audit());
  expect(await screen.findByText(reportId)).toBeVisible();
  await act(async () => {
    resolve(new Response(null, { status: 401 }));
  });
  expect(screen.getByText("Admin dashboard")).toBeVisible();
});
