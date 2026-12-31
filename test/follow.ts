// A light shows the way there. A name shows the way back.
// One real forest and several separate browsers: a visitor lights a fire, a stranger who knows no name sees its
// light and follows it to the same campsite, finds what was left there, tends the fire and puts it out, and the
// name still leads there afterwards. Fireflies lead to a fire just put out for as long as they stay. Nothing is made
// along the way, and a light that has gone leads nowhere.
import assert from "node:assert/strict";
import { chromium, type Browser, type Page } from "playwright";
import { acquainted, arrive, light, ready, shots, speak, submit, unfamiliar, until, withForest, type ForestHandle } from "./browser.ts";
import type { Forest } from "../web/src/contract.ts";

const shoot = shots(process.argv[2]);

// Every campsite the forest holds, by the keeper's own count.
const places = (forest: ForestHandle) => JSON.parse(forest.inspect(`
import json
from pathlib import Path
print(json.dumps(sorted(json.loads(p.read_text())["title"] for p in Path("state/local/campsites").glob("*.json"))))`)) as string[];

// A browser nobody has used, and everything the keeper tells it about the forest.
async function visitor(browser: Browser, url: string, onArrival: (page: Page) => Promise<void> = ready) {
  const context = await browser.newContext({viewport:{width:390, height:844}, reducedMotion:"reduce"});
  await acquainted(context);
  const page = await context.newPage(), told: Forest[] = [], faults: string[] = [];
  page.on("pageerror", error => faults.push(String(error)));
  page.on("response", async response => {
    if (new URL(response.url()).pathname === "/api/forest" && response.ok()) told.push(await response.json().catch(() => null));
  });
  await page.goto(url);
  await onArrival(page);
  return {page, told, faults, context};
}
const lightsOn = (page: Page) => page.locator("#lights .light");
// Everything this browser was shown or sent, as text.
const everything = async (page: Page, told: readonly Forest[]) =>
  JSON.stringify(told) + await page.content() + JSON.stringify(await page.evaluate(() => ({...localStorage})));

