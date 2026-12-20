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

  await page.getByRole("link", { name: "See an example" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Example recipes" })).toBeVisible();
  await page.getByRole("link", { name: /Gajar ka halwa/ }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await page.getByRole("link", { name: "Start cooking" }).first().click();
  await expect(page.getByText("Step 1 of 5")).toBeVisible();
  await expect(page.getByRole("button", { name: "Previous" })).toBeDisabled();
  await page.getByRole("button", { name: "Next step" }).click();
  await page.getByRole("button", { name: "Start 5 min timer" }).click();
  await expect(page.getByRole("timer")).toHaveText(/^(5:00|4:59)$/);
  await page.reload();
  await expect(page.getByText("Step 2 of 5")).toBeVisible();
  await expect(page.getByRole("timer")).toHaveText(/^4:5/);
  for (let n = 0; n < 3; n += 1) await page.getByRole("button", { name: "Next step" }).click();
  await page.getByRole("button", { name: "Finish cooking" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Taste it");
  await page.getByRole("link", { name: "Back to recipe" }).first().click();
  await expect(page).toHaveURL(/\/recipes\/sample$/);
  await page.getByRole("button", { name: "2×" }).click(); // the amounts follow into the kitchen
  await page.getByRole("link", { name: "Start cooking" }).first().click();
  await page.getByRole("button", { name: "Next step" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("6–8 cups carrot");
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
  await expect(page.getByText("This is an example, made with an illustrated video.")).toBeVisible();
});

test("the sample shows evidence and search, and a change stays in the tab", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/recipes/sample");
  await expect(page.getByText("The video stops before the dish is done.")).toBeVisible();
  await expect(page.locator(".found .estimated")).toContainText("carrot");
  await expect(page.locator(".found .missing")).toContainText("sugar");
  await page.getByRole("link", { name: "Watch the uncut video" }).click();
  await page.getByRole("searchbox").fill("doodh");
  await expect(page.locator(".moment:not(.dim)")).toHaveCount(2);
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
  await page.goto("/recipes/sample/video");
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
  await expect(page.locator(".moment strong", { hasText: "khoya" })).toBeVisible();

  const carrot = page.getByRole("button", { name: /carrot goes in at/ });
  const before = await carrot.getAttribute("aria-label");
  await drag(carrot, 0.5, 0);
  await page.mouse.up();
  await expect(carrot).toHaveAccessibleName(/1:0\d$/);
  await page.getByRole("button", { name: "Undo" }).first().click();
  await expect(carrot).toHaveAttribute("aria-label", before!);
});

test("the start page moves through its panels by itself, and stands still when motion is unwanted", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".pan-canvas.ready")).toBeVisible();
  const panel = page.locator(".panel");
  await expect(panel).toContainText("Film her cooking.");
  await expect(panel).toContainText("3–4 cups", { timeout: 9000 });
  await page.getByRole("button", { name: "Then cook right beside her." }).click();
  await expect(panel).toContainText("right beside her");
  await expect(page.getByRole("button", { name: "Play the panels" })).toBeVisible(); // choosing one stops the rest
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.reload();
  await expect(page.getByRole("button", { name: "Play the panels" })).toBeVisible();
});

test("an ingredient nobody drew a picture for comes in a packet with its name on it", async ({ page }) => {
  await page.route("**/src/lib/fixture.json*", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, body: (await response.text()).replaceAll("saffron", "soya chunks") });
  });
  await page.goto("/recipes/sample");
  await expect(page.locator(".packet-label")).toHaveText("soya chunks");
});

test("a recipe from an older version still plays, and can be read again", async ({ page }) => {
  await stage(page, () => "lost", { read_only: "An earlier version read this video.", reread: true, films: {}, questions: [],
    media: { video: "/sample/halwa.mp4", frames: {}, expires_in: 900 } });
  await expect(page.getByText("An earlier version read this video.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Read it again" })).toBeVisible();
  await page.getByRole("link", { name: "Start cooking" }).first().click();
  await expect(page.getByText("Step 1 of 5")).toBeVisible();
  await expect(page.locator(".guide-video video.front")).toBeVisible();
});

/** Pretends to be the API at the edge of the browser, so errors can be staged. */
async function stage(page: Page, edit: (body: { version: number; key: string }, count: number) => { status: number; json: unknown } | "lost", changes: object = {}) {
  const story = { ...sample, read_only: null, ...changes };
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
  await page.goto(`${live}/recipes/one/video`);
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
  await page.goto(`${live}/recipes/one/video`);
  await page.getByRole("searchbox").fill("ghee was 3 tbsp");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Save this change? ghee: 3 tbsp")).toBeVisible();
  expect(sent).toHaveLength(0);
  await page.getByRole("button", { name: "Yes, save it" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Saved" })).toBeVisible();
  expect(sent).toMatchObject([{ action: "correct", correction: change }]);
  await expect(page.getByRole("searchbox")).toHaveValue("");
});

test("a switch shows how the recipe was made, with the model's answers one tap away", async ({ page }) => {
  await page.goto("/recipes/sample");
  await page.getByRole("link", { name: "How it was made" }).click();
  await expect(page.getByRole("heading", { name: "Take it apart" })).toBeVisible();
  await expect(page.getByText("written by hand")).toBeVisible(); // the example never passes for a real run
  await page.keyboard.press("ArrowRight");
  await expect(page.getByText("She said cinnamon first. Her earlier words now mean cardamom.")).toBeVisible();
  for (const part of ["Watch", "Remember", "Match", "Look again", "Measure", "Write and check", "Cut the film", "The whole run"]) {
    await page.getByRole("button", { name: part, exact: true }).first().click();
    await expect(page.getByRole("heading", { name: part })).toBeVisible();
  }
  await page.getByRole("button", { name: "Look again", exact: true }).click();
  await page.getByRole("button", { name: "See all 2 answers" }).click();
  await page.locator(".raw summary").last().click();
  await expect(page.locator("details[open] pre")).toContainText("empty hand");
  await page.keyboard.press("Escape");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("link", { name: "Recipe", exact: true }).click();
  await expect(page.getByRole("heading", { name: "What you need" })).toBeVisible();
});

test("her questions go to her in her language, in one message", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/recipes/sample");
  await page.getByRole("button", { name: /^Ask Dadi \d/ }).first().click();
  await expect(page.locator(".hers")).toHaveText(/[\u0900-\u097F]/);
  await page.getByRole("button", { name: "Send her these questions" }).click();
  await expect(page.getByText("Copied. Paste it in your chat with her")).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toMatch(/^1\. .*[\u0900-\u097F][^]*\n2\. /);
});

