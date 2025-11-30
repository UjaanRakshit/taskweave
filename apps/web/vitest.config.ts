import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  test: {
    include: ["tests/**/*.test.ts"],
    // jsdom for everything (graph tests are pure and unaffected); the URL makes
    // window.localStorage available for the theme test.
    environment: "jsdom",
    environmentOptions: {
      jsdom: { url: "http://localhost/" },
    },
  },
});
