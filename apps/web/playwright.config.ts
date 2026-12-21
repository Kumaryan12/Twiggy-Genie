import { defineConfig } from "@playwright/test";

export default defineConfig({
  webServer: { command: "npm start -- --port 3210", url: "http://localhost:3210" },
  use: { baseURL: "http://localhost:3210" },
});
