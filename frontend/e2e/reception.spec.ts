import { expect, test } from "@playwright/test";

test("a patient reserves a slot, staff move the appointment, and the patient confirms again", async ({
  page,
  baseURL,
  context,
}) => {
  const password = process.env.OPD_STAFF_PASSWORD;
  test.skip(!password, "Requires a generated staff password.");
  if (
    !password ||
    !baseURL ||
    !["localhost", "127.0.0.1"].includes(new URL(baseURL).hostname)
  )
    throw new Error("Use local test credentials only.");
  await page.setViewportSize({ width: 320, height: 650 });
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await page.goto("/");
  await click("Reception");
  await page.getByText("Where is Neurology?").click();
  await expect(page.getByText(/Room 204/)).toBeVisible();
  await page.getByText("How long is the wait?").click();
  await expect(page.getByText(/20–30 minutes/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Reserve" })).toHaveCount(0);
  await click("Close");
  await page.getByRole("checkbox").check();
  await click("Start screening");
  const answer = page.getByRole("textbox", { name: "Your answer" });
  await answer.fill("dizziness");
  await click("Reception");
  await page
    .getByRole("combobox", { name: "Choose a time" })
    .selectOption({ index: 1 });
  await click("Reserve");
  await expect(page.getByText("Pending confirmation")).toBeVisible();
  const ref = await page.getByText(/^OPD-/).innerText();
  const previous = await page.locator("time").innerText();
  expect(previous).toContain("IST");
  await click("Confirm appointment");
  await expect(page.getByText("Confirmed", { exact: true })).toBeVisible();
  expect(
    await page
      .getByRole("dialog")
      .evaluate((element) => element.scrollWidth - element.clientWidth),
  ).toBeLessThanOrEqual(1);
  await click("Close");
  await expect(answer).toHaveValue("dizziness");
  const team = await context.newPage();
  await team.goto("/staff");
  await team.getByLabel("Username").fill("staff");
  await team.getByLabel("Password").fill(password);
  await team.getByRole("button", { name: "Sign in" }).click();
  await team.getByRole("button", { name: "Appointments" }).click();
  const booking = team.locator(".booking").filter({ hasText: ref });
  await booking.getByRole("button", { name: "Reschedule" }).click();
  await booking.getByRole("combobox").selectOption({ index: 1 });
  await booking.getByRole("button", { name: "Change time" }).click();
  await expect(booking).toContainText("Pending confirmation");
  const moved = await booking.locator("time").innerText();
  expect(moved).not.toBe(previous);
  await team.getByRole("button", { name: "Close" }).click();
  await team.getByRole("button", { name: "Sign out" }).click();
  await click("Reception");
  await expect(page.locator("time")).toHaveText(moved);
  await click("Confirm appointment");
  await expect(page.getByText("Confirmed", { exact: true })).toBeVisible();
  await click("Close");
  await click("End chat");
  await click("End and clear");
  await expect(page.getByRole("status")).toContainText("Consent withdrawn");
});
