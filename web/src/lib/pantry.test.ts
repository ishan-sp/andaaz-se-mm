import { describe, expect, it } from "vitest";
import { bowlFor } from "./pantry";

describe("bowlFor", () => {
  it.each([["grated Gajar", "carrot"], ["carrots", "carrot"], ["cardamom powder", "masala"], ["green cardamom", "cardamom"],
    ["red chilli powder", "chilli"], ["green chilli", "green-chilli"], ["coriander leaves", "herbs"], ["coriander powder", "masala"],
    ["full cream milk", "milk"], ["mustard oil", "oil"], ["gram flour", "besan"], ["tomatoes", "tomato"], ["cashews", "cashew"],
    ["rose water", "rose-water"], ["something nobody knows", "pieces"], [null, "pieces"]])("%s is shown as %s", (name, bowl) => {
    expect(bowlFor(name)).toBe(bowl);
  });
});
