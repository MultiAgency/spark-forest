// A light shows the way there. A name shows the way back.
// One real forest and several separate browsers: a visitor lights a fire, a stranger who knows no name sees its
// light and follows it to the same campsite, finds what was left there, tends the fire and puts it out, and the
// name still leads there afterwards. Nothing is made along the way, and a light that has gone out leads nowhere.
import assert from "node:assert/strict";
import { chromium, type Browser, type Page } from "playwright";
import { acquainted, arrive, goIn, light, ready, shots, speak, submit, unfamiliar, withForest, type ForestHandle } from "./browser.ts";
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
    assert.equal(await beacon.getAttribute("aria-label"), "A distant fire. Follow its light.");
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
    await goIn(ash.page);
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

    // With the fire out there is no light. The name still leads there, for someone who never saw it lit.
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

    // A light that goes out between being seen and being touched leads nowhere, and makes nothing.
    const late = await visitor(browser, forest.url);
    const stale = lightsOn(late.page);
    await stale.waitFor();
    const spot = (await stale.boundingBox())!;
    await late.page.route("**/api/forest*", route => route.abort());
    await speak(moss.page, "put out the fire");
    await late.page.mouse.click(spot.x + spot.width / 2, spot.y + spot.height / 2);
    await late.page.locator("#line", {hasText:"That light has gone out."}).waitFor();
    await late.page.unroute("**/api/forest*");
    await ready(late.page, "enter");
    assert.equal(new URL(late.page.url()).pathname, "/");
    assert.ok(!(await late.page.locator("#view .stake").isVisible()));
    await stale.waitFor({state:"detached"});
    assert.deepEqual(places(forest), ["Fernhollow", "Mosslight"], "A light that had gone out made a campsite");
    await shoot(late.page, "3-the-light-had-gone-out");

    // A campsite can share the health check's name. Its address must work even without a saved visit.
    const camp = await visitor(browser, forest.url + "/?review=visual");
    await arrive(camp.page, "healthz");
    const link = new URL(camp.page.url());
    assert.equal(link.pathname, "/");
    assert.equal(link.search, "?review=visual");
    const reload = await camp.page.reload();
    assert.match(reload?.headers()["content-type"] ?? "", /^text\/html/);
    await goIn(camp.page);
    assert.equal(await camp.page.locator("#placard span").innerText(), "healthz");
    const guest = await visitor(browser, link.href, goIn);
    assert.equal(await guest.page.locator("#placard span").innerText(), "healthz");
    assert.deepEqual(places(forest), ["Fernhollow", "Mosslight", "healthz"]);
    const health = await fetch(forest.url + "/healthz");
    assert.equal(health.status, 200);
    assert.equal((await health.json()).ready, true);

    for (const {faults} of [fern, ash, wren, moss, late, camp, guest]) assert.deepEqual(faults, []);
    console.log("ok    following a light: seen without a name, followed by touch and by keyboard, tended, put out, found again by name; a light gone out makes nothing");
  } finally {
    await browser.close();
  }
});
