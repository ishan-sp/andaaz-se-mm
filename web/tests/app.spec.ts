import { expect, test } from "@playwright/test";

test("keyboard navigation opens the sample and cooks step by step", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();

  await page.getByRole("link", { name: "Open the sample recipe" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Gajar ka halwa (sample data)" })).toBeVisible();
  await expect(page.getByText("Unknown", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Cook along" }).click();
  await expect(page.getByText("Step 1 of 3")).toBeVisible();
  await expect(page.getByRole("button", { name: "Previous" })).toBeDisabled();
  await page.getByRole("button", { name: "Start timer" }).click();
  await expect(page.getByRole("timer")).toHaveText("5:00");
  await page.getByRole("button", { name: "Next step" }).click();
  await expect(page.getByText("Step 2 of 3")).toBeVisible();
  await expect(page.getByRole("timer")).toHaveCount(0);
  await expect(page.getByText(/No pool of milk/)).toBeVisible();
  await page.getByRole("button", { name: "Next step" }).click();
  await page.getByRole("link", { name: "Back to recipe", exact: true }).click();
  await expect(page).toHaveURL(/\/recipes\/sample$/);
});

test("the 360 px recording form requires a video, language and consent", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/new");
  const submit = page.getByRole("button", { name: "Continue to sample recipe" });
  await expect(submit).toBeDisabled();
  await page.getByLabel("Cooking video").setInputFiles({
    name: "halwa.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.from("test file"),
  });
  await page.getByLabel("Recipe title").fill("Our winter halwa");
  await page.getByLabel("Hindi", { exact: true }).uncheck();
  await page.getByLabel("English", { exact: true }).uncheck();
  await page.getByRole("checkbox", { name: /agreed/ }).check();
  await expect(submit).toBeDisabled();
  await page.getByLabel("Hindi", { exact: true }).check();
  await expect(submit).toBeEnabled();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
  await submit.click();
  await expect(page.getByRole("heading", { name: "Gajar ka halwa (sample data)" })).toBeVisible();
  await expect(page.getByText(/Your video was not uploaded/)).toBeVisible();
});

test("recipe states have distinct messages and working recovery", async ({ page }) => {
  await page.goto("/recipes/sample-processing");
  await expect(page.getByRole("status")).toContainText("Preparing the recipe");
  await page.goto("/recipes/sample-failed");
  await expect(page.getByRole("alert")).toContainText("The recipe couldn’t be prepared");
  await page.getByRole("link", { name: "Choose another recording" }).click();
  await expect(page).toHaveURL(/\/new$/);
  await page.goto("/recipes/missing");
  await expect(page.getByRole("heading", { name: "Recipe not found" })).toBeVisible();
});

test("a pending fixture shows a loading message before the recipe", async ({ page }) => {
  let releaseFixture!: () => void;
  const ready = new Promise<void>((resolve) => { releaseFixture = resolve; });
  await page.route("**/src/lib/fixture.json*", async (route) => {
    await ready;
    await route.continue();
  });
  await page.goto("/recipes/sample");
  try {
    await expect(page.getByRole("status")).toContainText("Loading recipe");
  } finally {
    releaseFixture();
  }
  await expect(page.getByRole("heading", { name: "Gajar ka halwa (sample data)" })).toBeVisible();
});

test("fixture mode can be turned off without showing sample data as live", async ({ page }) => {
  await page.goto("http://127.0.0.1:4174/recipes/sample");
  await expect(page.getByRole("alert")).toContainText("Recipe service isn’t connected");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Gajar ka halwa (sample data)" })).toHaveCount(0);
});

test("Ask Dadi confirms an amount and updates the recipe", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/recipes/sample");
  const card = page.getByRole("form", { name: "How much cardamom did she add here?" });
  await expect(card.getByRole("button", { name: "Save amount" })).toBeDisabled();
  await card.getByLabel("Amount", { exact: true }).fill("1");
  await card.getByLabel("Up to (optional)").fill("2");
  await card.getByRole("button", { name: "pinch" }).click();
  await expect(card.getByLabel("Unit", { exact: true })).toHaveValue("pinch");
  await card.getByRole("button", { name: "Save amount" }).click();
  await expect(page.getByRole("status")).toContainText("Amount confirmed");
  const cardamom = page.getByRole("term").filter({ hasText: "cardamom" }).locator("..");
  await expect(cardamom).toContainText("1–2 pinch");
  await expect(cardamom).toContainText("Confirmed");
  await expect(card).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
});
