// Exercise the working tree in a disposable forest. No URL or existing save is accepted.
import assert from "node:assert/strict";
import type { Browser, Page } from "playwright";
import { acquainted, arrive, ready, submit, withForest, WORDS } from "../../../../test/browser.ts";
import type { ForestHandle } from "../../../../test/browser.ts";
import type { Fire, Forest, Volume } from "../../../../web/src/contract.ts";

const findings: string[] = [];
function check(ok: boolean | undefined, message: string) {
  if (!ok) findings.push(message);
}

// Keep the setup off screen. Only the return scene inherits a local bookmark.
async function playScene(fern: Page, url: string, mode: string) {
  const guest = mode === "--play-guest";
  const storageState = guest ? undefined : await fern.context().storageState();
  const viewport = guest ? {width:375, height:812} : fern.viewportSize();
  const chromium = fern.context().browser()!.browserType();
  await fern.close();
  const visible = await chromium.launch({headless:false});
  try {
    const page = await visible.newPage({viewport, storageState: storageState!, hasTouch:true, reducedMotion:"reduce"});
    await acquainted(page);
    const closed = new Promise(resolve => page.once("close", resolve));
    await page.goto(url);
    if (guest) {
      await page.locator('#form[data-mode="enter"][aria-busy="false"]').waitFor();
      assert.equal(await page.inputValue("#query"), "");
    } else {
      await page.locator('#scene[data-fire="burning"]').waitFor({state:"attached"});
      assert(!await page.locator("#news button").isVisible(), "Expected a return after the notice");
    }
    console.log("Ready for play. The game clock is paused. Close the tab to discard this forest.");
    await closed;
  } finally {
    await visible.close();
  }
}

