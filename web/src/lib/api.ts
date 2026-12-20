import type { Making } from "./making";
import type { Change, Reply, Story } from "./story";

/** Always the illustrated sample, with or without the service. It opens without signing in. */
export const sampleRecipeId = "sample";
/** A real video the deployed engine read. Its links are left out, and its files are in public/sample/gongura. */
export const gonguraRecipeId = "sample-gongura";
/** The recipes anyone can open. */
export const examples: RecipeSummary[] = [
  { recipeId: gonguraRecipeId, title: "Gongura pulihora", status: "READY" },
  { recipeId: sampleRecipeId, title: "Gajar ka halwa", status: "READY" },
];
export const isSample = (id: string) => examples.some((e) => e.recipeId === id);
/** The server started by `python -m andaaz.local`. Never part of a production build. */
export const localApi: string | undefined = import.meta.env.DEV ? import.meta.env.VITE_LOCAL_API : undefined;
export const fixtureEnabled = import.meta.env.VITE_USE_FIXTURE !== "false";
export const awsConfig = {
  apiUrl: (localApi ?? import.meta.env.VITE_API_URL)?.replace(/\/+$/, ""),
  userPoolId: import.meta.env.VITE_USER_POOL_ID,
  userPoolClientId: import.meta.env.VITE_USER_POOL_CLIENT_ID,
};
export const liveConfigured = Boolean(localApi
  || awsConfig.apiUrl && awsConfig.userPoolId && awsConfig.userPoolClientId);

export interface RecipeSummary {
  recipeId: string;
  title: string;
  status: "CREATED" | "PROCESSING" | "FAILED" | "READY";
}

export type ProcessingStage = "PREPARE" | "TRANSCRIBE" | "UNDERSTAND" | "MEASURE" | "COMPOSE";

export interface RecipeState {
  status: "CREATED" | "PROCESSING" | "FAILED" | "READY";
  title?: string;
  stage?: ProcessingStage;
  startedAt?: string;
  reason?: string;
}

export class RecipeApiError extends Error {
  constructor(readonly status: number, message: string, readonly story?: Story) {
    super(message);
  }
}

async function token() {
  if (localApi) return "local";
  const { fetchAuthSession } = await import("aws-amplify/auth");
  const found = (await fetchAuthSession()).tokens?.accessToken;
  if (!found) throw new RecipeApiError(401, "Sign in again to continue.");
  return found.toString();
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!liveConfigured) throw new Error("Recipe service isn’t connected.");
  const bearer = await token();
  const response = await fetch(`${awsConfig.apiUrl}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${bearer}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
    },
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new RecipeApiError(response.status, error?.message || "The request failed. Try again.", error?.story);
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

/** `match` is the moment in her video that the photo looks most like, if it isn't there yet. */
export interface PanCheck { verdict: "ready" | "not_yet" | "past" | "cannot_tell"; advice: string; match: number | null; matchUrl?: string }

export function compareCookingPhoto(id: string, stepId: string, imageBase64: string) {
  return request<PanCheck>(
    `${recipePath(id)}/coach`, { method: "POST", body: JSON.stringify({ stepId, imageBase64 }) },
  );
}

export async function getRecipe(id: string): Promise<RecipeState | null> {
  if (fixtureEnabled) {
    const states: Record<string, RecipeState["status"]> = {
      [sampleRecipeId]: "READY", [gonguraRecipeId]: "READY", "sample-processing": "PROCESSING", "sample-failed": "FAILED",
    };
    return states[id] ? { status: states[id] } : null;
  }
  if (isSample(id)) return { status: "READY" };
  try {
    return await request<RecipeState>(recipePath(id));
  } catch (error) {
    if (error instanceof RecipeApiError && error.status === 404) return null;
    throw error;
  }
}

/** The recipe is the fixture the engine writes. Its video is rendered by web/art/halwa.py. */
async function sample(id: string): Promise<Story> {
  if (id === gonguraRecipeId) {
    const reply = await fetch("/sample/gongura/story.json");
    if (!reply.ok) throw new Error("The example couldn’t be opened. Try again.");
    return { ...await reply.json() as Story, media: { video: "/sample/gongura/gongura.mp4", frames: {}, expires_in: 1e9 } };
  }
  const story = (await import("./fixture.json")).default as Story;
  return { ...story, media: { video: "/sample/halwa.mp4", frames: { "2": "/sample/counter.webp" }, expires_in: 1e9 } };
}

export async function getStory(id: string): Promise<Story> {
  if (fixtureEnabled || isSample(id)) return (await import("./sandbox")).sandboxStory(await sample(id), id);
  return request<Story>(`${recipePath(id)}/story`);
}

/** What the engine did to this video. The sample's is written by `python -m andaaz.sample_making`. */
export async function getMaking(id: string): Promise<Making> {
  if (!fixtureEnabled && !isSample(id)) return request<Making>(`${recipePath(id)}/making`);
  const folder = id === gonguraRecipeId ? "/sample/gongura" : "/sample";
  const reply = await fetch(`${folder}/making.json`);
  if (!reply.ok) throw new Error("The example couldn’t be opened. Try again.");
  return { ...await reply.json() as Making, image: `${folder}/making.jpg` };
}

export async function askRecipe(id: string, text: string, at: number, before = ""): Promise<Reply> {
  if (fixtureEnabled || isSample(id)) return (await import("./sandbox")).sandboxAsk(await getStory(id), text, at);
  return request<Reply>(`${recipePath(id)}/ask`, { method: "POST", body: JSON.stringify({ text, at, before }) });
}

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** Sends one change. The key makes it safe to try again when the reply was lost. */
export async function changeStory(id: string, version: number, change: Change, key: string): Promise<Story> {
  if (fixtureEnabled || isSample(id)) return (await import("./sandbox")).sandboxChange(await sample(id), change, id);
  for (let attempt = 0; ; attempt += 1) {
    try {
      return await request<Story>(`${recipePath(id)}/edits`, {
        method: "POST", body: JSON.stringify({ version, key, ...change }),
      });
    } catch (error) {
      const lost = !(error instanceof RecipeApiError) || error.status >= 500;
      if (!lost || attempt === 2) {
        throw lost && !(error instanceof RecipeApiError)
          ? new Error("Couldn’t reach the recipe service. Your change isn’t saved yet.") : error;
      }
      await pause(600 * (attempt + 1));
    }
  }
}

const sessionEvent = "andaaz-session";
export const sessionChanged = () => { dispatchEvent(new Event(sessionEvent)); };
export function watchSession(changed: () => void) {
  addEventListener(sessionEvent, changed);
  addEventListener("storage", changed);
  return () => { removeEventListener(sessionEvent, changed); removeEventListener("storage", changed); };
}
/** Whether someone signed in on this device. Only decides what the header says: the API checks every request. */
export function hasSession() {
  try {
    return localStorage.getItem(`CognitoIdentityServiceProvider.${awsConfig.userPoolClientId}.LastAuthUser`) !== null;
  } catch {
    return false;
  }
}