await withForest({}, async forest => {
  const browser = await chromium.launch();
  try {
    // A visitor takes a path, lights a fire and leaves something there: a colour, and a word of their own.
    const fern = await visitor(browser, forest.url);
    await arrive(fern.page, "Mosslight");
    assert.equal(await lightsOn(fern.page).count(), 0, "The fire where a visitor is has no light to follow");
    await speak(fern.page, "add kindling");
    // Kindling laid and not yet sparked shows nothing to anyone.
    const early = await visitor(browser, forest.url);
    assert.equal(await lightsOn(early.page).count(), 0);
    assert.deepEqual(early.told.at(-1)!.lights, [null]);
    await early.context.close();
    await speak(fern.page, "spark");
    await speak(fern.page, "turn silver");
    await unfamiliar(fern.page, "evening lace");
    await speak(fern.page, "turn teal", "confirm");
    await speak(fern.page, "Yes");
    assert.deepEqual(places(forest), ["Mosslight"]);

    // A stranger opens the forest. It shows a fire, and tells nothing about the place it burns in.
    const ash = await visitor(browser, forest.url);
    const beacon = lightsOn(ash.page);
    await beacon.waitFor();
    assert.equal(await beacon.count(), 1);
    assert.equal(await beacon.getAttribute("aria-label"), "A distant fire, catching. Follow its light.");
    const box = (await beacon.boundingBox())!;
    assert.ok(box.width >= 44 && box.height >= 44, `A light is ${box.width} by ${box.height} pixels to touch`);
    const before = await everything(ash.page, ash.told);
    for (const hidden of ["Mosslight", "mosslight", "evening lace", "silver", "teal"]) {
      assert.ok(!before.includes(hidden), `A stranger was told “${hidden}” before following the light`);
    }
    assert.deepEqual(ash.told.at(-1)!.campsites, []);
    assert.equal(ash.told.at(-1)!.lights!.filter(Boolean).length, 1);
    await shoot(ash.page, "1-a-distant-fire");

    // They touch the light, and arrive where the fire is. Its name is there to be read.
    await ash.page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await ready(ash.page, "say");
    assert.equal(await ash.page.locator("#placard span").innerText(), "Mosslight");
    assert.equal(decodeURIComponent(new URL(ash.page.url()).pathname), "/Mosslight");
    assert.deepEqual(places(forest), ["Mosslight"], "Following a light made a campsite");
    assert.ok(!(await ash.page.locator("#view .stake").isVisible()), "Touching a fire staked a place to make camp");
    // What was left is there: the fire, the colour the spirit was turned, and the word taught here.
    const found = ash.told.at(-1)!, here = found.campsites.find(c => c.name === found.you)!;
    assert.equal(here.title, "Mosslight");
    assert.equal(here.lit, true);
    assert.equal(here.lichen, "teal");
    assert.equal(found.mark, fern.told.at(-1)!.mark, "The two visitors are at different campsites");
    await shoot(ash.page, "2-arrived-by-its-light");

    // Arriving by a light is arriving, and no more. The same words wait as for someone who came by the name.
    const reed = await visitor(browser, forest.url);
    await arrive(reed.page, "Mosslight");
    const named = reed.told.at(-1)!;
    assert.deepEqual(found.phrases, named.phrases);
    assert.deepEqual(found.ideas, named.ideas);
    assert.deepEqual(found.asks, named.asks);
    assert.deepEqual(found.arrival_memory, named.arrival_memory);
    await reed.context.close();

    // The one who followed can tend the fire, and put it out. The one who lit it sees both.
    assert.match(await speak(ash.page, "add log"), /log/i);
    await fern.page.waitForFunction(() => /log/i.test(document.querySelector("#news")?.textContent ?? "") ||
      /log/i.test(document.querySelector("#line")?.textContent ?? ""), null, {timeout:15000});
    await speak(ash.page, "put out the fire");
    assert.equal(JSON.parse(forest.inspect(`
import json, world
from pathlib import Path
c = json.loads(next(Path("state/local/campsites").glob("*.json")).read_text())
print(json.dumps("out" in c and c["out"] >= c["fed"]))`)), true);

    // Fireflies rise over a fire put out, and lead there too. Touching them never offers a new campsite.
    const moth = await visitor(browser, forest.url), glow = lightsOn(moth.page);
    await glow.waitFor();
    assert.equal(await glow.getAttribute("aria-label"), "Fireflies over a distant fire, put out a short while ago. Follow them.");
    assert.match(await moth.page.locator("#rings").getAttribute("aria-label") ?? "", /Fireflies can be followed to where a fire was\./);
    assert.ok(!(await everything(moth.page, moth.told)).includes("Mosslight"), "Fireflies told the name of the place");
    await shoot(moth.page, "2b-fireflies");
    const over = (await glow.boundingBox())!;
    await moth.page.mouse.click(over.x + over.width / 2, over.y + over.height / 2);
    await ready(moth.page, "say");
    assert.equal(await moth.page.locator("#placard span").innerText(), "Mosslight");
    assert.equal(moth.told.at(-1)!.mark, found.mark);
    assert.deepEqual(places(forest), ["Mosslight"], "Following fireflies made a campsite");

    // Once they have gone there is no light. The name still leads there, for someone who never saw it lit.
    forest.advance(601);
    const wren = await visitor(browser, forest.url);
    assert.equal(await lightsOn(wren.page).count(), 0);
    assert.equal(wren.told.at(-1)!.lights!.filter(Boolean).length, 0);
    await arrive(wren.page, "Mosslight");
    assert.equal(wren.told.at(-1)!.mark, found.mark);
    assert.deepEqual(places(forest), ["Mosslight"]);

    // By keyboard, from the map this time, with a second fire lit elsewhere. Wren is at Mosslight and follows the other.
    const moss = await visitor(browser, forest.url);
    await arrive(moss.page, "Fernhollow");
    await light(moss.page);
    await wren.page.click("#where");
    const other = lightsOn(wren.page);
    await other.waitFor();
    assert.equal(await other.count(), 1);
    await other.focus();
    await wren.page.keyboard.press("Enter");
    await ready(wren.page, "say");
    await wren.page.locator("#placard span", {hasText:"Fernhollow"}).waitFor();
    assert.equal(decodeURIComponent(new URL(wren.page.url()).pathname), "/Fernhollow");
    assert.deepEqual(places(forest), ["Fernhollow", "Mosslight"]);
    // The way back to where they were is its name.
    await wren.page.click("#where");
    await wren.page.fill("#query", "Mosslight");
    await wren.page.press("#query", "Enter");
    await wren.page.locator("#visit", {hasText:"Enter Mosslight"}).click();
    await wren.page.locator("#placard span", {hasText:"Mosslight"}).waitFor();

    // A fire put out between being seen and being touched still leads there, by its fireflies.
    const soon = await visitor(browser, forest.url), fading = lightsOn(soon.page);
    await fading.waitFor();
    const flame = (await fading.boundingBox())!;
    // Until it follows, this page hears nothing more of the forest.
    let followed = false;
    soon.page.on("request", request => { followed ||= new URL(request.url()).pathname === "/api/follow"; });
    await soon.page.route("**/api/forest*", route => followed ? route.continue() : route.abort());
    await speak(moss.page, "put out the fire");
    await soon.page.mouse.click(flame.x + flame.width / 2, flame.y + flame.height / 2);
    await ready(soon.page, "say");
    assert.equal(await soon.page.locator("#placard span").innerText(), "Fernhollow");
    assert.deepEqual(places(forest), ["Fernhollow", "Mosslight"]);

    // A light that goes between being seen and being touched leads nowhere, and makes nothing.
    const late = await visitor(browser, forest.url);
    const stale = lightsOn(late.page);
    await stale.waitFor();
    const spot = (await stale.boundingBox())!;
    await late.page.route("**/api/forest*", route => route.abort());
    forest.advance(601);
    await late.page.mouse.click(spot.x + spot.width / 2, spot.y + spot.height / 2);
    await late.page.locator("#line", {hasText:"That light has gone out."}).waitFor();
    await late.page.unroute("**/api/forest*");
    await ready(late.page, "enter");
    assert.equal(new URL(late.page.url()).pathname, "/");
    assert.ok(!(await late.page.locator("#view .stake").isVisible()));
    await stale.waitFor({state:"detached"});
    assert.deepEqual(places(forest), ["Fernhollow", "Mosslight"], "A light that had gone made a campsite");
    await shoot(late.page, "3-the-light-had-gone");

    // A campsite can share the health check's name. Its address must work even without a saved visit.
    const camp = await visitor(browser, forest.url + "/?review=visual");
    await arrive(camp.page, "healthz");
    const link = new URL(camp.page.url());
    assert.equal(link.pathname, "/");
    assert.equal(link.search, "?review=visual");
    const reload = await camp.page.reload();
    assert.match(reload?.headers()["content-type"] ?? "", /^text\/html/);
    await ready(camp.page, "say");
    assert.equal(await camp.page.locator("#placard span").innerText(), "healthz");
    const guest = await visitor(browser, link.href, page => ready(page, "say"));
    assert.equal(await guest.page.locator("#placard span").innerText(), "healthz");
    assert.deepEqual(places(forest), ["Fernhollow", "Mosslight", "healthz"]);
    const health = await fetch(forest.url + "/healthz");
    assert.equal(health.status, 200);
    assert.equal((await health.json()).ready, true);

    for (const {faults} of [fern, ash, moth, wren, moss, soon, late, camp, guest]) assert.deepEqual(faults, []);
    console.log("ok    following a light: seen without a name, followed by touch and by keyboard, tended, put out, found by its fireflies and by name; a light that has gone makes nothing");
  } finally {
    await browser.close();
  }
});