async function exercise(browser: Browser, url: string, advance: ForestHandle["advance"], selected: string | undefined, interactive: string | null | undefined) {
  const errors: (string | [number, string])[] = [];
  const button = (p: Page, name: string) => p.getByRole("button", {name, exact:true});
  async function say(p: Page, text: string) {
    await ready(p);
    await submit(p, text);
    await ready(p);
  }
  async function join(name: string, width=390, height=844) {
    const p = await browser.newPage({viewport:{width,height}, hasTouch:true, reducedMotion:"reduce"});
    await acquainted(p);
    p.setDefaultTimeout(12000);
    p.on("pageerror", e => errors.push(e.message));
    p.on("response", r => { if (r.status() >= 400) errors.push([r.status(),new URL(r.url()).pathname]); });
    await p.goto(url);
    await p.waitForSelector("#line:not(:empty)");
    await ready(p, "enter");
    await arrive(p, name);
    await say(p, "spark");
    await p.locator('#scene[data-fire="burning"]').waitFor();
    return p;
  }
  // Read a fresh server snapshot, independent of the page's cached state.
  async function snapshot(p: Page): Promise<Forest> {
    const at = await p.evaluate(()=>sessionStorage.getItem("spark-here")!);
    const res = await p.request.get(url+"/api/forest", {params:{at}});
    assert(res.ok());
    return res.json();
  }
  async function saved(p: Page) {
    const {campsites, you, last} = await snapshot(p);
    const home = campsites.find(c => c.name===you)!;
    return {home, turn:last?.id};
  }
  async function returnTo(p: Page, stage: Fire | "") {
    await p.reload();
    await ready(p, "say");
    await p.locator('#scene[data-fire="'+stage+'"]').waitFor();
  }
  // Measure before Playwright scrolls a control into view. A clipped line
  // is a reason to inspect the screen, not evidence that someone missed it.
  async function firstView(p: Page, region: string, selector: string) {
    return p.locator(region).locator(selector).evaluateAll((items, region) => {
      const row = document.querySelector(region)!.getBoundingClientRect();
      return items.map(item => {
        const b = item.getBoundingClientRect();
        const w = Math.min(row.right, innerWidth, b.right) - Math.max(0, row.left, b.left);
        const h = Math.min(row.bottom, innerHeight, b.bottom) - Math.max(0, row.top, b.top);
        const fit = w <= 0 || h <= 0 ? "outside" : w < b.width || h < b.height ? "partial" : "full";
        return {text:item.textContent, fit};
      });
    }, region);
  }
  async function observe(p: Page, when: string) {
    const choices = await firstView(p, "#picks", "button:visible");
    console.log(when, p.viewportSize(), {line:(await p.innerText("#line")).trim(), choices});
    return choices.map(choice => choice.text);
  }
  // The Chronicle's Spells page lists every lesson this visitor can preview.
  async function spells(p: Page) {
    await p.tap("#folio");
    await button(p, "Spells").click();
    await p.locator("#paper .word").first().waitFor();
  }

  async function dialogue() {
    const ash = await join("Ash");
    // Hours in, sparks drift. A touch settles the fire, spends no turn and says nothing of itself in the Chronicle.
    advance(18 * 3600);
    await returnTo(ash, "wild");
    const before = await saved(ash);
    await ash.tap("#listen");
    await ready(ash, "say");
    assert.deepEqual(await observe(ash, "wild"), []);
    assert.match(await ash.innerText("#line"), /Sparks are drifting out past the fire pit/);
    assert.deepEqual(await saved(ash), before, "Listening spent a turn");
    await ash.tap("#pit");
    await ash.locator('#scene[data-fire="burning"]').waitFor();
    await ready(ash, "say");
    assert.equal((await saved(ash)).turn, before.turn, "Touching the fire spent a turn");
    // A fire goes out when someone's words put it out. Then only the dead campfire is there, and touching it is a spark.
    await say(ash, "snuff");
    await returnTo(ash, "");
    const out = await saved(ash);
    assert.equal(out.turn, before.turn! + 1);
    assert(await ash.locator("#listen").isHidden() && await ash.locator("#form").isHidden(), "Nobody is there without a fire");
    assert.equal(await ash.innerText("#line"), "");
    await ash.tap("#pit");
    await ash.locator('#scene[data-fire="burning"]').waitFor();
    await ready(ash, "say");
    assert.equal((await saved(ash)).turn, out.turn! + 1);
    await ash.close();
  }

  async function borrow(p: Page, title: string, words: string) {
    const before = await saved(p);
    await p.tap("#where");
    await p.fill("#query", title);
    await p.tap("#find");
    await p.locator("#memoryWords").filter({hasText:words}).waitFor();
    await p.tap("#borrow");
    await ready(p, "preview");
    assert.equal(await p.inputValue("#text"), words);
    assert.deepEqual(await saved(p), before, "Looking up a witnessed use changed the campsite");
  }

  async function transfer() {
    // Start each use by a fire, with green lichen. The inherited step turns the lichen
    // silver. The new one goes on to turn it yellow.
    const fern = await join("Cinder Vale");
    const parent = "wake the coals", child = "welcome home";
    await say(fern, parent+" means turn silver");
    await ready(fern, "confirm");
    await say(fern, "Yes, try it");
    await ready(fern, "say");
    const first = await saved(fern);
    assert.equal(first.home.fire, "burning");
    assert.equal(first.home.lichen, "silver");
    const left = await saved(fern);
    await fern.goto("about:blank");
    const moss = await join("Moss", 1280, 720);
    const second = await saved(moss);
    assert(!(await snapshot(moss)).phrases.includes(parent));
    await borrow(moss,"Cinder Vale",parent);
    await say(moss, child+" means "+parent+", then turn yellow");
    await ready(moss, "confirm");
    assert((await moss.innerText("#line")).includes(parent));
    assert.deepEqual(await saved(moss), second, "Starting a variation ran the borrowed phrase");
    await say(moss, "Yes, try it");
    await ready(moss, "say");
    const woven = await saved(moss);
    assert.equal(woven.home.fire, "burning");
    assert.equal(woven.home.lichen, "yellow");
    await moss.close();
    advance(1200);
    if (interactive === "--play-guest") return playScene(fern, url, interactive);
    // A return opens inside the campsite, with the notice of what changed.
    await fern.goto(url);
    await ready(fern, "say");
    await fern.locator('#scene[data-fire="burning"]').waitFor();
    const before = await saved(fern);
    assert.deepEqual(before.home, left.home, "Home changed while nobody was there");
    const personal = fern.locator("#news.personal");
    const news = await personal.waitFor({timeout:5000}).then(() => personal.innerText(), () => "");
    console.log("Teacher on return", news);
    check([parent,child,"Moss"].every(word => news.includes(word)), "The return notice did not name both expressions and the second campsite");
    const notice = fern.locator("#news button");
    assert(!(await snapshot(fern)).phrases.includes(child), "A notice became a local cast");
    await observe(fern, "first return");
    const phone = fern.viewportSize();
    await fern.setViewportSize({width:1280, height:720});
    await observe(fern, "same return at desktop width");
    await fern.setViewportSize(phone!);

    // A later visit has the same need, but the personal notice was already shown.
    // Keep the clock still and leave the new words unused.
    await returnTo(fern, "burning");
    check(!await notice.isVisible(), "The same notice offered its preview again after reload");
    const original = await observe(fern, "reload before asking");
    assert(!original.includes(child) && !original.includes(parent));
    assert.deepEqual(await saved(fern), before, "Reading a notice or reloading changed the campsite");
    if (interactive) return playScene(fern, url, interactive);

    // Another visitor knows only the place name. The map opens once they have taken a path of their own,
    // and from there looking a campsite up sends nothing and changes nothing.
    const guest = await join("Birch", 375, 812);
    const posts: string[] = [];
    guest.on("request", r=>{ if (r.method()==="POST") posts.push(r.url()); });
    await guest.tap("#where");
    await guest.fill("#query","Cinder Vale");
    await guest.tap("#find");
    await guest.locator("#memory").waitFor();
    assert.equal(await guest.innerText("#memoryWords"), "“wake the coals”");
    const witnessed = await guest.innerText("#memoryUse");
    assert.equal(witnessed, "The lichen turned silver.");
    assert(!(await guest.innerText("#mapNotes")).includes(child));
    // By a fire of their own, the guest may preview the words there.
    assert(await guest.locator("#borrow").isVisible());
    console.log("Guest location", await guest.innerText("#result"));
    const notes = guest.locator("#mapNotes");
    for (const [width,height] of [[375,812],[320,568],[1280,720]] as const) {
      await guest.setViewportSize({width,height});
      await notes.evaluate(n => { n.scrollTop = 0; });
      const lines = await firstView(guest, "#mapNotes", "#memoryWords, #memoryUse");
      console.log("Guest before scrolling", guest.viewportSize(), lines);
      if (lines.at(-1)!.fit !== "full") {
        await notes.evaluate(n => { n.scrollTop = n.scrollHeight; });
        const [use] = await firstView(guest, "#mapNotes", "#memoryUse");
        console.log("Guest memory after scrolling", guest.viewportSize(), use!.fit);
        check(use!.fit === "full", "Guest cannot reveal the full memory at "+width+" × "+height);
      }
    }
    await guest.setViewportSize({width:375,height:812});
    await guest.fill("#query","Cinder");
    await guest.tap("#find");
    await guest.locator("#memory").waitFor({state:"hidden"});
    assert.deepEqual(posts,[]);
    await guest.close();
    assert.deepEqual(await saved(fern), before, "A visit changed the keeper's game");
    console.log("Guest saw a witnessed use. No posts or moves.");
    await spells(fern);
    await fern.locator("#paper .word").filter({hasText:parent}).first().click();
    await ready(fern,"preview");
    assert.match(await fern.innerText("#line"), /turn silver/);
    assert.doesNotMatch(await fern.innerText("#line"), /yellow/);
    await button(fern,"Cancel").click();
    await fern.tap("#listen");
    await ready(fern,"say");
    assert.deepEqual(await observe(fern,"after listening"), []);
    await borrow(fern,"Moss",child);
    assert.match(await fern.innerText("#line"), /yellow/);
    await button(fern,"Cast").waitFor();
    assert.deepEqual(await saved(fern), before, "Preview submitted a turn or changed the home");
    const [use] = await Promise.all([
      fern.waitForRequest(r => r.url()===url+"/api/say"),
      button(fern,"Cast").click()
    ]);
    const {text, source}: {text: string; source: string} = use.postDataJSON();
    assert.equal(text, child);
    assert.equal(source, "map");
    console.log("Scripted reuse via", source);
    await ready(fern);
    await fern.locator('#scene[data-lichen="yellow"]').waitFor();
    const after = await saved(fern);
    assert.equal(after.turn, woven.turn!+2, "Expected only the guest's spark and this cast after the second lesson");
    assert.equal(after.home.fire, "burning");
    assert(after.home.lichen === "yellow" && (before.home.lichen ?? "green") !== "yellow");
    console.log("Original turned the lichen silver. Variation went on to yellow.");

    // Compare the Chronicle's evidence with the two real turns and the displayed entry.
    const [response] = await Promise.all([
      fern.waitForResponse(r => r.url()===url+"/api/book"),
      fern.tap("#folio")
    ]);
    const {words, pages}: Volume = await response.json();
    assert(pages.some(page => page.words===parent && page.line===witnessed),
           "The guest map and the Chronicle disagree about the original effect");
    const memory = words.find(row => row.words===child)?.memory;
    check(memory?.places===2 && memory.moments.some(m=>m.issue===woven.turn && m.title==="Moss")
          && memory.moments.some(m=>m.issue===after.turn && m.title==="Cinder Vale"),
          "Chronicle could not trace the new expression to both turns");
    check(words.find(row => row.words===parent)?.memory?.woven.includes(child),
          "The original lesson did not lead back to the new expression");
    await fern.locator("#paper article").first().waitFor();
    await button(fern, "Spells").click();
    const entry = fern.locator("#paper article").filter({has:fern.locator(":scope > .word").filter({hasText:child})}).first();
    await entry.locator("summary").click();
    const articles = await fern.locator("#paper article").allInnerTexts();
    check(articles.some(text => [parent,child,"Moss","Cinder Vale"].every(word=>text.includes(word))),
          "The rendered Chronicle did not connect both places and expressions");
    assert.deepEqual(await saved(fern), after, "Reading changed the campsite or submitted a turn");
    await fern.close();
  }

  for (const scenario of [dialogue, transfer]) {
    if (selected && selected!==scenario.name) continue;
    const count = findings.length;
    await scenario();
    const n = findings.length-count;
    const label = interactive && scenario === transfer ? interactive+" setup only" : scenario.name;
    console.log(label, n, n===1 ? "finding" : "findings");
  }
  assert.deepEqual(errors, []);
}

async function run() {
  const args = process.argv.slice(2);
  const usage = "node .agents/skills/spark-forest/scripts/check_return.ts [dialogue|transfer] [--play-guest|--play-return]";
  const interactive = ["--play-guest","--play-return"].includes(args.at(-1)!) ? args.pop() : null;
  if (args.length===1 && args[0]==="--help") return console.log(usage);
  if (args.length>1 || (args.length && !["dialogue","transfer"].includes(args[0]!)) ||
      (interactive && args.length && args[0] !== "transfer")) {
    throw Error(usage);
  }
  const { chromium } = await import("playwright");
  // Words spoken at three campsites bring the aurora, so Ash has its own for putting a fire out.
  await withForest({words:{...WORDS, snuff:WORDS.hush}}, async ({url, advance}) => {
    const browser = await chromium.launch();
    try {
      await exercise(browser, url, advance, args[0], interactive);
      if (findings.length) {
        console.log("Review these observations", findings);
        process.exitCode = 1;
      }
    } finally {
      await browser.close();
    }
  });
}
await run().catch(e => { console.error("Incomplete return check", e); process.exitCode=2; });
