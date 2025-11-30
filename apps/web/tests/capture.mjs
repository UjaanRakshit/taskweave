// Drives the LIVE Erebus deployment through the hero flow and captures a frame
// sequence for the README GIF, plus a few still screenshots. Not a test; run
// manually:  node tests/capture.mjs
//
//   author a workflow -> show it on the drag canvas -> trigger a run ->
//   watch the live-run canvas animate task states to completion -> audit.

import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const BASE = process.env.EREBUS_URL ?? "https://erebus-ujaan.fly.dev";
const OUT = "../../media/_frames";
const SHOTS = "../../media";
const EMAIL = `demo_${Date.now()}@erebus.dev`;
const PW = "supersecret123";

mkdirSync(OUT, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 });

  // ---- frame recorder running in the background ----
  let frame = 0;
  let recording = true;
  const rec = (async () => {
    while (recording) {
      try {
        await page.screenshot({ path: `${OUT}/f${String(frame).padStart(4, "0")}.png` });
        frame++;
      } catch {
        /* page mid-navigation; skip this tick */
      }
      await sleep(150);
    }
  })();

  // ---- sign up ----
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /sign up/i }).click();
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PW);
  await page.getByRole("button", { name: /^sign up$/i }).click();
  await page.getByRole("link", { name: "Workflows" }).waitFor();
  await sleep(700);

  // ---- create a workflow ----
  await page.getByPlaceholder("New workflow name").fill("etl pipeline");
  await page.getByRole("button", { name: "Create" }).click();
  await page.getByRole("button", { name: "Save version" }).waitFor();
  await sleep(500);

  // ---- author a small DAG via the form (deterministic) ----
  const addNode = async (key, type) => {
    await page.getByLabel("node key").fill(key);
    await page.getByLabel("task type").selectOption(type);
    await page.getByRole("button", { name: "Add" }).click();
    await sleep(350);
  };
  // delay nodes complete fast and deterministically via the worker + scheduler
  // timer-wake, so the live animation reaches all-succeeded within the capture
  // window (real HTTP nodes would stall the tail on an external round-trip)
  await addNode("fetch", "delay");
  await addNode("wait", "delay");
  await addNode("transform", "delay");
  await addNode("notify", "delay");

  const link = async (from, to) => {
    await page.getByLabel("edge from").selectOption(from);
    await page.getByLabel("edge to").selectOption(to);
    await page.getByRole("button", { name: "Link" }).click();
    await sleep(300);
  };
  await link("fetch", "wait");
  await link("wait", "transform");
  await link("transform", "notify");
  await sleep(400);

  // ---- show it on the drag canvas ----
  await page.getByRole("button", { name: "Canvas" }).click();
  await sleep(1600);
  await page.screenshot({ path: `${SHOTS}/canvas.png` });

  // ---- save the version + trigger a run ----
  await page.getByRole("button", { name: "Save version" }).click();
  await sleep(700);
  await page.getByRole("button", { name: "Run" }).click();
  await page.waitForURL(/\/runs\//);
  await sleep(600);
  await page.screenshot({ path: `${SHOTS}/run-detail.png` });

  // ---- let the live-run canvas animate to a terminal RUN state ----
  // poll the run state pill specifically (the run is done only when the top
  // badge reads succeeded/failed, not just an early task)
  for (let i = 0; i < 60; i++) {
    const head = await page.locator(".page-head").innerText();
    if (/succeeded|failed|canceled/i.test(head)) break;
    await sleep(500);
  }
  await sleep(2500); // hold on the finished canvas so the GIF lands on success
  await page.screenshot({ path: `${SHOTS}/run-complete.png` });

  recording = false;
  await rec;
  console.log(`captured ${frame} frames`);
  await browser.close();
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