test("while cooking, the box knows what is on screen, remembers the last question and plays what it saw", async ({ page }) => {
  const sent: { text: string; at: number; before: string }[] = [];
  await stage(page, () => "lost", { media: { video: "/sample/halwa.mp4", frames: {}, expires_in: 900 } });
  await page.route("**/ask", (route) => {
    sent.push(route.request().postDataJSON());
    return route.fulfill({ json: { kind: "answer", text: "Deep orange.", source: "video", change: null, moments: [{ label: "In her video", start: 30, end: 33 }] } });
  });
  await page.goto(`${live}/recipes/one/cook`);
  await page.getByRole("button", { name: "Next step" }).click();
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  const box = page.getByRole("dialog", { name: "Ask while you cook" });
  await box.getByRole("searchbox").fill("what colour should it be?");
  await page.keyboard.press("Enter");
  await expect(box.getByText("Seen in her video")).toBeVisible();
  await box.getByRole("button", { name: /In her video/ }).click();
  await expect(box.getByLabel("Her video at this moment")).toBeVisible();
  await box.getByRole("searchbox").fill("and after that?");
  await page.keyboard.press("Enter");
  await expect.poll(() => sent.length).toBe(2);
  expect(sent[0]).toMatchObject({ before: "" });
  expect(sent[0].at).toBeGreaterThan(5);
  expect(sent[1].before).toContain("what colour should it be?");
  expect(sent[1].before).toContain("Deep orange.");
});

test("a photo of my pan is set beside hers and shows where I am", async ({ page }) => {
  const picture = readFileSync(new URL("../public/sample/making.jpg", import.meta.url));
  await page.route("**/pan.jpg", (route) => route.fulfill({ contentType: "image/jpeg", body: picture }));
  const frames = Object.fromEntries(sample.steps.map((s: { frame: number }) => [String(s.frame), "/pan.jpg"]));
  await stage(page, () => "lost", { media: { video: "/sample/halwa.mp4", frames, expires_in: 900 } });
  await page.route("**/coach", (route) => route.fulfill({
    json: { verdict: "not_yet", advice: "Yours is paler than hers was when she moved on.", match: 3.5, matchUrl: "/pan.jpg" } }));
  await page.goto(`${live}/recipes/one/cook`);
  await page.getByText("Is mine ready? Compare my pan with hers").click();
  await page.locator(".cook-tool input[type=file]").setInputFiles({ name: "mine.jpg", mimeType: "image/jpeg", buffer: picture });
  await expect(page.getByAltText("Your pan")).toBeVisible();
  await page.getByRole("button", { name: "Compare photo" }).click();
  await expect(page.getByText("Yours is paler than hers")).toBeVisible();
  await expect(page.getByRole("button", { name: /You’re here · 0:0[34]/ })).toBeVisible();
});

test("the kadhai stays to the right of the words, from a tablet to the widest screen", async ({ page }) => {
  await page.goto("/");
  for (const [width, height] of [[768, 1024], [912, 1368], [1024, 768], [1180, 820], [1280, 900], [1366, 768], [1536, 730], [1920, 950], [2560, 1300], [3440, 1440]]) {
    await page.setViewportSize({ width, height });
    const [words, pan] = [await page.locator(".hero-text").boundingBox(), await page.locator(".pan-canvas").boundingBox()];
    // the picture has an empty edge, so its handle starts a little inside the box
    expect(pan!.x + pan!.width * 0.05, `${width} wide`).toBeGreaterThanOrEqual(words!.x + words!.width);
    expect(pan!.x + pan!.width * 0.98, `${width} wide`).toBeLessThanOrEqual(width);
  }
});

test("a guest sees two recipes already made, opens the real one, and changes stay apart", async ({ page }) => {
  await page.goto(`${live}/examples`); // no account, and nothing is asked of the service
  await expect(page.getByText("Guest, demo mode")).toBeVisible();
  await expect(page.locator(".dish:not(.add)")).toHaveCount(2);
  await expect(page.locator(".dish").first()).toContainText("17 ingredients, 8 steps");
  await page.getByRole("link", { name: /Gongura pulihora/ }).click();
  await expect(page.getByText("This is an example, already made from a real video.")).toBeVisible();
  await expect(page.getByText("Annapurna’s Food Stories")).toBeVisible(); // the licence asks for this credit
  await page.getByRole("button", { name: "Ask Dadi 7 questions" }).click();
  await page.keyboard.press("Escape");
  await page.getByRole("link", { name: "How it was made" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Gongura pulihora");
  await page.goto(`${live}/recipes/sample-gongura/cook`);
  await expect(page.getByText("Step 1 of 8")).toBeVisible();
  await page.goto(`${live}/recipes/sample`);
  await page.getByRole("link", { name: "All examples" }).click();
  await expect(page).toHaveURL(/\/examples$/);
});
