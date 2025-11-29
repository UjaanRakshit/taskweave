// End-to-end core flows against a live stack (API + worker + postgres + redis).
// Run: bring the stack up, then `npm run build && npm run test:e2e`.
//
// Each test signs up a fresh workspace so it is independent of DB state.

import { expect, test } from "@playwright/test";

function uniqueEmail(tag: string): string {
  return `e2e_${tag}_${Date.now()}@example.com`;
}

const PASSWORD = "supersecret123";

async function signup(page: import("@playwright/test").Page, email: string) {
  await page.goto("/");
  await page.getByRole("button", { name: /sign up/i }).click();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: /^sign up$/i }).click();
  await expect(page.getByRole("link", { name: "Workflows" })).toBeVisible();
}

test("signup_login_flow", async ({ page }) => {
  const email = uniqueEmail("auth");
  await signup(page, email);
  // logout returns to the auth screen
  await page.getByRole("button", { name: /log out/i }).click();
  await expect(page.getByRole("button", { name: /^log in$/i })).toBeVisible();
});

test("author_and_run_workflow", async ({ page }) => {
  await signup(page, uniqueEmail("author"));

  await page.getByPlaceholder("New workflow name").fill("e2e wf");
  await page.getByRole("button", { name: "Create" }).click();

  // form authoring: add a delay node
  await page.getByLabel("node key").fill("step1");
  await page.getByLabel("task type").selectOption("delay");
  await page.getByRole("button", { name: "Add" }).click();

  await page.getByRole("button", { name: "Save version" }).click();
  await expect(page.getByText(/version saved/i)).toBeVisible();

  await page.getByRole("button", { name: "Run" }).click();
  // lands on the run detail page with a live state badge
  await expect(page).toHaveURL(/\/runs\//);
});

test("watch_live_run_animation", async ({ page }) => {
  await signup(page, uniqueEmail("live"));
  await page.getByPlaceholder("New workflow name").fill("live wf");
  await page.getByRole("button", { name: "Create" }).click();
  await page.getByLabel("node key").fill("a");
  await page.getByLabel("task type").selectOption("delay");
  await page.getByRole("button", { name: "Add" }).click();
  await page.getByRole("button", { name: "Save version" }).click();
  await page.getByRole("button", { name: "Run" }).click();

  // the run reaches a terminal state once the worker processes it
  await expect(page.getByText(/succeeded|failed/i).first()).toBeVisible({ timeout: 15_000 });
});

test("view_history_and_audit", async ({ page }) => {
  await signup(page, uniqueEmail("hist"));
  await page.getByRole("link", { name: "Runs" }).click();
  await expect(page.getByRole("heading", { name: "Runs" })).toBeVisible();
});

test("manage_api_key", async ({ page }) => {
  await signup(page, uniqueEmail("key"));
  await page.getByRole("link", { name: "API Keys" }).click();
  await page.getByLabel("key name").fill("ci");
  await page.getByRole("button", { name: "Create key" }).click();
  await expect(page.getByText(/shown again/i)).toBeVisible();
});
