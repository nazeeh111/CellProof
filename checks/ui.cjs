// Usage: NODE_PATH=... node checks/ui.cjs
const { chromium } = require("playwright");
const { pathToFileURL } = require("node:url");
const { resolve } = require("node:path");
const fs = require("node:fs");
const assert = require("node:assert/strict");
(async () => {
  const options = { headless: true, args: ["--disable-background-networking", "--disable-component-update"] };
  if (process.env.CHROME) options.executablePath = process.env.CHROME;
  const browser = await chromium.launch(options);
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
    await page.context().setOffline(true);
    page.setDefaultTimeout(10000);
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    page.on("request", (req) => {
      if (/^https?:/.test(req.url())) errors.push("External request " + req.url());
    });
    const root = resolve(".work/ui-check");
    fs.mkdirSync(root, { recursive: true });
    await page.goto(pathToFileURL(resolve("studio/index.html")).href);
    await page.evaluate(() => document.fonts.ready);
    assert.deepEqual(errors, []);
    await page.waitForSelector("#ledger tr");
    for (const [width, height] of [
      [1440, 900],
      [1024, 840],
      [768, 1024],
      [390, 844],
      [320, 760],
    ]) {
      await page.setViewportSize({ width, height });
      await page.waitForTimeout(200);
      await page.screenshot({ path: root + "/" + width + ".png", fullPage: true });
      const content = await page.evaluate(() => [
        document.body.scrollWidth,
        document.documentElement.clientWidth,
        document.body.scrollHeight,
      ]);
      console.log(width, content);
      assert(content[0] <= content[1] + 1);
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    const label = await page.locator("#ledger tr").last().allTextContents();
    assert(label.join("").includes("121"), JSON.stringify(label));
    const button = (id) => page.locator("#" + id);
    for (let i = 0; i < 7; i++) {
      await page.locator("#incidentList button").nth(i).click();
      assert((await button("finding").innerText()).includes(" at "));
      await button("after").click();
      assert.equal(await button("after").getAttribute("aria-pressed"), "true");
      await page.locator('[data-tab="causes"]').click();
      if (i === 0) await page.screenshot({ path: root + "/diagnosis.png", fullPage: true });
      await button("mini").click();
      assert.equal(await button("reset").isVisible(), true);
      await button("reset").click();
      await page.locator('[data-tab="checks"]').click();
      assert((await button("checks").innerText()).includes("Original scans"));
      await page.locator('[data-tab="replay"]').click();
      await button("search").click();
      assert((await button("finding").innerText()).includes("Found in"));
    }
    await page.locator("#incidentList button").first().click();
    await button("next").click();
    assert.equal(await button("scrub").inputValue(), "108");
    await button("prev").click();
    await button("play").click();
    await page.waitForTimeout(350);
    await button("play").click();
    assert(Number(await button("scrub").inputValue()) > 107);
    await button("jump").click();
    await button("configure").click();
    await page.locator('[name="scan"]').fill("0");
    await page.locator('#params [type="submit"]').click();
    assert(await button("scenario").isVisible());
    await page.locator('[name="scan"]').fill("8");
    await button("mismatch").check();
    await page.locator('#params [type="submit"]').click();
    assert((await button("settings").innerText()).includes("Scan 8 ms"));
    await button("pauseHere").click();
    assert.equal(await page.locator(".faultSet").count(), 2);
    await page.locator('#params [type="submit"]').click();
    const [dl] = await Promise.all([page.waitForEvent("download"), button("export").click()]);
    await dl.saveAs(root + "/job.json");
    const job = JSON.parse(fs.readFileSync(root + "/job.json"));
    assert.equal(job.scenario.faults.length, 2);
    assert(job.original.rows.length > 500);
    await button("reset").click();
    await button("file").setInputFiles(root + "/job.json");
    await page.waitForFunction(() =>
      document.getElementById("settings").textContent.includes("Alternate dynamics"),
    );
    await page.setViewportSize({ width: 390, height: 844 });
    await button("incidentMobile").selectOption("4");
    assert((await button("title").innerText()).includes("Transfer stalls"));
    await button("viewAll").click();
    await page.locator("#eventList button").first().click();
    assert.equal(await button("scrub").inputValue(), "0");
    assert.deepEqual(errors, []);
    console.log("Scenario editor, replay, inspection, search, navigation, export and reload passed.");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
