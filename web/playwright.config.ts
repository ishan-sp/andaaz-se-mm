import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  use: { baseURL: "http://127.0.0.1:4173" },
  webServer: [
    {
      command: "npm run dev -- --host 127.0.0.1 --port 4173 --strictPort",
      url: "http://127.0.0.1:4173",
      env: { VITE_USE_FIXTURE: "true" },
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 4174 --strictPort --bypass-lock",
      url: "http://127.0.0.1:4174",
      env: { VITE_USE_FIXTURE: "false" },
    },
  ],
});
