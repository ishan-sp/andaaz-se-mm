import type { Recipe } from "./types";

export const sampleRecipeId = "sample";
export const fixtureEnabled = import.meta.env.VITE_USE_FIXTURE !== "false";
export const awsConfig = {
  apiUrl: import.meta.env.VITE_API_URL?.replace(/\/+$/, ""),
  userPoolId: import.meta.env.VITE_USER_POOL_ID,
  userPoolClientId: import.meta.env.VITE_USER_POOL_CLIENT_ID,
};
export const liveConfigured = Boolean(awsConfig.apiUrl && awsConfig.userPoolId && awsConfig.userPoolClientId);

export interface RecipeSummary {
  recipeId: string;
  title: string;
  status: "CREATED" | "PROCESSING" | "FAILED" | "READY";
}

export interface ReadyRecipe {
  status: "READY";
  recipe: Recipe;
  version: number;
  proxyUrl?: string;
  frameUrls?: Record<string, string>;
}

export type ProcessingStage = "PREPARE" | "TRANSCRIBE" | "UNDERSTAND";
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
  | { status: "CREATED" | "PROCESSING" | "FAILED"; title?: string; stage?: ProcessingStage }
  | null;

let editedSample: ReadyRecipe | undefined;

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!liveConfigured) throw new Error("Recipe service isn’t connected.");
  const { fetchAuthSession } = await import("aws-amplify/auth");
  const token = (await fetchAuthSession()).tokens?.accessToken;
  if (!token) throw new RecipeApiError(401, "Sign in again to continue.");
  const response = await fetch(`${awsConfig.apiUrl}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${token.toString()}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
    },
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new RecipeApiError(response.status, error?.message || "The request failed. Try again.");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

const recipePath = (id: string) => `/recipes/${encodeURIComponent(id)}`;

export function listRecipes() {
  return request<{ recipes: RecipeSummary[] }>("/recipes");
}

export function createRecipe(input: { title: string; languages: string[]; consent: boolean }) {
  return request<{ recipeId: string; upload: { url: string; fields: Record<string, string> } }>("/recipes", {
    method: "POST", body: JSON.stringify(input),
  });
}

export function uploadVideo(upload: { url: string; fields: Record<string, string> }, video: File,
  onProgress: (percent: number) => void) {
  const form = new FormData();
  for (const [name, value] of Object.entries(upload.fields)) {
    form.append(name, name === "Content-Type" && video.type.startsWith("video/") ? video.type : value);
  }
  form.append("file", video);
  return new Promise<void>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const fail = () => reject(new Error("The video couldn’t be uploaded. Try again."));
    xhr.open("POST", upload.url);
    xhr.timeout = 15 * 60 * 1000;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round(100 * event.loaded / event.total));
    };
    xhr.onload = () => xhr.status >= 200 && xhr.status < 300 ? resolve() : fail();
    xhr.onerror = xhr.ontimeout = xhr.onabort = fail;
    xhr.send(form);
  });
}

export function startRecipe(id: string) {
  return request<{ status: "PROCESSING" }>(`${recipePath(id)}/process`, { method: "POST" });
}

export function deleteRecipe(id: string) {
  return request<void>(recipePath(id), { method: "DELETE" });
}

export function listMeasures() {
  return request<{ measures: Record<string, number> }>("/measures");
}

export function saveMeasure(name: string, millilitres: number) {
  return request<{ name: string; millilitres: number }>(`/measures/${encodeURIComponent(name)}`, {
    method: "PUT", body: JSON.stringify({ millilitres }),
  });
}

export function compareCookingPhoto(id: string, stepId: string, imageBase64: string) {
  return request<{ verdict: "ready" | "not_yet" | "cannot_tell"; advice: string }>(
    `${recipePath(id)}/coach`, { method: "POST", body: JSON.stringify({ stepId, imageBase64 }) },
  );
}

export async function getRecipe(id: string): Promise<RecipeResult> {
  if (!fixtureEnabled) {
    try {
      return await request<RecipeResult>(recipePath(id));
    } catch (error) {
      if (error instanceof RecipeApiError && error.status === 404) return null;
      throw error;
    }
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

export async function answerRecipe(id: string, input: AnswerInput, before?: ReadyRecipe): Promise<ReadyRecipe> {
  if (!fixtureEnabled && liveConfigured) {
    const updated = await request<{ recipe: Recipe; version: number }>(`${recipePath(id)}/answers`, {
      method: "POST", body: JSON.stringify(input),
    });
    return { ...before, ...updated, status: "READY" };
  }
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
