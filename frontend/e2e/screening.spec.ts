import { expect, test, type Page } from "@playwright/test";

async function begin(page: Page) {
  await page.goto("/");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Start screening" }).click();
  await expect(page.getByRole("log")).toContainText("What symptoms");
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
  for (const text of [
    "three days",
    "After exercise",
    "a few days",
    "4",
    "Occasionally",
    "No",
    "No",
    "Ravi",
    "35",
    "Male",
    "None",
    "None",
    "Skip",
  ])
    await answer(page, text);
  const review = page.getByText(/Please check your answers/).last();
  await expect(review).toContainText(
    "Headache — Frequently, 3 times per week · severity 7/10",
  );
  await expect(review).toContainText(
    "Dizziness — Occasionally · severity 4/10",
  );
  await expect(review).toContainText("After exercise");
  await answer(page, "Actually my headache is a five");
  await expect(review).toContainText("severity 5/10");
  await page.getByRole("button", { name: "Confirm", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Screening complete" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Finish and clear chat" }).click();
  await expect(page.getByRole("checkbox")).not.toBeChecked();
  await expect(page.getByText("Ravi")).toHaveCount(0);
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
