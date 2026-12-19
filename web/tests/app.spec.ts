import { expect, test } from "@playwright/test";
import type { Locator, Page } from "@playwright/test";
import { readFileSync } from "node:fs";

const title = "Gajar ka halwa (sample data)";
const live = "http://127.0.0.1:4174";
const sample = JSON.parse(readFileSync(new URL("../src/lib/fixture.json", import.meta.url), "utf8"));

test("keyboard navigation opens the sample and cooks step by step", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();

  await page.getByRole("link", { name: "Open the sample recipe" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await page.getByRole("link", { name: "Cook along" }).click();
  await expect(page.getByText("Step 1 of 5")).toBeVisible();
  await expect(page.getByRole("button", { name: "Previous" })).toBeDisabled();
  await page.getByRole("button", { name: "Next step" }).click();
  await page.getByRole("button", { name: "Start 5 min timer" }).click();
  await expect(page.getByRole("timer")).toHaveText(/^(5:00|4:59)$/);
  await page.getByRole("button", { name: "2×" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("6–8 cups carrot");
  await page.reload();
  await expect(page.getByText("Step 2 of 5")).toBeVisible();
  await expect(page.getByRole("timer")).toHaveText(/^4:5/);
  for (let n = 0; n < 3; n += 1) await page.getByRole("button", { name: "Next step" }).click();
  await page.getByRole("button", { name: "Finish cooking" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Taste it");
  await page.getByRole("link", { name: "Back to recipe" }).first().click();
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
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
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
    await expect(page.getByRole("status", { name: "Loading recipe" })).toBeVisible();
  } finally {
    releaseFixture();
  }
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
});

test("fixture mode can be turned off without showing sample data as live", async ({ page }) => {
  await page.goto(`${live}/recipes/my-own`);
  await expect(page.getByRole("alert")).toContainText("Recipe service isn’t connected");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByRole("heading", { name: title })).toHaveCount(0);
  await page.goto(`${live}/recipes/sample`); // the sample is labelled as one, and needs no account
  await expect(page.getByText("This is a sample with an illustrated video.")).toBeVisible();
});

test("the sample shows evidence and search, and a change stays in the tab", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/recipes/sample");
  await page.getByRole("searchbox").fill("doodh");
  await expect(page.locator(".line:not(.dim)")).toHaveCount(1);
  for (const heading of ["Get ready", "Cook", "Her way", "If something goes wrong"]) {
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
  }
  await expect(page.getByText("This isn’t the whole dish.")).toBeVisible();
  await expect(page.getByText("Kitchen help, not from her")).toBeVisible();
  await page.getByRole("button", { name: "2 tbsp ghee" }).press("Enter");
  const sheet = page.getByRole("dialog", { name: "ghee" });
  await expect(sheet).toContainText("do chammach ghee");
  await sheet.getByLabel("Amount").fill("3");
  await sheet.getByRole("button", { name: "Save 3 tbsp" }).click();
  await expect(sheet.getByRole("status")).toContainText("Saved");
  await page.keyboard.press("Escape");
  await expect(sheet).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("button", { name: "3 tbsp ghee" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
});

test("dragging puts a missed ingredient into the recipe and moves one that is in the wrong place", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/recipes/sample");
  const strip = page.locator(".strip");
  const drag = async (from: Locator, share: number, down: number) => {
    await from.scrollIntoViewIfNeeded();
    const [a, b] = [(await from.boundingBox())!, (await strip.boundingBox())!];
    await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2);
    await page.mouse.down();
    await page.mouse.move(b.x + b.width * share, down ? b.y + b.height / 2 : a.y + a.height / 2, { steps: 8 });
  };
  await drag(page.getByRole("button", { name: "Add khoya to the recipe" }), 0.62, 1);
  await expect(page.getByText("It went in here")).toBeVisible();
  await page.mouse.up();
  await expect(page.locator(".line h3", { hasText: "khoya" })).toBeVisible();

  const carrot = page.getByRole("button", { name: /carrot goes in at/ });
  const before = await carrot.getAttribute("aria-label");
  await drag(carrot, 0.5, 0);
  await page.mouse.up();
  await expect(carrot).toHaveAccessibleName(/1:0\d$/);
  await page.getByRole("button", { name: "Undo" }).first().click();
  await expect(carrot).toHaveAttribute("aria-label", before!);
});

test("the theme follows the device until someone chooses, and the choice stays", async ({ page }) => {
  const paper = () => page.evaluate(() => getComputedStyle(document.documentElement).backgroundColor);
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  const light = await paper();
  await page.getByRole("button", { name: "Use the dark theme" }).click();
  await expect.poll(paper).not.toBe(light);
  await page.reload();
  expect(await paper()).not.toBe(light);
  await page.getByRole("button", { name: "Use the light theme" }).click();
  await expect.poll(paper).toBe(light);
});

test("the start page cooks as it scrolls, and shows everything at once when motion is unwanted", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".pan-canvas.ready")).toBeVisible();
  const shown = page.locator(".beat.on");
  await expect(shown).toContainText("Her hands know how much.");
  await page.evaluate(() => scrollTo(0, innerHeight * 1.3));
  await expect(shown).toContainText("thoda sa");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.reload();
  await expect(shown).toHaveCount(5);
  await expect(page.locator(".pan-canvas")).toHaveCount(0);
});

