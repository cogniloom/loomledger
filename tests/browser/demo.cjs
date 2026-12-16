// Run with Node and an externally installed Playwright. No live server needed.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
async function smoke() {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    const errors = [];
    page.setDefaultTimeout(4000);
    page.on("pageerror", (err) => errors.push(err.message));
    page.on("console", (msg) => {
      if (msg.type() === "error") errors.push(msg.text());
    });
    await page.route("**/*", (route) => {
      const request = route.request();
      const url = new URL(request.url());
      const asset = ["/", "/demo"].includes(url.pathname)
        ? "index.html"
        : url.pathname.match(/^\/static\/([\w.-]+)$/)?.[1];
      if (
        url.origin !== "http://localhost" ||
        request.method() !== "GET" ||
        !asset ||
        asset.startsWith(".")
      ) {
        errors.push(request.method() + " " + url.href);
        return route.abort();
      }
      return route.fulfill({
        path: path.resolve(__dirname, "../../src/loomledger/static", asset),
        headers: {
          "Content-Security-Policy":
            "default-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'",
        },
      });
    });
    const click = (name) =>
      page.getByRole("button", { name, exact: true }).first().click();
    const data = () =>
      page.evaluate(() =>
        window.ledgerDemo.api("overview", { project: "Atlas" }),
      );
    await page.goto("http://localhost/demo");
    await page.waitForSelector(".timeline");
    const initial = await data();
    assert.equal(initial.notes[0].topic, "import-retry-policy");
    assert.equal(initial.notes[0].revision, 3);
    assert.equal(initial.issues.counts.proposed, 2);
    const star = page.locator(".star").nth(1);
    await star.hover();
    await page.waitForSelector(".star-preview:not([hidden])");
    await star.click();
    assert.equal(
      await page.locator(".panel[data-topic]").getAttribute("data-topic"),
      initial.notes[1].topic,
    );
    await page.mouse.move(0, 0);
    await page.keyboard.press("ArrowUp");
    await page.waitForSelector(".timeline");
    await page.locator(".node").first().click();
    assert.equal(await page.locator(".item").count(), 3);
    await page.locator(".node").first().click();
    await click("Collapse");
    await click("Show atlas");
    await click("Compare");
    await page.waitForSelector(".compare");
    await click("Close");
    await click("Approve");
    await page.click("dialog .primary");
    await page.waitForSelector(".timeline");
    assert.equal((await data()).issues.counts.proposed, 1);
    await click("Edit");
    await page.getByLabel("Note", { exact: true }).fill("Transient change");
    await click("Save note");
    await page.waitForSelector("text=Transient change");
    await click("Feedback");
    await click("Submit feedback");
    await page.waitForSelector("text=Feedback saved");
    await click("Close");
    assert.equal((await data()).metrics.helpful, initial.metrics.helpful + 1);
    await click("Archive");
    await page.click("dialog .primary");
    assert.equal(
      (await data()).issues.counts.archived,
      initial.issues.counts.archived + 1,
    );
    assert.equal(
      await page.evaluate(async () => {
        try {
          await window.ledgerDemo.api("memory_commit", {
            project: "Atlas",
            topic: "import-retry-policy",
            expected_revision: 3,
          });
          return false;
        } catch (error) {
          return error.message.includes("conflict");
        }
      }),
      true,
    );
    await page.reload();
    await page.waitForSelector(".timeline");
    const reset = await data();
    assert.equal(reset.notes[0].revision, 3);
    assert.equal(reset.notes[0].body, initial.notes[0].body);
    assert.deepEqual(reset.metrics, initial.metrics);
    assert.deepEqual(errors, []);
    console.log("Isolated dashboard demo passed");
  } finally {
    await browser.close();
  }
}
smoke().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
