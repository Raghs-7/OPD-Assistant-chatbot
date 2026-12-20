import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

test("a doctor reviews an urgent visit and downloads a report", async ({
  page,
  request,
  baseURL,
}) => {
  const password = process.env.OPD_DOCTOR_PASSWORD;
  if (
    !password ||
    !baseURL ||
    !["127.0.0.1", "localhost"].includes(new URL(baseURL).hostname)
  ) {
    throw new Error(
      "Use a local test origin and the generated demo doctor password.",
    );
  }
  const start = await request.post("/api/v1/sessions", {
    data: { consent: true },
  });
  expect(start.status()).toBe(201);
  const headers = { Authorization: "Bearer " + (await start.json()).token };
  const reason = "I suddenly have slurred speech";
  const turn = await request.post("/api/v1/turns", {
    headers,
    data: { text: reason, turn_id: randomUUID() },
  });
  expect((await turn.json()).urgent).toBe(true);
  await request.delete("/api/v1/sessions", { headers });
  await page.goto("/doctor");
  await page.getByLabel("Username").fill("doctor");
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  const report = page.getByRole("article", { name: "Screening report" });
  await expect(report.getByRole("alert")).toContainText(reason);
  const download = page.waitForEvent("download");
  await report.getByRole("button", { name: "Download PDF" }).click();
  const pdf = await download;
  expect(pdf.suggestedFilename()).toMatch(/\.pdf$/);
  expect(await pdf.failure()).toBeNull();
  await report.getByRole("button", { name: "Mark reviewed" }).click();
  await expect(report.getByRole("status")).toContainText("Reviewed");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByLabel("Password")).toBeVisible();
  await expect(report).toHaveCount(0);
});
