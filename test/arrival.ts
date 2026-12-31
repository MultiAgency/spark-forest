// Real taps on the painted map. Clicking the SVG button by locator would
// follow it away from the painting if the two layers ever disagreed again.
import assert from "node:assert/strict";
import { chromium, type Page } from "playwright";
import { arrive, comeIn, light, ready, shots, speak, withForest, WORDS } from "./browser.ts";

const shoot = shots(process.argv[2]);
const home = "Follow the stream", away = "Go uphill";
const question = "Can you wake the hearth?";

async function markers(page: Page) {
  return page.evaluate(() => {
    const view = document.querySelector("#view")!.getBoundingClientRect();
    const ring = document.querySelector<SVGCircleElement>("#rings .ring-here")!;
    // The fallback SVG describes the same painting even when Pixi hides it.
    const sheet = ring.ownerSVGElement!.viewBox.baseVal;
    const scale = Math.min(view.width / sheet.width, view.height / sheet.height);
    const x = view.x + view.width / 2 + (ring.cx.baseVal.value - sheet.x - sheet.width / 2) * scale;
    const y = view.y + view.height / 2 + (ring.cy.baseVal.value - sheet.y - sheet.height / 2) * scale;
    const hit = document.querySelector("#glades .mine .ground")!.getBoundingClientRect();
    const labels = Array.from(document.querySelectorAll("#glades text"), el => el.getBoundingClientRect());
    const [a,b] = labels;
    return {x, y, sheetX:ring.cx.baseVal.value, sheetY:ring.cy.baseVal.value, painted:!!document.querySelector("#view.charted"),
      diameter:hit.width, distance:Math.hypot(hit.x + hit.width/2 - x, hit.y + hit.height/2 - y),
      count:labels.length, overlap:!!(a && b && a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom),
      legible:labels.every(r => r.height >= 11 && r.left >= view.left && r.right <= view.right && r.top >= view.top && r.bottom <= view.bottom)};
  });
}

