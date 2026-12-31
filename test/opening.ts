// The way in: who meets the cover, who is only asked for a name, and who goes straight back to their campsite.
import assert from "node:assert/strict";
import { chromium, type Browser, type BrowserContextOptions } from "playwright";
import { ready, shots, submit, withForest, WORDS } from "./browser.ts";

const shoot = shots(process.argv[2]);
const LIGHT = 'game.enter("Alder")\nfor words in ("spark", "frost"): game.Dialogue("Alder").respond("say", {"text": words})\ngame.PENDING.join()';
const errors: string[] = [];
async function newcomer(browser: Browser, options: BrowserContextOptions = {}) {
  const context = await browser.newContext({viewport:{width:390, height:844}, reducedMotion:"reduce", ...options});
  const page = await context.newPage();
  page.on("pageerror", e => errors.push(e.message));
  return page;
}

await withForest({}, async ({url}) => {
  const browser = await chromium.launch({args:["--enable-unsafe-swiftshader"]});
  try {
    // Nobody has been here, so there is no light to follow.
    const p = await newcomer(browser), posts: string[] = [];
    p.on("request", r => { if (r.method() === "POST") posts.push(r.postData() ?? ""); });
    await p.goto(url);
    const door = p.locator("#opening");
    await p.locator("#play").waitFor();
    await shoot(p, "cover");
    assert.equal(await p.title(), "Spark Forest");
    // There is no way round the question, so nobody misses who shares this forest.
    for (let i = 0; i < 3; i++) await p.keyboard.press("Escape");
    await p.locator("#play").click();
    await p.locator("#visitor").waitFor();
    for (let i = 0; i < 3; i++) await p.keyboard.press("Escape");
    assert.match(await p.innerText("#visitorHelp"), /Anyone can see this name.*recorded for research/s);
    await shoot(p, "name");
    await p.fill("#visitor", "Fern");
    await p.keyboard.press("Enter");
    await door.waitFor({state:"hidden"});
    await ready(p, "enter");
    assert.match(await p.innerText("#line"), /^Type a name to start a campsite/);
    assert.equal(await p.innerText("#going"), "Going by Fern · Change");
    await shoot(p, "map-unlit");
    // Changing a name can be thought better of.
    await p.locator("#going").click();
    assert.doesNotMatch(await p.innerText("#visitorHelp"), /recorded for research/, "the notice is given once, before anyone plays");
    await p.fill("#visitor", "Bracken");
    await p.keyboard.press("Escape");
    await door.waitFor({state:"hidden"});
    assert.equal(await p.innerText("#going"), "Going by Fern · Change");
    assert.deepEqual(posts, [], "nothing is said to the forest before a visitor enters");
    // One name and one Enter, and they are there.
    await submit(p, "Fernhollow");
    await ready(p, "say");
    assert.equal(await p.innerText("#placard span"), "Fernhollow");
    // There is nowhere to write until the campfire is touched, so the keyboard is at the campfire.
    await p.waitForFunction(() => document.activeElement?.id === "pit");
    assert.equal(JSON.parse(posts[0]!).visitor, "Fern");
    await p.reload();
    await ready(p, "say");
    assert(await door.isHidden(), "a returning visitor goes straight back");

    // Someone sent a link is asked the name, then goes to that campsite. Skipping is an answer.
    const q = await newcomer(browser);
    await q.goto(url + "/Fernhollow");
    await q.locator("#visitor").waitFor();
    assert(await q.locator("#play").isHidden());
    await q.locator("#skip").click();
    await ready(q, "say");
    assert.equal(await q.innerText("#placard span"), "Fernhollow");
    await q.reload();
    await ready(q, "say");
    assert(await q.locator("#opening").isHidden());

    // A browser that keeps nothing between visits still knows where this tab is, so a reload does not ask again.
    const t = await newcomer(browser);
    await t.addInitScript(() => Object.defineProperty(window, "localStorage", {get() { throw new DOMException("denied", "SecurityError"); }}));
    await t.goto(url + "/Fernhollow");
    await t.locator("#skip").click();
    await ready(t, "say");
    await t.reload();
    await ready(t, "say");
    assert(await t.locator("#opening").isHidden());

    // Every screen fits, whatever its shape.
    for (const [name, width, height] of [["small",320,568],["wide",1440,900],["sideways",740,360],["tablet",820,1180]] as const) {
      const s = await newcomer(browser, {viewport:{width, height}});
      await s.goto(url);
      await s.locator("#play").waitFor();
      await shoot(s, "cover-"+name);
      const outside = (ids: string[]) => s.evaluate(ids => ids.filter(id => {
        const box = document.querySelector(id)!.getBoundingClientRect();
        return box.top < 0 || box.left < 0 || box.bottom > innerHeight || box.right > innerWidth;
      }), ids);
      assert.deepEqual(await outside(["#cover img", "#openingTitle", "#play"]), [], name);
      await s.locator("#play").click();
      await shoot(s, "name-"+name);
      assert.deepEqual(await outside(["#askName", "#visitor", "#skip", "#goOn", "#visitorHelp"]), [], name);
      await s.fill("#visitor", "Wren of the Farthest Hollow");
      await s.locator("#goOn").click();
      await ready(s, "enter");
      assert.deepEqual(await outside(["#going", "#text", "#send"]), [], name);
      await shoot(s, "map-"+name);
      await s.context().close();
    }
  } finally { await browser.close(); }
});

await withForest({setup:LIGHT, words:WORDS}, async ({url}) => {
  const browser = await chromium.launch({args:["--enable-unsafe-swiftshader"]});
  try {
    const p = await newcomer(browser);
    await p.goto(url);
    await p.locator("#play").click();
    await p.locator("#skip").click();
    await ready(p, "enter");
    assert.match(await p.innerText("#line"), /^Tap a light to visit a campsite\./);
    assert(await p.locator("#going").isHidden(), "someone who gave no name is not asked again");
    await shoot(p, "map-lit");
  } finally { await browser.close(); }
});
assert.deepEqual(errors, []);
console.log("A newcomer meets the cover and is asked a name once; a link leads to its campsite; a return goes straight back.");
