// Run against the local server with Playwright available on NODE_PATH.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

const base = "http://127.0.0.1:8417";
async function run(browser) {
  const page = await browser.newPage({viewport: {width: 1360, height: 900}});
  const errors = [];
  page.setDefaultTimeout(8000);
  await page.route("**/*", route => {
    const url = route.request().url();
    if (new URL(url).origin === base) return route.continue();
    errors.push("Unexpected request " + url);
    return route.abort();
  });
  page.on("pageerror", error => errors.push(error.message));
  page.on("response", response => {
    if (response.status() >= 400) errors.push(response.status() + " " + response.url());
  });
  page.on("console", message => {
    if (message.type() === "error") errors.push(message.text());
  });
  const check = async (path) => {
    await page.waitForURL(base + path, {waitUntil: "domcontentloaded"});
    assert.equal(await page.locator("#pageName").count(), 1);
    assert.deepEqual(await page.locator("a[href], form[action]").evaluateAll(nodes =>
      nodes.map(el => el.href || el.action).filter(value => /^https?:\/\/(www\.)?ncatlab\.org\/nlab\b/.test(value))
    ), []);
    console.log(path, await page.title());
  };
  const search = async (term, selector = "#searchField") => {
    await page.locator(selector).fill(term);
    await page.locator(selector).press("Enter");
  };
  const capture = async name => {
    await page.evaluate(() => document.fonts.ready);
    if (process.env.PREVIEW) await page.screenshot({path: process.env.PREVIEW + "/" + name + ".png"});
  };
  try {
    await page.goto(base + "/");
    await check("/nlab/show/HomePage");
    await capture("home");
    const context = page.locator(".rightHandSide .clickDown").first();
    await context.hover();
    await context.locator(".hide").first().waitFor({state:"visible"});
    await page.locator("#searchField").hover();
    await page.getByText("theorem environments", {exact:true}).first().click();
    await check("/nlab/show/HowTo#DefinitionTheoremProofEnvironments");
    assert.equal(await page.locator(":target").count(), 1);
    await page.goBack();
    await search("category theory", "#gsearch input");
    await check("/nlab/show/category+theory");
    await capture("theory");
    await page.locator('a[href="/nlab/show/categories"]:visible').first().click();
    await check("/nlab/show/category");
    assert(await page.locator("math").count() > 10);
    await capture("category");
    await page.goto(base + "/nlab/show/Z%2B+ring");
    await check("/nlab/show/Z%2B+ring");
    await page.goto(base + "/nlab/show/3%2F2+conjecture");
    await check("/nlab/show/3%2F2+conjecture");
    await search("∞-categories");
    await check("/nlab/show/infinity-category");
    await search("Heyting field");
    await check("/nlab/show/Heyting+field");
    await capture("heyting");
    assert.equal(await page.locator('a.maruku-ref[href="#TheDefinition"]').first().textContent(), "1.1");
    await page.locator("math:visible").first().dblclick();
    await page.locator("dialog").waitFor();
    await page.keyboard.press("Escape");
    await page.locator("a#view_print, a[accesskey=p]").first().click();
    await check("/nlab/print/Heyting+field");
    await page.getByText("Return to article", {exact:true}).click();
    await check("/nlab/show/Heyting+field");
    await page.getByText("Categories", {exact:true}).first().click();
    await check("/nlab/page_categories");
    await page.locator('a[href="/nlab/all_pages/algebra"]').click();
    await check("/nlab/all_pages/algebra");
    assert(await page.locator(".directory a").count() > 1);
    await page.locator("a[accesskey=U]").click();
    await check("/nlab/latest_revisions");
    await page.locator("a[accesskey=A]").click();
    await check("/nlab/all_pages");
    assert.equal(await page.locator(".directory a").count(), 20822);
    await search("higher categor");
    await check("/nlab/search?query=higher+categor");
    assert(await page.locator(".directory a").count() > 1);
    const missing = await page.request.get(base + "/nlab/show/axiom+of+inequality+spaces");
    assert.equal(missing.status(), 404);
    assert.match(await missing.text(), /Page missing from this snapshot/);
    await page.setViewportSize({width:390,height:844});
    await page.goto(base + "/");
    await capture("phone");
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(errors, []);
    console.log("Browser checks passed, no outside requests.");
  } finally {
    if (errors.length) console.error(errors.slice(0,10));
  }
}

(async () => {
  const browser = await chromium.launch({executablePath: process.env.BROWSER, headless: true});
  try { await run(browser); } finally { await browser.close(); }
})().catch(e => {console.error(e); process.exitCode = 1;});