await withForest({words:{hush:WORDS.hush}}, async ({url, advance}) => {
  const browser = await chromium.launch();
  try {
    const errors: string[] = [];
    async function visitor() {
      const p = await browser.newPage({viewport:{width:390,height:844}, hasTouch:true, reducedMotion:"reduce"});
      p.on("pageerror", e => errors.push(e.message));
      await p.goto(url);
      await comeIn(p);
      await ready(p, "enter");
      return p;
    }
    const p = await visitor();
    assert.match(await p.innerText("#line"), /^Type a name to start a campsite/);
    assert.equal(await p.getAttribute("#text","aria-label"), "Campsite name");
    await shoot(p, "opening");
    await p.setViewportSize({width:320,height:568});
    assert(await p.locator("#line").evaluate(el => el.scrollHeight <= el.clientHeight + 1));
    await shoot(p, "opening-320");
    await p.setViewportSize({width:390,height:844});
    await arrive(p, home);
    const teacher = await visitor();
    await arrive(teacher, away);
    // Before the first fire there is nobody to speak to and nowhere to write, only a dead campfire.
    assert(await p.locator("#form").isHidden() && await p.locator("#listen").isHidden());
    assert.equal(await p.locator("#pit").getAttribute("aria-label"), "Dead campfire");
    await shoot(p, "dead-campfire");
    await light(teacher);
    await speak(teacher, "wake the hearth means light a fire, then turn gold", "confirm");
    await speak(teacher, "Yes");
    await speak(teacher, "hush");
    const posts: string[] = [];
    p.on("request", r => { if (r.method()==="POST") posts.push(new URL(r.url()).pathname); });
    await p.tap("#where");
    const initial = await markers(p);
    assert.equal(initial.count, 1);
    assert(initial.distance < 1);
    await p.touchscreen.tap(initial.x, initial.y);
    await ready(p, "say");
    for (const [width,height,painted] of [[390,844,true],[320,568,true],[1280,720,true],[375,812,false],[320,568,false],[390,844,false]] as const) {
      await p.tap("#where");
      await p.evaluate(async on => (await import("/campsite.mjs")).useWatercolor(on), painted);
      await p.setViewportSize({width,height});
      if (!await p.locator("#memory").isVisible()) {
        await p.fill("#query", away);
        await p.press("#query","Enter");
        await p.locator("#memory").waitFor();
      }
      assert(await p.locator("#borrow").isHidden(), "nobody can preview a spell where the fire is out");
      await p.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
      const point = await markers(p);
      await shoot(p, (painted ? "map-" : "plain-") + width);
      assert.equal(point.painted, painted, "Unexpected map renderer");
      assert(point.distance < 1, `Home marker is ${point.distance}px from its button at ${width}×${height}`);
      assert(point.diameter >= 43.99, "Touch area shrank with the map");
      assert.equal(point.count, 2);
      assert(point.legible && !point.overlap, `Campsite labels at ${width}×${height}`);
      await p.touchscreen.tap(point.x, point.y);
      await ready(p, "say");
      assert.equal(await p.innerText("#placard span"), home);
    }
    assert.deepEqual(posts, []);
    await p.evaluate(async () => (await import("/campsite.mjs")).useWatercolor(true));
    // Touching it is the spark. The spirit comes out, and there is somewhere to write.
    assert.match(await light(p), /“spark”.*What word should put it out\? The forest knows “hush”\./s);
    assert(await p.locator("#text").isVisible());
    // Touching a fire that burns looks after it, by finger or by key. It is no turn, and leaves a draft alone.
    const pit = p.locator("#pit"), turn = () => p.evaluate(async () => (await (await fetch("/api/forest?at=" + sessionStorage.getItem("spark-here"))).json()).last.id);
    const lit = await turn();
    await p.locator("#pit[data-lit=lit]").waitFor();
    assert.equal(await pit.getAttribute("aria-label"), "Campfire");
    for (const touch of [() => pit.tap(), () => pit.press("Enter")]) {
      await p.fill("#text", "when the evening");
      const answered = p.waitForResponse(r => r.url().endsWith("/api/touch"));
      await touch();
      await answered;
      await p.locator("#line", {hasText:"The fire settles."}).waitFor();
      await ready(p, "say");
      assert.equal(await p.inputValue("#text"), "when the evening");
    }
    assert.equal(await turn(), lit, "looking after a fire took a turn");
    assert.deepEqual(posts.splice(-2), ["/api/touch", "/api/touch"]);
    // Someone puts the fire out while words are being written. A touch lights it, and the words are still there.
    await p.request.post(url + "/api/say", {data:{at:await p.evaluate(() => sessionStorage.getItem("spark-here")), text:"hush"}});
    await p.locator("#pit[data-lit='']").tap();
    await p.locator("#pit[data-lit=lit]").waitFor();
    assert.equal(await p.inputValue("#text"), "when the evening");
    await p.fill("#text", "");
    assert.equal(posts.pop(), "/api/say");
    for (const words of [question, "I'm cold. " + question]) {
      assert.match(await speak(p, words, "preview"), /light a fire, then turn gold/);
      assert.equal(await p.inputValue("#text"), "wake the hearth");
      if (words === question) await shoot(p, "preview");
      await p.getByRole("button", {name:"Cancel",exact:true}).click();
      await ready(p, "say");
      assert.equal(await p.locator("#scene").getAttribute("data-lichen"), "", "a preview changes nothing");
    }
    await speak(p, question, "preview");
    await p.tap("#send");
    await ready(p, "say");
    await p.locator("#scene[data-lichen=gold]").waitFor();
    assert.deepEqual(posts, ["/api/say", "/api/say", "/api/say", "/api/say", "/api/say"]);
    // Once its fireflies have gone, this campsite has no light of its own to be followed instead.
    await speak(p, "hush");
    await p.locator("#pit[data-lit='']").waitFor();
    advance(601);

    // A manually placed fire can cover the home circle with its invisible
    // touch area. Both centers must still work, even with the light on top.
    // Eight units is 16 pixels at the closest framing, inside a 22-pixel reach.
    const neighbour = await visitor();
    const view = (await neighbour.locator("#view").boundingBox())!;
    // This visitor's forest may be framed more or less closely than the first one's was.
    const sheet = await neighbour.locator("#rings svg").evaluate(svg => {
      const {x, y, width, height} = (svg as SVGSVGElement).viewBox.baseVal;
      return {x, y, width, height};
    });
    const scale = Math.min(view.width / sheet.width, view.height / sheet.height);
    await neighbour.touchscreen.tap(view.x + view.width/2 + (initial.sheetX + 8 - sheet.x - sheet.width/2) * scale,
      view.y + view.height/2 + (initial.sheetY - sheet.y - sheet.height/2) * scale);
    await neighbour.locator(".stake").waitFor();
    await arrive(neighbour, "Next door");
    await light(neighbour);
    await p.reload();
    await ready(p, "say");
    await p.tap("#where");
    const beacon = p.getByRole("button", {name:/^A distant fire/});
    await beacon.waitFor();
    const here = await markers(p);
    assert(await p.evaluate(({x,y}) => !!document.elementFromPoint(x,y)?.closest(".light"), here));
    await p.touchscreen.tap(here.x,here.y);
    await ready(p, "say");
    assert.equal(await p.innerText("#placard span"), home);
    await p.tap("#where");
    await beacon.tap();
    await ready(p, "say");
    assert.equal(await p.innerText("#placard span"), "Next door");
    assert.deepEqual(errors, []);
    console.log("Home stays under the painted marker. A learned request waits for Cast.");
  } finally {
    await browser.close();
  }
});
