import { expect, test } from "@playwright/test";

for (const role of ["staff", "admin"] as const) {
  test(`the ${role} dashboard limits access to the appropriate tools`, async ({
    page,
    baseURL,
  }) => {
    const password =
      role === "admin"
        ? process.env.OPD_ADMIN_PASSWORD
        : process.env.OPD_STAFF_PASSWORD;
    test.skip(!password, "Requires the generated demo account password.");
    if (
      !password ||
      !baseURL ||
      !["127.0.0.1", "localhost"].includes(new URL(baseURL).hostname)
    ) {
      throw new Error("Use a local test origin with demo credentials.");
    }
    const requests: string[] = [];
    page.on("request", (request) => {
      const path = new URL(request.url()).pathname;
      if (path.startsWith("/api/v1/")) requests.push(path);
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Team" }).click();
    await page.getByRole("link", { name: "Staff and admin sign-in" }).click();
    await page.getByLabel("Username").fill(role);
    await page.getByLabel("Password").fill(password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByText("Average rating")).toBeVisible();
    await expect(
      page.getByRole("heading", {
        name: role === "admin" ? "Admin dashboard" : "Staff dashboard",
      }),
    ).toBeVisible();
    const log = page.getByRole("region", { name: "Audit entries" });
    if (role === "admin") {
      await expect(
        log
          .getByRole("row")
          .filter({ hasText: /admin.*login.*success/i })
          .first(),
      ).toBeVisible();
      await expect(
        page.getByRole("button", { name: "Delete report" }),
      ).toBeDisabled();
      await page.setViewportSize({ width: 375, height: 740 });
      await expect(log).toBeVisible();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(375);
    } else {
      await expect(log).toHaveCount(0);
      await expect(page.getByLabel("Report ID")).toHaveCount(0);
      expect(requests).not.toContain("/api/v1/operations/audit");
    }
    expect(requests.some((path) => path.startsWith("/api/v1/reports"))).toBe(
      false,
    );
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByLabel("Password")).toBeVisible();
    await expect(page.getByText("Average rating")).toHaveCount(0);
    await expect(log).toHaveCount(0);
  });
}
