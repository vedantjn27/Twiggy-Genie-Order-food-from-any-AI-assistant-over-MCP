import { test, expect } from "@playwright/test";
test("choose a cuisine and keep a draft through sign-in", async ({
  page,
}, info) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/genie");
  const check = async (name: string) => {
    await page.evaluate(async () => {
      await document.fonts.ready;
    });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(info.project.use.viewport!.width);
    await page.screenshot({
      path: ".tmp/screens/" + info.project.name + "-" + name + ".png",
      animations: "disabled",
    });
  };
  await check("genie");
  await page.getByRole("link", { name: "Explore", exact: true }).click();
  const cuisine = page.getByRole("link", { name: /Biryani/ });
  await expect(cuisine).toBeVisible();
  await page.locator("img").evaluateAll(async (images) => {
    await Promise.all(
      images.map((e) => {
        const img = e as HTMLImageElement;
        img.loading = "eager";
        return img.decode();
      }),
    );
  });
  await check("explore");
  await cuisine.click();
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Preferences", exact: true }).click();
  await page.getByLabel("Diet").selectOption("veg");
  await page.getByLabel("Budget (₹)").fill("300");
  await page.getByText("peanut", { exact: true }).click();
  await check("preferences");
  await page.getByRole("button", { name: "Apply to request" }).click();
  await page.getByLabel("Tell Genie what you feel like eating").fill("Biryani");
  await page.getByRole("button", { name: "Log in to ask Genie" }).click();
  await page.getByRole("link", { name: "Genie", exact: true }).click();
  await expect(
    page.getByLabel("Tell Genie what you feel like eating"),
  ).toHaveValue("Biryani");
  expect(errors).toEqual([]);
});
test("recover when cuisines are temporarily unavailable", async ({ page }) => {
  await page.route("**/api/meta", (route) => route.fulfill({ status: 503 }));
  await page.goto("/explore");
  await expect(page.getByRole("alert")).toBeVisible();
  await page.unroute("**/api/meta");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("link", { name: /Biryani/ })).toBeVisible();
});
