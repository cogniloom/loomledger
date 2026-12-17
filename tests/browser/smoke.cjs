const { chromium } = require("playwright");
const assert = require("node:assert/strict");
async function smoke() {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({
      viewport: { width: 1366, height: 768 },
    });
    page.setDefaultTimeout(5000);
    const errors = [];
    page.on("pageerror", (err) => errors.push(err.message));
    page.on("console", (msg) => {
      if (msg.type() === "error") errors.push(msg.text());
    });
    page.on("response", (response) => {
      if (!response.ok()) errors.push(response.url());
    });
    const click = (name) =>
      page.getByRole("button", { name, exact: true }).click();
    const field = (name) => page.getByLabel(name, { exact: true });
    const note = async (topic, body) => {
      await field("Topic").fill(topic);
      await field("Note").fill(body);
      await field("Source").fill("docs/example.md");
    };
    const save = async () => {
      await click("Save note");
      await page.waitForSelector(".timeline");
    };
    await page.goto(process.argv[2]);
    await field("Access key").fill(process.env.FIXTURE);
    await click("Sign in");
    await page.click("text=New project");
    await field("Project identifier").fill("Atlas");
    await click("Create");
    await page.waitForSelector("text=Record a decision");
    await page.click("text=New note");
    await note(
      "memory/test",
      "Sample <b>safe html</b> ".repeat(14) + "precipitation",
    );
    await save();
    assert.equal(await page.locator("main b").count(), 0);
    await click("Preview Codex recall");
    await click("Run preview");
    await page.waitForSelector("text=No matching active notes");
    await click("Close");
    await click("Review queue");
    await click("Approve");
    await page.click("dialog .primary");
    await click("Memory atlas");
    await click("Preview Codex recall");
    await click("Run preview");
    await page.waitForSelector("dialog .panel");
    await click("Close");
    await page
      .getByRole("button", { name: "Compare", exact: true })
      .first()
      .click();
    await page.waitForSelector(".compare");
    await click("Close");
    const search = page.getByRole("searchbox");
    await search.fill("precipitation");
    await page.waitForSelector(".list .item");
    await click("Feedback");
    await page.locator("dialog select").selectOption("outdated");
    await click("Submit feedback");
    await page.waitForSelector("text=Feedback saved");
    await click("Close");
    await click("Handoffs");
    await page.click("text=New handoff");
    await note("handoff/demo", "Finish migration");
    await field("Branch").fill("main");
    await field("Commit").fill("abc123");
    await field("Next steps").fill("Run unit tests");
    await save();
    await page.waitForSelector("text=Run unit tests");
    await page.setViewportSize({ width: 380, height: 800 });
    await click("Failed approaches");
    await page.click("text=Record failure");
    await note("failure/demo", "Cache contention");
    await field("When to reconsider").fill("When the driver changes");
    await save();
    await page.waitForSelector("text=When the driver changes");
    assert.equal(await page.evaluate(() => document.body.scrollWidth), 380);
    await click("Devices");
    await click("Pair ChatGPT");
    assert.equal(
      await field("MCP server URL").inputValue(),
      "https://memory.example/mcp",
    );
    assert.equal(await field("Role").inputValue(), "reader");
    await click("Generate pairing code");
    assert.equal(
      (await field("One-time pairing code").inputValue()).length,
      32,
    );
    await click("Close");
    await page.click("text=Issue key");
    await field("Name").fill("testing");
    await click("Issue");
    await page.waitForSelector("dialog code");
    await click("Close");
    await click("Usage");
    await page.waitForSelector("progress");
    await page.waitForSelector("text=Estimated input tokens trimmed");
    await page.waitForSelector("text=Outdated ratings");
    await click("Backups");
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      click("Download SQLite backup"),
    ]);
    assert.equal(await download.failure(), null);
    await click("Sign out");
    await page.waitForSelector(".login");
    assert.deepEqual(errors, []);
    console.log("Dashboard smoke test passed");
  } finally {
    await browser.close();
  }
}
smoke().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
