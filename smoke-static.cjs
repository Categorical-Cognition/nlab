const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const base = process.argv[2] || "http://127.0.0.1:8418";
const titles = require("./data/site/search-index/titles.json");
const snapshot = require("./data/site/snapshot.json");
const id = name => Object.keys(titles).find(k => titles[k] === name);
const urls = require("./data/site/search-index/urls.json");
const path = name => urls[id(name)];

async function run(browser) {
  const page = await browser.newPage({viewport: {width: 1360, height: 900}});
  const failures = [];
  page.setDefaultTimeout(12000);
  page.on("pageerror", e => failures.push(e.message));
  page.on("console", m => {
    if (m.type() === "error" && !m.text().includes("404")) failures.push(m.text());
  });
  page.on("response", r => {
    if (r.status() >= 400 && !(r.status() === 404 && r.url().includes("/nlab/show/"))) {
      failures.push(r.status() + " " + r.url());
    }
  });
  await page.route("**/*", route => {
    if (new URL(route.request().url()).origin === base) return route.continue();
    failures.push("Outside request: " + route.request().url());
    return route.abort();
  });
  const check = async suffix => {
    await page.waitForURL(base + suffix, {waitUntil: "domcontentloaded"});
    await page.locator(".mirror-note").waitFor();
    assert.equal(await page.locator("#revision a[href*='ncatlab.org/nlab/']").count(), 0);
    console.log("OK", suffix, await page.title());
  };
  const search = async (query, selector="#searchField") => {
    await page.locator(selector).fill(query);
    await page.locator(selector).press("Enter");
  };
  const capture = async name => {
    await page.evaluate(() => document.fonts.ready);
    if (process.env.PREVIEW) await page.screenshot({path: process.env.PREVIEW + "/" + name + ".png"});
  };
  await page.goto(base + "/");
  await check("/");
  assert.equal(await page.locator("#pageName img").evaluate(i => i.naturalWidth > 0), true);
  await capture("static-home");
  await page.getByText("theorem environments",{exact:true}).first().click();
  await check(path("HowTo") + "#DefinitionTheoremProofEnvironments");
  assert.equal(await page.locator(":target").count(),1);
  await page.goBack();
  await search("category theory", "#gsearch input");
  await check(path("category theory"));
  await page.locator('a[href="' + path("category") + '"]:visible').first().click();
  await check(path("category"));
  assert(await page.locator("math").count() > 10);
  for (const [q, title] of [["∞-categories","infinity-category"],["Z+ ring","Z+ ring"],
                           ["3/2 conjecture","3/2 conjecture"],["Heyting field","Heyting field"]]) {
    await search(q);
    await check(path(title));
  }
  assert.equal(await page.locator('a.maruku-ref[href="#TheDefinition"]').first().textContent(),"1.1");
  await page.locator("math:visible").first().dblclick();
  await page.locator("dialog").waitFor();
  await page.keyboard.press("Escape");
  await page.evaluate(() => window.print = () => { window.printed = true; });
  await page.locator("#print-article").click();
  assert(await page.evaluate(() => window.printed));
  await page.goto(base + "/nlab/show/Yoneda+lemma/");
  await check(path("Yoneda lemma"));
  await page.goto(base + "/p/1151/");
  await check("/nlab/show/cohomology/");
  await page.goto(base + "/p/17/#DefinitionTheoremProofEnvironments");
  await check("/nlab/show/HowTo/#DefinitionTheoremProofEnvironments");
  for (const name of ["Set", "set"]) {
    await search(name);
    await check("/nlab/show/" + name + "/");
    assert.equal(await page.title(), name + " in nLab");
  }
  await page.goto(base + "/nlab/show/%E2%88%9E-categories");
  await check(path("infinity-category"));
  await page.goto(base + path("2-groupoid"));
  await check(path("2-groupoid"));
  const labels = page.locator("#revision svg foreignObject math:visible");
  assert(await labels.count() >= 25);
  if (process.env.PREVIEW) await page.locator("#revision svg").first()
    .screenshot({path: process.env.PREVIEW + "/static-2-groupoid.png"});
  await page.locator('.navigation a[href="/nlab/page_categories/"]').click();
  await page.locator('a[href="/nlab/all_pages/algebra/"]').click();
  await check("/nlab/all_pages/algebra/");
  assert(await page.locator(".directory a").count() > 1);
  await page.locator("a[accesskey=U]").click();
  await check("/nlab/latest_revisions/");
  await page.locator("a[accesskey=A]").click();
  await check("/nlab/all_pages/");
  assert.equal(await page.locator(".directory a").count(), snapshot.articles);
  await search("higher categor");
  await page.locator("#search-results li a").first().waitFor();
  await search("homotopy colimit presheaf");
  await page.locator("#search-results h2").filter({hasText:"Articles containing"}).waitFor();
  await page.locator("#search-results a").first().click();
  await page.locator("#revision").waitFor();
  await page.setViewportSize({width:390,height:844});
  await page.goto(base + "/");
  await capture("static-phone");
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  assert.deepEqual(failures, []);
  console.log("Static checks passed. All requests stayed on the mirror.");
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.BROWSER, headless: true });
  try { await run(browser); } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
