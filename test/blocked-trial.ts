import assert from "node:assert/strict";
import { chromium } from "playwright";
import { acquainted, arrive, light, ready, speak, withForest } from "./browser.ts";

await withForest({}, async ({url}) => {
  const browser = await chromium.launch({args:["--enable-unsafe-swiftshader"]});
  try {
    const p = await browser.newPage({viewport:{width:375,height:812}, reducedMotion:"reduce"});
    await acquainted(p);
    const button = (name: string) => p.getByRole("button", {name,exact:true});
    const scene = p.getByRole("img", {name:/Bluebell Bend/}).first();
    await p.goto(url);
    await ready(p,"enter");
    await arrive(p,"Bluebell Bend");
    // Nobody answers before the first fire, and magic wakes only by firelight.
    await light(p);
    assert.match(await speak(p,"how do I teach a spell?"), /spark means light a fire/);
    await speak(p,"dewbell means turn yellow","confirm");
    await button("Yes").click();
    await ready(p,"say");
    const before = await scene.getAttribute("aria-label");
    assert.match(before!,/The spirit glows yellow\./);
    const hearth = await p.innerText("#job");

    // Its own words put the fire out before the color. The fire must go on burning all the same.
    await speak(p,"ashfall means put out the fire, then turn silver","confirm");
    assert.equal(await speak(p,"Yes, try it"), "I learned “ashfall”. It’s too dark to see it here. A fire would help.");
    assert.equal(await scene.getAttribute("aria-label"),before);
    assert.equal(await p.innerText("#job"),hearth);
    assert.equal(await scene.getAttribute("data-fire"), "burning");
    await button("Living Chronicle").click();
    await button("Spells").click();
    for (const words of ["dewbell","ashfall"]) await button("Follow these words: "+words).waitFor();
    console.log("Blocked trial kept the yellow lichen, the fire and both spells.");
  } finally {
    await browser.close();
  }
});
