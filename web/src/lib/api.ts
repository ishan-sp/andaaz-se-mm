import type { Recipe } from "./types";

export const sampleRecipeId = "sample";
export const fixtureEnabled = import.meta.env.VITE_USE_FIXTURE !== "false";

export interface ReadyRecipe {
  status: "READY";
  recipe: Recipe;
  version: number;
  proxyUrl?: string;
}

export interface AnswerInput {
  questionId: string;
  low: number;
  high: number;
  unit: string;
  version: number;
}

export class RecipeApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

type RecipeResult =
  | ReadyRecipe
  | { status: "PROCESSING" }
  | { status: "FAILED" }
  | null;

let editedSample: ReadyRecipe | undefined;

export async function getRecipe(id: string): Promise<RecipeResult> {
  if (!fixtureEnabled) {
    throw new Error("Recipe service isn’t connected.");
  }

  switch (id) {
    case sampleRecipeId: {
      if (editedSample) return editedSample;
      const { default: recipe } = await import("./fixture.json");
      return {
        status: "READY",
        recipe: recipe as Recipe,
        version: 0,
        proxyUrl: import.meta.env.VITE_SAMPLE_PROXY_URL || undefined,
      };
    }
    case "sample-processing":
      return { status: "PROCESSING" };
    case "sample-failed":
      return { status: "FAILED" };
    default:
      return null;
  }
}

export async function answerRecipe(id: string, input: AnswerInput): Promise<ReadyRecipe> {
  const loaded = await getRecipe(id);
  if (loaded?.status !== "READY") throw new RecipeApiError(404, "Recipe not found.");

  const current = editedSample ?? loaded;
  if (input.version !== current.version) {
    throw new RecipeApiError(409, "The recipe changed. Review the latest amounts before trying again.");
  }
  const unit = input.unit.trim();
  if (!unit || unit.length > 40 || !Number.isFinite(input.low) || !Number.isFinite(input.high)
    || input.low < 0 || input.high < input.low) {
    throw new RecipeApiError(400, "Enter a valid amount and unit.");
  }
  const question = current.recipe.questions.find((entry) => entry.id === input.questionId);
  if (!question) throw new RecipeApiError(404, "Question not found.");

  editedSample = {
    ...current,
    version: current.version + 1,
    recipe: {
      ...current.recipe,
      ingredients: current.recipe.ingredients.map((ingredient) =>
        ingredient.cue_id === question.cue_id && ingredient.quantity.source === "unknown"
          ? { ...ingredient, quantity: { source: "confirmed", low: input.low, high: input.high, unit } }
          : ingredient,
      ),
      questions: current.recipe.questions.filter((entry) => entry.id !== question.id),
    },
  };
  return editedSample;
}
