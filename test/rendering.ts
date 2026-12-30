// What the replay scenarios cannot see: where controls land on real screens, what is painted
// frame by frame while a lesson is only imagined, held keys, background polling and what the
// browser keeps. Replay records each page's text, buttons, focus and drafts; everything else is here.
// A disposable forest only.
import assert from "node:assert/strict";
import { chromium, type Page } from "playwright";
import { acquainted, arrive, light, ready, speak, submit, unfamiliar, withForest } from "./browser.ts";
import type { Forest } from "../web/src/contract.ts";

declare global { interface Window { shown: [threads: string | undefined][]; sampleFrame: number } }

const WOOD = 3 * 7200;
const button = (p: Page, name: string) => p.getByRole("button", {name, exact:true});
// The keeper's latest change, as it would report a turn nobody can take back.
const latest = (turn: {id: number; status: string; line: string | null}) => ({...turn, undoable:null, composed:false, change:""});

// Every control is on screen, inside whatever clips it, and is the thing found at its own centre.
const unclipped = (p: Page, selectors: readonly string[]) => p.evaluate(selectors => selectors.filter(selector => {
  const el = document.querySelector(selector);
  if (!el || !(el as HTMLElement).offsetParent) return false;
  const box = el.getBoundingClientRect(), clip = el.closest("#mapNotes")?.getBoundingClientRect();
  return !(box.top >= (clip?.top ?? 0) && box.bottom <= (clip?.bottom ?? innerHeight) + 1 && box.left >= 0 &&
    box.right <= innerWidth + 1 && el.contains(document.elementFromPoint(box.left + box.width/2, box.top + box.height/2)));
}), selectors);

