import type { Recipe } from "./types";

export const sampleRecipeId = "sample";
export const fixtureEnabled = import.meta.env.VITE_USE_FIXTURE !== "false";

type RecipeResult =
  | { status: "READY"; recipe: Recipe }
  | { status: "PROCESSING" }
  | { status: "FAILED" }
  | null;

export async function getRecipe(id: string): Promise<RecipeResult> {
  if (!fixtureEnabled) {
    throw new Error("Recipe service isn’t connected.");
  }

  switch (id) {
    case sampleRecipeId: {
      const { default: recipe } = await import("./fixture.json");
      return { status: "READY", recipe: recipe as Recipe };
    }
    case "sample-processing":
      return { status: "PROCESSING" };
    case "sample-failed":
      return { status: "FAILED" };
    default:
      return null;
  }
}
