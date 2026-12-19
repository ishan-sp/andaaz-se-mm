import { describe, expect, it } from "vitest";
import { actionFor, pictureFor, pictureKey, toneFor } from "./pantry";
import type { Story, StoryStep } from "./story";

describe("pictures", () => {
  it.each([["grated Gajar", "cut-carrot"], ["2 carrots", "whole-carrot"], ["chopped tomatoes", "cut-tomato"], ["tomatoes", "tomato"],
    ["full cream milk", "milk"], ["doodh", "milk"], ["cashews", "cut-cashew"], ["anda", "egg"], ["something nobody knows", undefined], [null, undefined]])(
    "%s is shown as %s", (name, key) => expect(pictureKey(name)).toBe(key));

  it("pours powder from a spoon or a packet, and prints a name on what it has never seen", () => {
    expect(pictureFor("haldi", { low: 1, high: 1, unit: "tsp" }).src).toBe("/pics/spoon-yellow");
    expect(pictureFor("sugar", { low: 1, high: 1, unit: "cup" })).toEqual({ src: "/pics/packet-white", label: "sugar" });
    expect(pictureFor("soya chunks")).toEqual({ src: "/pics/packet-any", label: "soya chunks" });
  });

  it("shows an action only when it is true", () => {
    const story = { chapters: [], additions: [{ name: "tomato puree", start: 1 }] } as unknown as Story;
    const at = (text: string) => actionFor(story, { text, heat: null } as unknown as StoryStep, 5)?.src;
    expect(at("Stir for 5 minutes.")).toBe("/pics/stir-curry");
    expect(at("Pressure cook for 3 whistles.")).toBe("/pics/pressure-cooker");
    expect(at("Microwave for a minute.")).toBe("/pics/microwave");
    expect(at("Arrange it nicely.")).toBeUndefined();
    expect(at("Add grated carrot and the rest of the tea.")).toBeUndefined();
    expect(at("Add the paste, then cover and simmer.")).toBe("/pics/lid");
    expect(actionFor({ chapters: [], additions: [] } as unknown as Story, { text: "Stir well.", heat: null } as unknown as StoryStep, 5)).toBeUndefined();
  });

  it("takes a page's colour from the dish", () => {
    expect(toneFor({ title: "Gajar ka halwa", ingredients: [] })).not.toBe(toneFor({ title: "Palak paneer", ingredients: [] }));
  });
});
