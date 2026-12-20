import { beforeEach, describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import fixture from "./fixture.json";
import { replay, sandboxAsk, sandboxChange, sandboxStory } from "./sandbox";
import type { Correction, Story } from "./story";

const base = fixture as Story;
const fix = (correction: Correction) => sandboxChange(base, { action: "correct", correction });

beforeEach(() => { sandboxChange(base, { action: "restore", revision: 0 }); });

describe("the sample, changed in the browser", () => {
  it("is the engine's own recipe until something changes", () => {
    expect(sandboxStory(base)).toMatchObject({ ingredients: base.ingredients, steps: base.steps, chapters: base.chapters, trust: base.trust });
  });

  it("keeps the same totals and markers as the engine when it works them out itself", () => {
    const story = fix({ op: "confirm", item_id: "i1" });
    expect(story.ingredients).toEqual(base.ingredients);
    expect(story.chapters.filter((c) => c.kind === "add")).toEqual(base.chapters.filter((c) => c.kind === "add"));
  });

  it("puts a new amount everywhere, and undo takes it back", () => {
    const story = fix({ op: "set_amount", item_id: "i5", low: 0.5, high: 0.5, unit: "cup" });
    expect(story.steps[3].text).toBe("Stir in ½ cup sugar and cardamom.");
    expect(story.ingredients.find((i) => i.name === "sugar")?.total).toEqual({ amounts: [{ low: 0.5, high: 0.5, unit: "cup" }], unknown: 0 });
    expect(story.questions.some((q) => q.addition === "i5")).toBe(false);
    expect(sandboxChange(base, { action: "undo" }).steps[3].text).toBe(base.steps[3].text);
  });

  it("answers every question without breaking a sentence", () => {
    let story = sandboxStory(base);
    for (let n = 0; story.questions.length && n < 20; n += 1) {
      const q = story.questions[0];
      story = sandboxChange(base, { action: "answer", answer: { questionId: q.id, ...(q.kind === "amount" ? { low: 1, high: 1, unit: "pinch" }
        : q.amounts.length ? q.amounts[0] : { choice: q.options[0].value }) } });
    }
    expect(story.questions).toEqual([]);
    for (const step of story.steps) expect(step.text).toMatch(/^[A-Z][^]*[a-z)]\.$/);
    expect(story.waiting).toEqual([]);
    expect(story.ingredients.map((i) => i.name)).toContain("khoya");
  });

  it("takes an ingredient out of its sentence", () => {
    expect(fix({ op: "reject", item_id: "i9" }).steps[4].text).toBe("Finish with 1 tbsp ghee and saffron.");
    expect(fix({ op: "reject", item_id: "i5" }).steps[3].text).toBe("Stir in cardamom.");
  });

  it("adds from the counter at the chosen moment", () => {
    const story = fix({ op: "add", name: "khoya", start: 75, end: 77 });
    expect(story.waiting).toEqual([]);
    expect(story.additions.find((a) => a.name === "khoya")).toMatchObject({ start: 75, step_id: "s4" });
  });

  it("reads the common requests", () => {
    const story = replay(base, { edits: [], applied: 0 });
    expect(sandboxAsk(story, "sugar was 3 spoons", 0)).toMatchObject({ kind: "change", change: { op: "set_amount", item_id: "i5", low: 3, unit: "spoon" } });
    expect(sandboxAsk(story, "ghee was 3 tbsp", 0)).toMatchObject({ kind: "unclear" });
    expect(sandboxAsk(story, "when does the doodh go in?", 0).moments).toHaveLength(2);
    expect(sandboxAsk(story, "she also put some badam here", 26)).toMatchObject({ change: { op: "add", name: "badam", start: 26 } });
    expect(sandboxAsk(story, "can I use butter?", 0)).toMatchObject({ kind: "answer", source: "kitchen" });
  });
});

describe("the gongura example", () => {
  const text = readFileSync("public/sample/gongura/story.json", "utf8");
  const gongura = JSON.parse(text) as Story;

  it("holds no links or account ids from the recording it came from", () => {
    for (const file of [text, readFileSync("public/sample/gongura/making.json", "utf8")]) expect(file).not.toMatch(/https?:|X-Amz|amazonaws|[0-9a-f]{8}-[0-9a-f]{4}-/);
  });

  it("takes an answer about the food whose name was lost, without touching the other example", () => {
    const story = sandboxChange(gongura, { action: "answer", answer: { questionId: gongura.questions[0].id, choice: "sugar" } } as never, "sample-gongura");
    expect(story.questions).toHaveLength(gongura.questions.length - 1);
    expect(story.ingredients.some((i) => i.name === "sugar")).toBe(true);
    expect(story.steps.some((s) => s.text.includes("sugar"))).toBe(true);
    expect(sandboxStory(base).version).toBe(0);
    expect(sandboxChange(gongura, { action: "undo" }, "sample-gongura").ingredients).toEqual(gongura.ingredients);
  });
});
