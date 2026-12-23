import { expect, test, type Page } from "@playwright/test";

async function begin(page: Page) {
  await page.goto("/");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Start screening" }).click();
  await expect(page.getByRole("log")).toContainText("in your own words");
}

async function answer(page: Page, text: string) {
  const input = page.getByRole("textbox", { name: "Your answer" });
  await expect(input).toBeEditable();
  await input.fill(text);
  const received = page.waitForResponse((r) =>
    r.url().endsWith("/api/v1/turns"),
  );
  await input.press("Enter");
  expect((await received).status()).toBe(200);
}

test("Ravi reviews and corrects a multi-symptom screening", async ({
  page,
}) => {
  await begin(page);
  await answer(page, "I have been having frequent headaches and dizziness.");
  for (const name of ["Rarely", "Occasionally", "Frequently", "All the time"])
    await expect(page.getByRole("button", { name, exact: true })).toBeVisible();
  await answer(page, "3 times per week");
  await page.getByRole("button", { name: "7", exact: true }).click();
  await expect(page.getByRole("log")).toContainText("When did your headache");
  for (const text of ["three days", "a few days", "4", "Occasionally"])
    await answer(page, text);
  await page.getByRole("button", { name: "Review now" }).click();
  const review = page.getByText(/Please check your answers/).last();
  await expect(review).toContainText(
    "Headache — Frequently, 3 times per week · severity 7/10",
  );
  await expect(review).toContainText(
    "Dizziness — Occasionally · severity 4/10",
  );
  await answer(page, "Actually my headache is a five");
  await expect(review).toContainText("severity 5/10");
  await page.getByRole("button", { name: "Confirm", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Screening complete" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Finish and clear chat" }).click();
  await expect(page.getByRole("checkbox")).not.toBeChecked();
  await expect(page.getByRole("log")).toHaveCount(0);
  await expect(page.getByText(/severity 5\/10/)).toHaveCount(0);
});

test("an unfamiliar description reaches review with a visit checklist", async ({
  page,
  context,
  baseURL,
}) => {
  await page.setViewportSize({ width: 375, height: 740 });
  await begin(page);
  const account =
    "My fingers feel like tiny bubbles are popping under the skin.";
  await answer(page, account + " I visited a clinic and took a tablet.");
  await page.getByRole("button", { name: "Review now" }).click();
  await expect(
    page.getByText(/Please check your answers/).last(),
  ).toContainText("tiny bubbles");
  const checklist = page.getByRole("region", {
    name: "What to bring to your visit",
  });
  await expect(checklist.getByRole("listitem").first()).toBeVisible();
  await page.getByRole("button", { name: "Confirm", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Screening complete" }),
  ).toBeVisible();
  await expect(checklist.getByRole("listitem").first()).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
  const password = process.env.OPD_DOCTOR_PASSWORD;
  if (password) {
    if (
      !baseURL ||
      !["127.0.0.1", "localhost"].includes(new URL(baseURL).hostname)
    ) {
      throw new Error("Use a local origin for the demo account.");
    }
    const doctor = await context.newPage();
    await doctor.goto("/doctor");
    await doctor.getByLabel("Username").fill("doctor");
    await doctor.getByLabel("Password").fill(password);
    await doctor.getByRole("button", { name: "Sign in" }).click();
    // Early review has no demographics. The newest routine report follows any urgent visits.
    const queue = doctor.getByRole("complementary", { name: "Patient queue" });
    await queue
      .getByRole("button", { name: /Name not recorded/ })
      .filter({ hasNotText: /Urgent|Reviewed/ })
      .first()
      .click();
    const report = doctor.getByRole("article", { name: "Screening report" });
    await expect(report).toContainText("tiny bubbles");
    await expect(report).toContainText("In the patient’s words");
    await expect(queue).not.toContainText("tiny bubbles");
    await doctor.getByRole("button", { name: "Sign out" }).click();
    await expect(report).toHaveCount(0);
    await doctor.close();
  }
  await page.getByRole("button", { name: "Withdraw consent" }).click();
  await page.getByRole("button", { name: "Withdraw and delete" }).click();
  await expect(checklist).toHaveCount(0);
});

test("urgent guidance interrupts intake on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 720 });
  await begin(page);
  await answer(page, "I have a headache");
  await answer(page, "It started suddenly");
  await expect(page.getByRole("alert")).toContainText(
    "Seek emergency care now",
  );
  await expect(page.getByRole("textbox")).toHaveCount(0);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
  await page.getByRole("button", { name: "Withdraw consent" }).click();
  await page.getByRole("button", { name: "Withdraw and delete" }).click();
  await expect(page.getByRole("status")).toContainText("Consent withdrawn");
  await expect(page.getByRole("log")).toHaveCount(0);
  await expect(page.getByRole("checkbox")).not.toBeChecked();
});

test("Hindi headache intake continues in English on mobile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 740 });
  await page.goto("/");
  await page.getByRole("combobox", { name: "Language" }).selectOption("hi");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "जाँच शुरू करें" }).click();
  const input = page.getByRole("textbox", { name: "आपका जवाब" });
  const log = page.getByRole("log");
  const symptom = "मुझे सिर दर्द हो रहा है।";
  await input.fill(symptom);
  await input.press("Enter");
  await expect(log).toContainText("कब");
  await expect(page.locator("html")).toHaveAttribute("lang", "hi");
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
  await input.fill("It's been three days now.");
  await input.press("Enter");
  await expect(log).toContainText("1 to 10");
  await expect(log).toContainText("headache");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(
    page.getByRole("button", { name: "7", exact: true }),
  ).toBeVisible();
  await page.getByRole("combobox", { name: "Language" }).selectOption("hi");
  await expect(page.locator("html")).toHaveAttribute("lang", "hi");
  await expect(page.getByText(symptom)).toHaveCount(1);
  await expect(
    page.getByRole("button", { name: "7", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "चैट समाप्त करें" }).click();
  await page.getByRole("button", { name: "समाप्त करें और हटाएँ" }).click();
  await expect(page.getByRole("status")).toContainText("सहमति वापस");
});