await withForest({}, async ({url, advance}) => {
  const browser = await chromium.launch({args:["--enable-unsafe-swiftshader"]});
  try {
    const p = await browser.newPage({viewport:{width:390, height:844}});
    const errors: string[] = [];
    p.on("pageerror", e => errors.push(e.message));
    await acquainted(p);
    const state = async (): Promise<Forest> =>
      (await p.request.get(url+"/api/forest?at="+await p.evaluate(() => sessionStorage.getItem("spark-here")))).json();

    // Nothing can be typed or sent before the forest has answered. Its answer is held until that has been seen.
    const looked = Promise.withResolvers<void>();
    await p.route("**/api/forest?*", async route => { await looked.promise; await route.continue(); }, {times:1});
    // Imagined reviews are drawn only for a visitor who opted in.
    await p.goto(url + "/?review=visual");
    await p.waitForSelector('#form[aria-busy="true"]');
    assert(await p.isDisabled("#text") && await p.isDisabled("#send"));
    looked.resolve();
    await ready(p, "enter");
    // The first screen keeps the magic and the danger for play to reveal.
    assert.doesNotMatch(await p.innerText("body"), /spell|magic|burn down/i);

    // The map's ways in stay reachable on a small phone, before anything scrolls them into view.
    await submit(p, "Hollow Ash");
    await button(p, "Enter Hollow Ash").waitFor();
    await p.setViewportSize({width:320, height:568});
    assert.deepEqual(await unclipped(p, ["#visit", "#query"]), [], "map controls clipped at 320×568");
    await p.setViewportSize({width:390, height:844});
    await button(p, "Enter Hollow Ash").click();
    await ready(p, "say");
    // A click on open ground must obey the same draft guard as the Visit button.
    const pickSpot = async () => {
      await p.click("#where");
      await p.waitForSelector("body.exploring #glades .spot");
      const [x, y] = await p.locator("#forest").evaluate(forest => {
        const point = new DOMPoint(120, 200).matrixTransform((forest as SVGSVGElement).getScreenCTM()!);
        return [point.x, point.y] as const;
      });
      await p.mouse.click(x, y);
    };
    const draft = "when the evening comes ";
    await p.fill("#text", draft);
    await pickSpot();
    assert.equal(await p.innerText("#search button"), "Find");
    await p.keyboard.press("Escape");
    assert.equal(await p.inputValue("#text"), draft);
    await p.fill("#text", "");
    await pickSpot();
    assert.equal(await p.innerText("#search button"), "Make camp");
    await p.keyboard.press("Escape");
    await ready(p, "say");
    // The browser keeps no campsite names: not the path taken, nor any found on the map.
    assert.deepEqual(await p.evaluate(() => Object.values(localStorage).filter(v => /hollow ash/i.test(v))), []);
    advance(WOOD);
    await light(p);
    await p.waitForSelector('#scene[data-fire="kindling"]');

    // A hidden tab stops asking the forest for news, and asks again as soon as it is shown.
    let polls = 0;
    p.on("request", r => { if (r.url().includes("/api/forest?")) polls++; });
    const visible = (shown: boolean) => p.evaluate(hidden => {
      Object.defineProperty(document, "hidden", {configurable:true, value:hidden});
      document.dispatchEvent(new Event("visibilitychange"));
    }, !shown);
    await visible(false);
    const paused = polls;
    await p.waitForTimeout(3000);
    assert.equal(polls, paused, "a hidden tab kept polling");
    await Promise.all([p.waitForRequest("**/api/forest?*"), visible(true)]);

    // A keyboard-sized window keeps the message field usable, and a held Enter approves a review once.
    await p.setViewportSize({width:390, height:384});
    assert((await p.locator("#text").boundingBox())!.width > 200, "the keyboard squeezed the message field");
    await speak(p, "goldmoss means turn gold", "confirm");
    let approvals = 0;
    p.on("request", r => { if (r.url().endsWith("/api/confirm")) approvals++; });
    await p.fill("#text", "Yes, try it");
    await p.focus("#text");
    await p.keyboard.down("Enter");
    await p.waitForSelector("#scene[data-threads=gold]");
    await p.keyboard.down("Enter");
    await p.keyboard.up("Enter");
    await ready(p, "say");
    assert.equal(approvals, 1, "a held Enter approved twice");
    await p.setViewportSize({width:390, height:844});

    // A long question and a long list of steps leave the draft and Review in view on every screen.
    await unfamiliar(p, "call a private storm ".repeat(8).trim());
    const longDraft = "add log, then ".repeat(10) + "put out the fire";
    await p.fill("#text", longDraft);
    await button(p, "Ideas").click();
    for (const [width, height] of [[320,568],[560,320],[840,501],[1440,740]] as const) {
      await p.setViewportSize({width, height});
      await p.waitForFunction(() => { const f = document.querySelector("#text")!; return f.scrollHeight - f.scrollTop <= f.clientHeight + 1; });
      assert(await p.evaluate(() => ["#line","#steps","#text","#send"].every(selector => {
        const box = document.querySelector(selector)!.getBoundingClientRect();
        return box.height >= 44 && box.top >= 0 && box.bottom <= innerHeight + 1;
      })), `lesson controls clipped at ${width}×${height}`);
    }
    await p.press("#text", "Escape");
    assert.equal(await p.inputValue("#text"), longDraft);
    await speak(p, "Cancel");
    await p.setViewportSize({width:390, height:844});

    // An imagined lesson is drawn privately: the threads try the colour. The sky is never imagined: it only answers.
    // Declining restores the real campsite, and a pending cast never flashes back before it lands. The scene's
    // flags are what both renderers paint from, so one renderer is enough here.
    {
      const name = "silverveil", meaning = "turn silver";
      // The threads the spirit wears, the lichen that is really there, and whether the sky is answering.
      const look = () => p.evaluate(() => [document.querySelector<HTMLElement>("#scene")!.dataset.threads,
        document.querySelector<HTMLElement>("#scene")!.dataset.lichen,
        !!document.querySelector<HTMLElement>("#scene")!.dataset.sky] as const);
      await speak(p, `${name} means ${meaning}`, "confirm");
      // The colour is tried on the threads alone, and the status says nothing is saved.
      assert.deepEqual(await look(), ["silver", "gold", false], "a review is imagined");
      assert.match(await p.innerText("#job"), /Private preview/);
      // Someone else changes the campsite meanwhile. The real lichen follows; the daydream holds.
      const at = await p.evaluate(() => sessionStorage.getItem("spark-here"));
      await p.request.post(url+"/api/say", {data:{at, text:"turn copper"}});
      await p.waitForSelector("#scene[data-lichen=copper]");
      assert.deepEqual(await look(), ["silver", "copper", false], "a change elsewhere broke the daydream");
      const shared = await state();
      await button(p, "No thanks").click();
      await ready(p, "say");
      assert.deepEqual(await look(), ["copper", "copper", false], "declining restores the campsite");
      assert.deepEqual((await state()).last, shared.last);

      const polls = /\/api\/forest\?.*\bissue=\d+/;
      {
        // A lost poll ends the private drawing while the receipt is pending; the retry finishes without reapplying it.
        await speak(p, `${name} means ${meaning}`, "confirm");
        const issue = shared.last!.id + 1, receipt = {id:issue, status:"refused", line:"I couldn't finish that."};
        await p.route("**/api/confirm", route => route.fulfill({json:{issue, reply:"Watch."}}), {times:1});
        await p.route(polls, route => route.fulfill({json:{...shared, last:latest(receipt), receipt}}), {times:1});
        await p.route(polls, route => route.abort(), {times:1});
        await submit(p, "Yes, try it");
        await p.waitForSelector("#scene[data-threads=copper]");
        await ready(p, "say");
        assert.equal(await p.innerText("#line"), receipt.line);
        assert.deepEqual(await look(), ["copper", "copper", false]);
      }

      await speak(p, `${name} glow means ${meaning}`, "confirm");
      let release!: () => void, first = true;
      const hold = new Promise<void>(resolve => { release = resolve; });
      await p.route(polls, async route => {
        if (!first) { await hold; return route.continue(); }
        first = false;
        const id = Number(new URL(route.request().url()).searchParams.get("issue"));
        const receipt = {id, status:"building", line:null};
        return route.fulfill({json:{...shared, last:latest(receipt), receipt}});
      }, {times:2});
      await p.evaluate(() => {
        window.shown = [];
        (function sample() {
          const threads = document.querySelector<HTMLElement>("#scene")!.dataset.threads;
          if (threads !== "silver") window.shown.push([threads]);
          window.sampleFrame = requestAnimationFrame(sample);
        })();
      });
      let seen = 0;
      const second = p.waitForRequest(r => polls.test(r.url()) && ++seen === 2);
      try {
        await submit(p, "Yes, try it");
        await second;
        assert.deepEqual(await look(), ["silver", "copper", false], "a pending cast stays imagined");
      } finally { release(); }
      await ready(p, "say");
      assert.deepEqual(await look(), ["silver", "silver", false], "the cast is real");
      assert.deepEqual(await p.evaluate(() => { cancelAnimationFrame(window.sampleFrame); return window.shown; }), [], "no frame flashed back");
    }

    // A remembered lesson's sprig holds still for a visitor who asked for less motion.
    await p.emulateMedia({reducedMotion:"reduce"});
    await speak(p, "emberhush means put out the fire", "confirm");
    await speak(p, "Just remember it");
    await p.waitForSelector("#line .sprig .petal");
    assert.equal(await p.locator("#line .petal").first().evaluate(el => el.getAnimations().length), 0);
    await p.emulateMedia({reducedMotion:"no-preference"});

    // Another visitor on a small phone: the remembered greeting fits without scrolling, and once
    // they have found Hollow Ash on the map, every way in and every reading is in reach.
    const q = await browser.newPage({viewport:{width:320, height:568}, hasTouch:true, reducedMotion:"reduce"});
    q.on("pageerror", e => errors.push(e.message));
    await acquainted(q);
    await q.goto(url);
    await ready(q, "enter");
    await arrive(q, "Hollow Ash");
    assert.match(await q.innerText("#line"), /remember the words/);
    assert(await q.locator("#line").evaluate(el => el.scrollHeight <= el.clientHeight + 1), "the greeting needs scrolling");
    await q.close();
    const r = await browser.newPage({viewport:{width:320, height:568}, hasTouch:true, reducedMotion:"reduce"});
    r.on("pageerror", e => errors.push(e.message));
    await acquainted(r);
    await r.goto(url);
    await ready(r, "enter");
    await arrive(r, "Ember Rest");
    await r.locator("#where").click();
    await r.fill("#query", "Hollow Ash");
    await r.press("#query", "Enter");
    await r.locator("#borrow").waitFor();
    assert.deepEqual(await unclipped(r, ["#memoryUse", "#visit", "#borrow", "#query"]), [], "found-spell controls clipped at 320×568");
    assert.deepEqual(await r.evaluate(() => Object.values(localStorage).filter(v => /hollow ash|ember rest/i.test(v))), []);
    // Once the map closes, asking for news names only the campsite this visitor is at.
    await r.keyboard.press("Escape");
    await r.locator("body:not(.exploring)").waitFor();
    const poll = new URL((await r.waitForRequest("**/api/forest?*")).url()).searchParams;
    assert(!poll.has("known") && !poll.has("focus") && !poll.has("find"), `a closed map still asks after ${poll}`);
    await r.close();
    assert.deepEqual(errors, []);
    console.log("Controls stay in reach on every screen; imagined lessons never flash; held keys, hidden tabs and storage behave.");
  } finally {
    await browser.close();
  }
});
