import { expect, it, vi } from "vitest";

it("confirms one answer and rejects a concurrent edit with the old version", async () => {
  vi.resetModules();
  const { answerRecipe, getRecipe } = await import("./api");
  const input = { questionId: "q1", low: 1, high: 2, unit: "pinch", version: 0 };
  const settled = await Promise.allSettled([answerRecipe("sample", input), answerRecipe("sample", input)]);
  expect(settled.filter((result) => result.status === "fulfilled")).toHaveLength(1);
  expect(settled).toContainEqual({ status: "rejected", reason: expect.objectContaining({ status: 409 }) });
  const recipe = await getRecipe("sample");
  expect(recipe).toMatchObject({
    status: "READY",
    version: 1,
    recipe: {
      questions: [],
      ingredients: expect.arrayContaining([expect.objectContaining({
        name: "cardamom",
        quantity: { source: "confirmed", low: 1, high: 2, unit: "pinch" },
      })]),
    },
  });
});