/** Pretends to be the API at the edge of the browser, so errors can be staged. */
async function stage(page: Page, edit: (body: { version: number; key: string }, count: number) => { status: number; json: unknown } | "lost") {
  const story = { ...sample, read_only: null };
  let count = 0;
  await page.route("**/src/lib/api.ts*", async (route) => { // point the app at a fake address, without sign-in
    const response = await route.fetch();
    const text = (await response.text()).replace(/export const localApi = [^;]+;/, `export const localApi = "${live}/fake";`);
    await route.fulfill({ response, body: text });
  });
  await page.route("**/fake/**", async (route) => {
    const url = route.request().url();
    if (url.endsWith("/edits")) {
      const result = edit(route.request().postDataJSON(), count += 1);
      return result === "lost" ? route.abort() : route.fulfill(result);
    }
    return route.fulfill({ json: url.endsWith("/story") ? story : { status: "READY", title: story.title } });
  });
  await page.goto(`${live}/recipes/one`);
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  return story;
}

async function changeGhee(page: Page) {
  await page.getByRole("button", { name: "2 tbsp ghee" }).click();
  const sheet = page.getByRole("dialog", { name: "ghee" });
  await sheet.getByLabel("Amount").fill("2 1/2");
  await sheet.getByRole("button", { name: "Save 2½ tbsp" }).click();
  return sheet;
}

test("a change that cannot be saved goes back, keeps what was typed and can be sent again", async ({ page }) => {
  const keys: string[] = [];
  await stage(page, ({ key }) => { keys.push(key); return "lost"; });
  const sheet = await changeGhee(page);
  await expect(sheet.locator("strong").first()).toHaveText("2½ tbsp"); // shown before the server answers
  await expect(sheet.getByRole("status")).toContainText("isn’t saved yet");
  await expect(sheet.locator("strong").first()).toHaveText("2 tbsp");
  await expect(sheet.getByLabel("Amount")).toHaveValue("2 1/2");
  await expect(sheet.getByRole("button", { name: "Try again" })).toBeVisible();
  expect(keys).toHaveLength(3);
  expect(new Set(keys).size).toBe(1);
});

test("a change made elsewhere shows the latest recipe and offers the edit again", async ({ page }) => {
  const versions: number[] = [];
  const latest = { ...sample, read_only: null, version: 7, title: "Changed elsewhere" };
  await stage(page, ({ version }) => {
    versions.push(version);
    return versions.length === 1
      ? { status: 409, json: { message: "This recipe changed on another device.", story: latest } }
      : { status: 200, json: { ...latest, version: 8 } };
  });
  const sheet = await changeGhee(page);
  await expect(sheet.getByRole("status")).toContainText("another device");
  await sheet.getByRole("button", { name: "Try again" }).click();
  await expect(sheet.getByRole("status")).toContainText("Saved");
  expect(versions).toEqual([sample.version, 7]);
});

test("the box proposes a fix, and only a tap applies it", async ({ page }) => {
  const sent: object[] = [];
  const change = { op: "set_amount", item_id: "i1", low: 3, high: 3, unit: "tbsp" };
  await stage(page, (body) => { sent.push(body); return { status: 200, json: { ...sample, read_only: null, version: 1 } }; });
  await page.route("**/ask", (route) => route.fulfill({
    json: { kind: "change", text: "ghee: 3 tbsp", source: "recipe", moments: [], change },
  }));
  await page.getByRole("searchbox").fill("ghee was 3 tbsp");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Save this change? ghee: 3 tbsp")).toBeVisible();
  expect(sent).toHaveLength(0);
  await page.getByRole("button", { name: "Yes, save it" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Saved" })).toBeVisible();
  expect(sent).toMatchObject([{ action: "correct", correction: change }]);
  await expect(page.getByRole("searchbox")).toHaveValue("");
});
