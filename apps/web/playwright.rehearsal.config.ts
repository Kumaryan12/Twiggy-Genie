import { defineConfig } from "@playwright/test";

export default defineConfig({
  testMatch: "release.rehearsal.ts",
  use: { baseURL: "https://localhost:3443", ignoreHTTPSErrors: true },
});
