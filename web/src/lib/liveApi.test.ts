import { afterEach, expect, it, vi } from "vitest";

vi.mock("aws-amplify/auth", () => ({
  fetchAuthSession: async () => ({ tokens: { accessToken: { toString: () => "test-token" } } }),
}));

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

async function liveApi() {
  vi.resetModules();
  vi.stubEnv("VITE_USE_FIXTURE", "false");
  vi.stubEnv("VITE_API_URL", "https://recipes.example/");
  vi.stubEnv("VITE_USER_POOL_ID", "ap-south-1_example");
  vi.stubEnv("VITE_USER_POOL_CLIENT_ID", "example");
  return import("./api");
}

it("uses Cognito bearer tokens and treats missing recipes as empty", async () => {
  const { getRecipe } = await liveApi();
  const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 404 }));
  vi.stubGlobal("fetch", fetch);
  await expect(getRecipe("my-recipe")).resolves.toBeNull();
  expect(fetch).toHaveBeenCalledWith("https://recipes.example/recipes/my-recipe",
    expect.objectContaining({ headers: expect.objectContaining({ Authorization: "Bearer test-token" }) }));
});

it("posts versioned answers and preserves the current signed media URL", async () => {
  const { answerRecipe } = await liveApi();
  const recipe = { title: "Halwa", ingredients: [], steps: [], questions: [] };
  const fetch = vi.fn().mockResolvedValue(Response.json({ recipe, version: 3 }));
  vi.stubGlobal("fetch", fetch);
  const input = { questionId: "q1", low: 1, high: 1, unit: "spoon", version: 2 };
  const before = { status: "READY" as const, recipe, version: 2, proxyUrl: "https://video.example/proxy" };
  await expect(answerRecipe("my-recipe", input, before)).resolves.toEqual({ ...before, version: 3 });
  expect(fetch).toHaveBeenCalledWith("https://recipes.example/recipes/my-recipe/answers",
    expect.objectContaining({ method: "POST", body: JSON.stringify(input) }));
});

it("puts the S3 policy fields before the file and reports upload progress", async () => {
  const { uploadVideo } = await liveApi();
  let sent: FormData | undefined;
  class Upload {
    status = 204;
    upload: { onprogress?: (event: ProgressEvent) => void } = {};
    onload?: () => void;
    open = vi.fn();
    send(form: FormData) {
      sent = form;
      this.upload.onprogress?.({ lengthComputable: true, loaded: 1, total: 2 } as ProgressEvent);
      this.onload?.();
    }
  }
  vi.stubGlobal("XMLHttpRequest", Upload);
  const progress = vi.fn();
  const video = new File(["clip"], "clip.webm", { type: "video/webm" });
  await uploadVideo({ url: "https://s3.example", fields: { key: "raw/source", "Content-Type": "video/mp4" } },
    video, progress);
  expect([...sent!.keys()]).toEqual(["key", "Content-Type", "file"]);
  expect(sent!.get("Content-Type")).toBe("video/webm");
  expect(progress).toHaveBeenCalledWith(50);
});
