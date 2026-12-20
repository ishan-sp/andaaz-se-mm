import { describe, expect, it } from "vitest";
import fixture from "./fixture.json";
import { captionsAt, filmStep, inThePan, matches, messageToHer, nextPour, preview, previousPour, readAmount, shoppingList, showAmount, showTotal, stepAt } from "./story";
import type { Story } from "./story";

const story = fixture as Story;

it("moves between pours without getting stuck", () => {
  const first = nextPour(story, 0)!;
  expect(first.label).toBe("ghee");
  const second = nextPour(story, first.start)!;
  expect(second.label).toBe("carrot");
  expect(previousPour(story, second.start)).toEqual(first);
  expect(nextPour(story, 999)).toBeUndefined();
});

it("knows what is in the pan, and leaves unconfirmed things out", () => {
  expect(inThePan(story, 50)).toEqual(["ghee", "carrot", "milk"]);
  expect(inThePan(story, 119)).not.toContain("raisin");
  expect(inThePan(story, 119)).not.toContain("salt");
  expect(stepAt(story, 46)?.id).toBe("s3");
});

it("finds an ingredient by its Hindi name and a moment by her words", () => {
  const milk = story.additions.filter((a) => a.name === "milk").map((a) => a.id);
  expect([...matches(story, "doodh").additions]).toEqual(milk);
  expect(matches(story, "rang gehra").lines).toHaveLength(1);
  expect(matches(story, "").lines).toHaveLength(0);
});

it("shows the amount over the picture only around the pour", () => {
  expect(captionsAt(story, 10).map((a) => a.name)).toEqual(["ghee"]);
  expect(captionsAt(story, 17)).toEqual([]);
});

it("plays a film cut by cut and ends", () => {
  const cuts = [{ start: 1, end: 3, caption: "" }, { start: 8, end: 9, caption: "" }];
  expect(filmStep(cuts, 0, 2)).toEqual({ index: 0 });
  expect(filmStep(cuts, 0, 3)).toEqual({ index: 1, jump: 8 });
  expect(filmStep(cuts, 1, 9)).toBeUndefined();
});

describe("amounts", () => {
  it.each([["2", 2, 2], ["1/2", 0.5, 0.5], ["1 1/2", 1.5, 1.5], ["½", 0.5, 0.5], ["2½", 2.5, 2.5], ["aadha", 0.5, 0.5],
    ["2-3", 2, 3], ["2 to 3", 2, 3], ["do se teen", 2, 3], ["0,5", 0.5, 0.5]])("reads %s", (text, low, high) => {
    expect(readAmount(text)).toEqual({ low, high });
  });
  it.each(["", "lots", "0", "3-2", "1/0", "-1", "1-2-3", "1e9"])("refuses %s", (text) => {
    expect(readAmount(text)).toBeUndefined();
  });
  it("scales and reads like a recipe", () => {
    expect(showAmount({ low: 0.25, high: 0.25, unit: "cup" }, 2)).toBe("½ cup");
    expect(showAmount({ low: 3, high: 4, unit: "cup" }, 0.5)).toBe("1½–2 cups");
    expect(showAmount({ low: 1, high: 1, unit: "pieces" })).toBe("1 piece");
    expect(showTotal({ amounts: [{ low: 2, high: 2, unit: "tbsp" }], unknown: 1 })).toBe("2 tbsp + 1 not known");
    expect(shoppingList(story, 2)).toContain("ghee: 6 tbsp");
    expect(shoppingList(story)).toContain("Also laid out, amount not known: khoya"); // or someone shops without it
  });
});

it("previews a new amount and nothing else", () => {
  const id = story.questions.find((q) => q.kind === "amount")!;
  const next = preview(story, { action: "answer", answer: { questionId: id.id, low: 1, unit: "pinch" } });
  expect(next.additions.find((a) => a.id === id.addition)).toMatchObject({ amount: { low: 1, high: 1 }, source: "confirmed" });
  expect(preview(story, { action: "undo" })).toBe(story);
});

it("writes her one message, in her language where we have it", () => {
  const lines = messageToHer(story).split("\n");
  expect(lines).toHaveLength(story.questions.filter((q) => q.kind !== "what_was_this").length); // that one needs the video
  expect(lines[0]).toMatch(/^1\. .*[\u0900-\u097F]/);
  const one = { ...story, questions: [{ ...story.questions.at(-1)!, hers: null }] };
  expect(messageToHer(one)).toBe(one.questions[0].prompt);
  expect(messageToHer({ ...story, questions: [] })).toBe("");
});
