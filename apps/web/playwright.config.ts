import { defineConfig } from "@playwright/test";

// e2e drives the built frontend (vite preview) which proxies to a locally
// running API. Bring up the full stack first (postgres, redis, uvicorn api,
// worker) then: npm run build && npm run test:e2e. The preview server proxies
// /api and /ws to the API on :8000.
export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 30_000,
  fullyParallel: false,
  retries: 0,
  use: {
    baseURL: "http://localhost:4173",
    trace: "on-first-retry",
  },
  webServer: {
    command: "npm run preview -- --port 4173",
    url: "http://localhost:4173",
    reuseExistingServer: true,
    timeout: 60_000,
  },
});
