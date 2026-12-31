// One short visit in each browser engine, in a disposable forest: arrive, make
// fire, teach and share a spell, cast it from a second visitor's context,
// lose the connection and recover, and return. Pass engine names to run fewer.
import assert from "node:assert/strict";
import { chromium, firefox, webkit, type Page } from "playwright";
import { acquainted, arrive, light, ready, speak, withForest } from "./browser.ts";

const engines = {chromium, firefox, webkit};
// Buttons are pressed from the keyboard: headless WebKit on macOS can misplace the mouse.
async function press(page: Page, name: string) {
  await page.getByRole("button", {name, exact:true}).focus();
  await page.keyboard.press("Enter");
}
const chosen = process.argv.slice(2);
for (const name of chosen) assert.ok(name in engines, `Unknown engine ${name}. Choose from ${Object.keys(engines).join(", ")}.`);

await withForest({}, async ({url}) => {
  for (const [name, engine] of Object.entries(engines)) {
    if (chosen.length && !chosen.includes(name)) continue;
    const browser = await engine.launch();
    try {
      const errors: string[] = [];
      const visit = async () => {
        const context = await browser.newContext({viewport:{width:390, height:844}});
        await acquainted(context);
        const page = await context.newPage();
        page.on("pageerror", error => errors.push(error.message));
        await page.goto(url);
        await ready(page);
        return page;
      };
      // The disposable clock stays fixed, so only making and feeding fire spend wood.
      const seen = (page: Page, title: string) => page.evaluate(async title => {
        const forest = await (await fetch("/api/forest?find=" + encodeURIComponent(title))).json();
        const place = forest.campsites.find((c: {name: string}) => c.name === forest.match);
        return {lichen:place.lichen ?? "", things:place.things, fire:place.fire, logs:place.logs, tended:place.tended ?? 0};
      }, title);
      const lit = {lichen:"", things:["fire pit"], fire:"kindling", logs:3, tended:0};
      const gold = {...lit, lichen:"gold"};
      const [here, spell] = [`Fern ${name}`, {chromium:"dewbell", firefox:"moonbeam", webkit:"glowtime"}[name]!];

      const first = await visit();
      await arrive(first, here);
      // The campsite is drawn, by the painter or by the SVG fallback.
      await first.locator("#view.pixi #grove, #scene svg").first().waitFor();

      // Magic wakes by firelight, so make the fire first.
      await light(first);
      await first.locator("#undo:not([hidden])").waitFor();
      assert.deepEqual(await seen(first, here), lit);
      await speak(first, `${spell} means turn gold`, "confirm");
      await first.getByRole("button", {name:"No thanks", exact:true}).waitFor();
      assert.deepEqual(await seen(first, here), lit, "a review changes nothing");
      await press(first, "Yes");
      await first.locator("#scene[data-lichen=gold]").waitFor();

      // A second visitor, with nothing in common but the forest, has the words.
      const second = await visit();
      await arrive(second, `Moss ${name}`);
      await light(second);
      await speak(second, spell);
      await second.locator("#scene[data-lichen=gold]").waitFor();
      assert.ok(!await second.locator("#undo").isHidden(), "the second visitor may undo their own cast");
      assert.deepEqual(await seen(second, `Moss ${name}`), gold);
      assert.deepEqual(await seen(first, here), gold, "the first campsite is untouched");

      // The connection drops with words in the field. They stay, and go once it returns.
      await first.route("**/api/**", route => route.abort());
      await first.locator("#connection:not([hidden])").waitFor();
      await first.fill("#text", "add log");
      await first.unroute("**/api/**");
      await first.locator("#connection").waitFor({state:"hidden"});
      assert.equal(await first.inputValue("#text"), "add log");
      await first.press("#text", "Enter");
      await first.waitForFunction(() => /added a log/i.test(document.querySelector("#line")!.textContent));

      // Coming back finds the same campsite without asking again.
      await first.reload();
      await ready(first, "say");
      assert.deepEqual(await seen(first, here), {...gold, logs:2, tended:1}, "the reconnected draft ran once");
      assert.deepEqual(await seen(second, `Moss ${name}`), gold, "feeding the fire is local");
      assert.deepEqual(errors, [], "no page errors");
      console.log(`${name} ${browser.version()}: a visit works`);
    } finally {
      await browser.close();
    }
  }
});
