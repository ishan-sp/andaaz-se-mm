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

it("sends a change again with the same key when the reply is lost", async () => {
  vi.useFakeTimers();
  const { changeStory } = await liveApi();
  const fetch = vi.fn().mockRejectedValueOnce(new TypeError("network")).mockResolvedValue(Response.json({ version: 3 }));
  vi.stubGlobal("fetch", fetch);
  const result = changeStory("my-recipe", 2, { action: "undo" }, "key-00001");
  await vi.runAllTimersAsync();
  await expect(result).resolves.toEqual({ version: 3 });
  const bodies = fetch.mock.calls.map(([, init]) => JSON.parse(init.body));
  expect(bodies).toEqual(Array(2).fill({ version: 2, key: "key-00001", action: "undo" }));
  vi.useRealTimers();
});

it("does not repeat a refused change, and keeps the latest recipe it was given", async () => {
  const { changeStory } = await liveApi();
  const fetch = vi.fn().mockResolvedValue(Response.json({ message: "Changed.", story: { version: 5 } }, { status: 409 }));
  vi.stubGlobal("fetch", fetch);
  await expect(changeStory("my-recipe", 2, { action: "undo" }, "key-00001"))
    .rejects.toMatchObject({ status: 409, message: "Changed.", story: { version: 5 } });
  expect(fetch).toHaveBeenCalledOnce();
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
