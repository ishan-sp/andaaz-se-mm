import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { clock, fit, hitsOf, nearest, outcome, rows, sentence, sheetsOf } from "./making";
import type { Call, Making } from "./making";

const made = JSON.parse(readFileSync("public/sample/making.json", "utf8")) as Making;

describe("how it was made", () => {
  it("finds the closest frame, at the ends too", () => {
    expect([-5, 0.2, 0.8, 99].map((t) => nearest([0, 0.5, 1, 4], t))).toEqual([0, 0, 2, 3]);
  });
  it("fits boxes without leaving the stage", () => {
    for (const n of [1, 7, 60]) {
      const { across, down, w } = fit(n, 1000, 500, 0.6, 10);
      expect(across * down).toBeGreaterThanOrEqual(n);
      expect(across * w + (across - 1) * 10).toBeLessThanOrEqual(1000.01);
      expect(down * w * 0.6 + (down - 1) * 10).toBeLessThanOrEqual(500.01);
    }
  });
  it("keeps calls that overlap in time on different rows", () => {
    const calls = made.calls.filter((c) => c.stage === "vision");
    const row = rows(calls);
    for (const a of calls) for (const b of calls) {
      if (a !== b && row.get(a.id) === row.get(b.id)) expect(a.at + a.seconds <= b.at + 0.05 || b.at + b.seconds <= a.at + 0.05).toBe(true);
    }
  });
  it("survives an answer that was shortened", () => {
    expect(hitsOf({ answer: '{"landed": [\n... shortened' } as Call)).toEqual([]);
    expect(hitsOf(made.calls.find((c) => c.for === "scan"))[0].what).toBe("golden liquid");
  });
  it("shows a call's frames as the sheets it was shown", () => {
    const times = Array.from({ length: 81 }, (_, k) => k / 2);
    expect(sheetsOf(times).map((s) => s.length)).toEqual(Array(10).fill(9));
    expect(sheetsOf(times)[1][0]).toBe(4);
    expect(sheetsOf([0])).toEqual([[0]]);
  });
  it("fills only known slots", () => {
    expect(sentence("Add {item:i1} now {item:i9}.", { "item:i1": "2 tbsp ghee" }).map((p) => p.text).join("")).toBe("Add 2 tbsp ghee now {item:i9}.");
  });
  it("starts each stage when the one before it ends", () => {
    const { began, total } = clock(made);
    expect(began.resolve).toBe(Math.max(made.stages.speech.seconds, made.stages.vision.seconds));
    expect(total).toBeCloseTo(began.compose + made.stages.compose.seconds);
  });
});

it("says what the run came to, counted from the recipe", () => {
  const used = made.items.filter((i) => i.used);
  expect(outcome(made)).toContain(`Of ${used.length} things that went in`);
  expect(outcome(made)).toMatch(/1 draft was sent back/);
  expect(outcome({ ...made, calls: [], amounts: [] })).toMatch(/answer\.$/);
});