// What the forest shows of its fires from above, in a real browser: danger from its first minute, two fires on one
// spot told apart, and every mark in its place however closely a young forest is framed.
const staged = `
now = world.time.time()
for title, spot, fed in (("Ashford", [-30, 10], 600), ("Birch Low", [26, -12], 2100), ("Birch High", [26, -12], world.EMBERS_SECONDS - 60)):
    game.enter(title, spot)
    c = game.WORLD.of(title)
    c.update(things=["fire pit"], fed=now - fed, live=True)
    game.WORLD.keep(c)
`;
await withForest({setup:staged}, async forest => {
  const browser = await chromium.launch();
  try {
    const {page, faults} = await visitor(browser, forest.url);
    const near = page.locator("#lights .light"), labels = () => near.evaluateAll(all => all.map(one => one.getAttribute("aria-label")).sort());
    await page.waitForFunction(() => document.querySelectorAll("#lights .light").length === 3);
    assert.deepEqual(await labels(), ["A distant fire, blazing. Follow its light.", "A distant fire, burning steadily. Follow its light.",
      "A distant fire, burning steadily. Follow its light."]);
    assert.doesNotMatch(await page.locator("#rings").getAttribute("aria-label") ?? "", /sparks|embers/);
    // One minute on, the third fire's sparks have only begun to drift. The map says so at once.
    forest.advance(61);
    await page.waitForFunction(() => /One fire is down to embers, with sparks drifting past its stones\./
      .test(document.querySelector("#rings")!.getAttribute("aria-label")!));
    // It says what can be seen, and leaves what may come of it to be found out.
    assert.doesNotMatch(await page.locator("#rings").getAttribute("aria-label") ?? "", /threat|danger/);
    assert.equal((await labels()).filter(label => /sparks drifting past its stones/.test(label!)).length, 1);
    assert.doesNotMatch(await page.locator("#rings").getAttribute("aria-label") ?? "", /Ashford|Birch|[Yy]our/);
    // A young forest is framed closely, and each light lies over its own fire.
    const [zoom, off] = await page.evaluate(async () => {
      const rings = await import("/rings.mjs" as string), view = document.querySelector("#view")!.getBoundingClientRect();
      const fires = rings.showing().map((fire: any) => rings.viewAt(fire.at));
      const gaps = [...document.querySelectorAll("#lights .light")].map(light => { const box = light.getBoundingClientRect();
        return Math.min(...fires.map(([x, y]: number[]) => Math.hypot(box.x + box.width / 2 - view.x - x!, box.y + box.height / 2 - view.y - y!))); });
      return [rings.framing().zoom, Math.max(...gaps)] as const;
    });
    assert.equal(zoom, 2);
    assert.ok(off < 1, `A light lies ${off} pixels from its fire`);
    // Two fires on one spot: a touch asks which, and Escape takes the question back.
    const pair = (await near.evaluateAll(all => all.filter(one => !/blazing/.test(one.getAttribute("aria-label")!))
      .map(one => { const box = one.getBoundingClientRect(); return [box.x + box.width / 2, box.y + box.height / 2]; })))[0]!;
    await page.mouse.click(pair[0]!, pair[1]!);
    const choice = page.locator("#lights .light-choice button");
    await choice.first().waitFor();
    assert.equal(await choice.count(), 2);
    // Each choice shows all its words, within the view, and clear of the others.
    assert.ok(await choice.evaluateAll(all => {
      const view = document.querySelector("#view")!.getBoundingClientRect(), boxes = all.map(one => one.getBoundingClientRect());
      return all.every(one => one.scrollWidth <= one.clientWidth && one.scrollHeight <= one.clientHeight)
        && boxes.every(box => box.left >= view.left && box.right <= view.right && box.top >= view.top && box.bottom <= view.bottom && box.height >= 44)
        && boxes[0]!.bottom <= boxes[1]!.top;
    }), "The choice between fires is cut off");
    await shoot(page, "4-two-fires-on-one-spot");
    await page.keyboard.press("Escape");
    await choice.first().waitFor({state:"detached"});
    assert.ok(await page.evaluate(() => document.activeElement!.matches(".light")), "Escape lost the visitor's place");
    // Touching anywhere else takes it back too.
    await page.mouse.click(pair[0]!, pair[1]!);
    await choice.first().waitFor();
    await page.locator("#line").click();
    await choice.first().waitFor({state:"detached"});
    // The fires go on burning while the question stands. It says how they burn now, and leaves the visitor where they were.
    await page.mouse.click(pair[0]!, pair[1]!);
    await choice.nth(1).focus();
    const held = await choice.nth(1).getAttribute("data-choice");
    forest.advance(300);
    await choice.filter({hasText:"Reaching the trees"}).waitFor();
    assert.equal(await page.evaluate(() => (document.activeElement as HTMLElement).dataset.choice), held);
    await choice.filter({hasText:"Reaching the trees"}).click();
    await ready(page, "say");
    assert.equal(await page.locator("#placard span").innerText(), "Birch High");
    // The other fire on the very spot where the visitor is can still be followed by touch, and the map then says so.
    const at = () => page.locator("#rings").getAttribute("aria-label").then(label => label!.match(/where you are, at ([^,]*),/)?.[1]);
    await page.click("#where");
    await page.locator("body.exploring").waitFor();
    assert.equal(await at(), "Birch High");
    const under = (await page.locator("#glades .glade.mine .ground").boundingBox())!;
    await page.mouse.click(under.x + under.width / 2, under.y + under.height / 2);
    await choice.first().waitFor();
    assert.deepEqual((await choice.allInnerTexts()).sort(), ["A distant fire", "Birch High, where you are"]);
    await choice.filter({hasText:"A distant fire"}).click();
    await page.locator("#placard span", {hasText:"Birch Low"}).waitFor();
    assert.equal(await at(), "Birch Low");
    // A place chosen on the closely framed map is the place the campsite is made.
    await page.click("#where");
    await page.locator("body.exploring").waitFor();
    const spot = [-20, -30] as const, on = await page.evaluate(async ([dx, dy]) => {
      const rings = await import("/rings.mjs" as string), view = document.querySelector("#view")!.getBoundingClientRect();
      const [x, y] = rings.viewAt([rings.PITH_AT[0] + dx, rings.PITH_AT[1] + dy]); return [view.x + x, view.y + y] as const;
    }, spot);
    await page.mouse.click(...on);
    await page.fill("#query", "Newmade");
    await page.press("#query", "Enter");
    await page.locator("#placard span", {hasText:"Newmade"}).waitFor();
    const made = JSON.parse(forest.inspect(`
import json
from pathlib import Path
print(json.dumps(next(c["spot"] for c in map(json.loads, (p.read_text() for p in Path("state/local/campsites").glob("*.json"))) if c["title"] == "Newmade")))`)) as number[];
    assert.ok(Math.hypot(made[0]! - spot[0], made[1]! - spot[1]) <= 1.5, `Chosen at ${spot}, made at ${made}`);
    assert.deepEqual(places(forest), ["Ashford", "Birch High", "Birch Low", "Newmade"]);
    assert.deepEqual(faults, []);

    // What is pinned over the forest keeps its place when the frame changes, and the frame belongs to one forest.
    // These replies are the keeper's own, altered on the way to stand for changes that would take an hour to come.
    const framed = async (width: number, height: number, change: (told: any) => any, over: Browser) => {
      const context = await over.newContext({viewport:{width, height}, reducedMotion:"reduce"}), page = await context.newPage(), now = {change};
      await acquainted(context);
      await page.route("**/api/forest*", async route => {
        try { const reply = await route.fetch(); await route.fulfill({response:reply, json:await now.change(await reply.json())}); } catch { /* The page has gone. */ }
      });
      await page.goto(forest.url);
      await ready(page);
      return {page, now, context};
    };
    const zoomed = (page: Page, zoom: number) =>
      until(page, async zoom => (await import("/rings.mjs" as string)).framing().zoom === zoom, zoom, `framed at ${zoom}`);
    const over = (page: Page, dx: number, dy: number) => page.evaluate(async ([dx, dy]) => {
      const rings = await import("/rings.mjs" as string), view = document.querySelector("#view")!.getBoundingClientRect();
      const [x, y] = rings.viewAt([rings.PITH_AT[0] + dx, rings.PITH_AT[1] + dy]); return [view.x + x, view.y + y] as const;
    }, [dx, dy] as const);
    const another = (told: any, spot: readonly [number, number], id: string) => {
      told.glades.push(true); told.lights.push(id.repeat(24).slice(0, 24)); told.stages.push("burning"); told.urgencies.push(null);
      told.doused.push(false); told.skies.push(null); told.spots.push(spot);
      return told;
    };
    const staking = await framed(390, 844, told => told, browser);
    await zoomed(staking.page, 2);
    await staking.page.mouse.click(...await over(staking.page, 60, 45));
    await staking.page.locator(".stake").waitFor();
    staking.now.change = told => another(told, [150, 100], "a");
    await zoomed(staking.page, 1);
    const stake = (await staking.page.locator(".stake").boundingBox())!, meant = await over(staking.page, 60, 45);
    assert.ok(Math.hypot(stake.x + stake.width / 2 - meant[0], stake.y + stake.height / 2 - meant[1]) < 2, "The stake left the place it was put");
    await staking.context.close();

    // The frame holds while a forest burns, and the forest that grows back is framed for itself.
    const regrown = await framed(390, 844, told => another(told, [150, 100], "a"), browser);
    await zoomed(regrown.page, 1);
    const none = (told: any) => told.glades.map(() => null);
    regrown.now.change = told => ({...told, you:null, campsites:[], past:[300], age:null, lights:none(told), stages:none(told), urgencies:none(told),
      over:{line:"The forest is gone.", from:"Ashford", fires:1, score:"Stood 5 minutes, 4 campsites."}});
    await regrown.page.locator("body.ending").waitFor();
    await zoomed(regrown.page, 1);
    regrown.now.change = told => ({...told, past:[300]});
    // Close again, though not so close: one ring lies inside it now.
    await zoomed(regrown.page, 1.5);
    await regrown.context.close();

    // More fires on one spot than a short view has room for: every choice can still be reached.
    const crowd = await framed(390, 480, told => [..."abcde"].reduce((all, id) => another(all, [26, -12], id), told), browser);
    await crowd.page.mouse.click(...await over(crowd.page, 26, -12));
    const many = crowd.page.locator("#lights .light-choice button");
    await many.first().waitFor();
    assert.equal(await many.count(), 7);
    for (const n of [6, 0]) {
      await many.nth(n).scrollIntoViewIfNeeded();
      const seen = await many.nth(n).evaluate(one => { const box = one.getBoundingClientRect(), view = document.querySelector("#view")!.getBoundingClientRect();
        return box.height >= 44 && box.top >= view.top && box.bottom <= view.bottom && one.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2)); });
      assert.ok(seen, `Choice ${n + 1} of 7 cannot be reached`);
    }
    await crowd.context.close();

    // The still picture stays under its marks when the view alone changes size.
    const plain = await chromium.launch({args:["--disable-3d-apis"]});
    try {
      const still = await framed(390, 844, told => told, plain);
      await zoomed(still.page, 2);
      await still.page.locator("#rings canvas").waitFor({state:"attached"});
      // No reply comes while it is resized, since one would set the picture right by itself.
      still.now.change = () => new Promise(() => {});
      await still.page.waitForTimeout(1600);
      await still.page.evaluate(() => { document.querySelector<HTMLElement>("#view")!.style.flex = "0 0 250px"; });
      await still.page.waitForFunction(() => document.querySelector("#view")!.getBoundingClientRect().height === 250);
      const off = await still.page.waitForFunction(() => {
        const {width, height} = document.querySelector("#rings")!.getBoundingClientRect(), canvas = document.querySelector<HTMLElement>("#rings canvas")!;
        return Math.abs(parseFloat(getComputedStyle(canvas).transformOrigin.split(" ")[1]!) - height / 2 - 10 * Math.min(width / 390, height / 480)) < .2;
      }, null, {timeout:3000}).catch(() => null);
      assert.ok(off, "The still picture slipped from under its marks");
    } finally {
      await plain.close();
    }
    console.log("ok    the map's fires: danger from its first minute, two on one spot told apart, and every mark in place when framed closely");
  } finally {
    await browser.close();
  }
});
