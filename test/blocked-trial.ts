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
    assert.match(await speak(p,"how do I teach a spell?"), /dewbell means turn yellow/);
    // Magic wakes only by firelight.
    await light(p);
    await speak(p,"dewbell means turn yellow","confirm");
    await button("Yes").click();
    await ready(p,"say");
    await button("Undo").waitFor();
    const before = await scene.getAttribute("aria-label");
    assert.match(before!,/The spirit glows yellow\./);
    const hearth = await p.innerText("#job");
    assert.equal(await p.locator('[data-logs="3"]').count(), 1);

    // The third log runs out of dry wood. Neither earlier log may be added.
    await speak(p,"ashfall means add log, then add log, then add log, then add log","confirm");
    assert.equal(await speak(p,"Yes, try it"), "I learned the spell. There's no dry wood left near here. More will fall in time.");
    assert.equal(await scene.getAttribute("aria-label"),before);
    assert.equal(await p.innerText("#job"),hearth);
    assert.equal(await p.locator('[data-logs="3"]').count(), 1);
    assert(await p.locator("#undo").isHidden());
    await button("Living Chronicle").click();
    await button("Spells").click();
    for (const words of ["dewbell","ashfall"]) await button("Follow these words: "+words).waitFor();
    console.log("Blocked trial kept the yellow lichen, dry wood and both spells, with no stale Undo.");
  } finally {
    await browser.close();
  }
});
