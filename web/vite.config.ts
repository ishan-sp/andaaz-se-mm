import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  cacheDir: process.env.VITE_USE_FIXTURE === "false" ? "node_modules/.vite-connected" : undefined,
  plugins: [react(), tailwindcss()],
});
