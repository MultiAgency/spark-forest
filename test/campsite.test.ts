import { test } from "node:test";
import assert from "node:assert/strict";
import {
  campsiteModel as drawnModel, memoryModel as keptMemory,
  spiritHome, carryPose, rosette, spellNotes, changed, glints, blooms, blossom
} from "../web/src/campsite-model.ts";
import type { Model, Opening } from "../web/src/campsite-model.ts";
import type { Forest } from "../web/src/contract.ts";
import type { Drawing } from "../web/src/conversation.ts";
import { scene, sprig } from "../web/src/art.ts";
import { carried, creep, edgeGlow, sheerInks, skyAfter, surge, unfurled, unfurling } from "../web/src/campsite-model.ts";

// These tests write only the parts of a forest, a review or a place that a
// drawing reads. Each loose value is given its type here, once.
type Loose = Readonly<Record<string, unknown>>;
const campsiteModel = (data: Loose, prompt?: Loose) => drawnModel(data as Forest, prompt as Drawing | undefined)!;
const memoryModel = (data: Loose) => keptMemory(data as Forest);
const sketch = (place: Loose) => place as Model;
// A field the model never carries.
const read = (from: unknown, key: string) => (from as Loose)[key];
// The same drawing, to a test that scribbles on it.
const own = (c: Model) => c as Model & { things: string[] };

const home = {name:"ridge", terrain:"ridge", mark:"Fern", things:["fire pit"], logs:3,
  lit:true, fire:"embers", title:"Night moss", aurora:"gold"};
const forest = {you:home.name, campsites:[home, {name:"barn",lit:true}, {name:"river",lit:false}]};

test("a ridge shows only other visible fires, and the drawing owns no saved data", () => {
  const c = campsiteModel({...forest, fires:99, familiar:["welcome home"]});
  assert.equal(c.distant,1);
  assert.equal(c.logs,3);
  assert.equal(c.aurora,"gold");
  assert.equal(c.lichen,"green");
  assert.equal(read(c, "familiar"),undefined);
  own(c).things.pop();
  assert(home.things.includes("fire pit"));
  // Wood lies around a campsite whether or not anyone has made fire there.
  assert.equal(campsiteModel({you:"bare", campsites:[{name:"bare", things:[], logs:2}]}).logs,2);
  assert.equal(campsiteModel({campsites:[], free:[{name:"meadow",terrain:"meadow",things:[]}]}).logs,0);
});

test("new vocabulary can change memory without rebuilding the place", () => {
  const next = {...forest,phrases:["moonlichen","silver dusk"],rings:1,last:{status:"merged",composed:true}};
  assert.deepEqual(campsiteModel(forest),campsiteModel(next));
  assert.deepEqual(memoryModel(next),{lessons:2,rings:1,composed:true});
  assert(!memoryModel({...next,last:{status:"refused",composed:true}}).composed);
});

test("color changes preserve the spirit's outline", () => {
  const c = campsiteModel(forest);
  const renamed = {...c, title:"Wild & quiet <pines>", lichen:"silver"};
  const outline = (model: Model) => rosette(model.name,model.lichen).lobes.map(({color,...shape})=>shape);
  assert.deepEqual(outline(c),outline(renamed));
  assert.notDeepEqual(outline(c),outline({...c,name:"far ridge"}));
  assert(!scene(renamed).includes("<pines>"));
});

test("the spirit brings a log from the edge of the trees to the fire and returns", () => {
  const before = {...campsiteModel(forest),logs:1};
  const after = {...before,things:["fire pit"],fire:"blazing" as const,logs:0};
  const pose = (t: number) => carryPose(before,after,t);
  assert.deepEqual(pose(0).spirit,spiritHome(before));
  assert.equal(pose(.2).held,false);
  assert.equal(pose(.4).held,true);
  assert.deepEqual(pose(.4).log,pose(.4).spirit);
  assert.deepEqual(pose(1).log,[195,390]);
  assert.deepEqual(pose(1).spirit,spiritHome(after));
});

test("a demonstration paints only the reviewed campsite over the latest live snapshot", () => {
  const review = {mode:"confirm", question:{mark:home.mark},
    demonstration:{lichen:"silver", logs:0, things:[], fire:"cold"}};
  const painted = campsiteModel(forest, review);
  // A review imagines a color, never makes it: the spirit tries it on its threads while its body keeps the living one.
  // The sky is only ever the forest's answer, so a review leaves it as it is.
  assert.deepEqual(painted, {...campsiteModel(forest), threads:"silver"});
  assert.equal(painted.lichen, "green");
  assert.equal(painted.aurora, "gold");
  const next = {...forest, campsites:[{...home, lichen:"copper", logs:1}]};
  assert.equal(campsiteModel(next, review).logs, 1);
  assert.equal(campsiteModel(next).lichen,"copper");
  for (const prompt of [{...review, mode:"teach"}, {...review, question:{mark:"elsewhere"}}]) {
    assert.deepEqual(campsiteModel(next, prompt), campsiteModel(next));
  }
  assert.deepEqual(campsiteModel({...next, over:true}, review), campsiteModel(next));
});

test("a woven spell inherits the opening of its family's song", () => {
  const original = spellNotes([12345,12345]);
  const variation = spellNotes([12345,45678]);
  assert.deepEqual(original, spellNotes([12345,12345]));
  assert.deepEqual(original.slice(0,2), variation.slice(0,2));
  assert.notDeepEqual(original.slice(2), variation.slice(2));
  for (const seed of [0,1,0x7fffffff,0xffffffff]) {
    const notes = spellNotes([seed,seed]);
    assert.equal(notes.length,4);
    assert(notes.every(hz => hz >= 392 && hz <= 1047));
  }
});

test("a spell's new things arrive in the colors and blossom of its plate, and other changes stay green", () => {
  const was = sketch({...home, things:[]}), now = sketch({...home, things:["fire pit"]});
  const near = [240,300] as const;
  const plain = glints(now, was, undefined, near), original = glints(now, was, [12345,12345], near), variation = glints(now, was, [12345,45678], near);
  assert.equal(plain.length, 10);
  assert(plain.every(point => point[4] === undefined));
  assert.deepEqual(original.map(p => p.slice(0,4)), plain.map(p => p.slice(0,4)));
  const {leaf, petal, petals} = blossom([12345,12345]);
  assert.deepEqual(new Set(original.map(p => p[4])), new Set([leaf, petal]));
  // A relative keeps the family's leaf and shows its own petal.
  const family = (point: readonly unknown[]) => point[4] === leaf;
  assert.deepEqual(variation.map(family), original.map(family));
  assert.equal(variation.find(p => !family(p))![4], blossom([12345,45678]).petal);
  assert(sprig([12345,12345]).includes(petal) && sprig([12345,12345]).includes(leaf));
  const opening = {spell:[12345,12345], things:changed(now, was)} satisfies Opening;
  assert.deepEqual(opening.things, ["fire pit"]);
  assert.match(scene(now, was, opening), new RegExp(`class="glint"[^>]*fill="${petal}"`));
  assert.doesNotMatch(scene(now, was), new RegExp(`fill="${petal}"`));
  assert.deepEqual(glints(now, sketch({...was, mark:"elsewhere"}), [12345,12345], near), []);
  // One blossom per thing the spell made, only for a spell, with the plate's petals.
  assert.deepEqual(blooms(now, undefined, near), []);
  assert.deepEqual(blooms(now, opening, near), [[195,446]]);
  assert.deepEqual(changed(now, sketch({...was, mark:"elsewhere"})), []);
  // A returning visitor's blossom needs the remembered thing to still be here, somewhere to stand.
  assert.deepEqual(blooms(now, {spell:[12345,12345], things:["fire pit"]}, near), [[195,446]]);
  assert.deepEqual(blooms(now, {spell:[12345,12345], things:["bench"]}, near), []);
  // The lichen is the spirit: its blossom opens above its crown wherever the spirit is, or rides on the spirit in the vector drawing.
  assert.deepEqual(blooms(now, {spell:[12345,12345], things:["lichen"]}, near), [[240,270]]);
  assert.deepEqual(blooms(now, {spell:[12345,12345], things:["lichen"]}, null), []);
  const arrival = scene(now, undefined, opening);
  assert.equal(arrival.match(/class="arrival"/g)!.length, 1);
  assert.equal(arrival.match(/class="petal"/g)!.length, petals);
  assert.equal(sprig([12345,12345]).match(/class="petal"/g)!.length, petals);
  assert.doesNotMatch(scene(now, was), /class="arrival"/);
});

test("a spell's new colour soaks through the lichen from its heart, with its blossom and glints on the spirit", () => {
  const was = sketch({...home, lichen:"green"}), now = sketch({...home, lichen:"violet"}), near = [240,300] as const;
  assert.deepEqual(changed(now, was), ["lichen"]);
  assert.deepEqual(changed(now, sketch({...was, mark:"elsewhere"})), []);
  const sparks = glints(now, was, [12345,12345], near);
  assert.equal(sparks.length, 10);
  assert(sparks.every(([x,y]) => Math.abs(x-near[0]) <= 45 && Math.abs(y-near[1]) <= 30));
  // The vector drawing keeps the old rosette under the new one, revealed through a growing clip.
  const soaking = scene(now, was, {spell:[12345,12345], things:["lichen"]});
  assert.equal(soaking.match(/data-layer="lichen"/g)!.length, 2);
  assert.match(soaking, /class="soak" clip-path="url\(#soak\)"/);
  assert.match(soaking, /class="soak-glow"/);
  const spirit = soaking.slice(soaking.indexOf('<g id="spirit">'));
  assert.equal(spirit.match(/class="arrival"/g)!.length, 1);
  // Arriving, or nothing changing, paints one rosette at once.
  for (const plain of [scene(now, undefined), scene(now, now), scene(now, sketch({...was, mark:"elsewhere"}))]) {
    assert.equal(plain.match(/data-layer="lichen"/g)!.length, 1);
    assert.doesNotMatch(plain, /soak/);
  }
});

test("a review pictures only the spirit's own magic, never anything built", () => {
  const place = {name:"x", terrain:"pines", mark:"m", things:["fire pit"], fire:"burning", lit:true};
  const live = {you:"x", campsites:[place]};
  // A lesson is pictured whole or not at all: a fire cannot be imagined.
  for (const things of [["fire pit"]]) {
    const partial = {mode:"confirm", question:{mark:"m"}, demonstration:{things, lichen:"copper"}};
    assert.deepEqual(campsiteModel(live, partial), campsiteModel(live));
  }
  const tried = campsiteModel(live, {mode:"confirm", question:{mark:"m"}, demonstration:{lichen:"copper"}});
  assert.equal(tried.threads, "copper");
  assert.equal(tried.aurora, undefined);
  assert.deepEqual(tried.things, ["fire pit"]);
});

test("an unfed fire smoulders in its pit first, then creeps out, and reaches the trees only as it is about to escape", () => {
  const pit = 59, trees = 168;  // the outermost stone, and where the forest's edge begins
  const from = (points: ReturnType<typeof creep>) => points.map(({x}) => Math.abs(x-195));
  const smoulder = (u: number) => Math.max(0, ...from(creep(u)));
  const flames = (u: number) => Math.max(0, ...from(creep(u).filter(c => c.flame)));
  assert.deepEqual(creep(null), [], "a safe fire stays in its pit");
  // Early danger is the hearth's own: nothing on the ground beyond the stones, no glow at the trees, sparks falling short.
  for (const u of [0, .07, .2]) {
    assert.deepEqual(creep(u), [], `at ${u} nothing has left the pit`);
    assert.equal(edgeGlow(u), 0);
    assert.ok(165*carried(u) < trees-50, "sparks fall well short of the trees");
  }
  // The grass smoulders from the stones before anything out there burns.
  assert.ok(smoulder(.35) > pit && smoulder(.35) < trees-50);
  assert.equal(flames(.35), 0, "smoke before flame");
  assert.equal(edgeGlow(.45), 0, "the trees are lit by flames, not by smouldering grass");
  // Flames start by the stones and follow the smoulder out. Only near escape do they stand at the trees.
  assert.ok(flames(.5) > pit && flames(.5) < pit+20, "the first flames are at the stones");
  assert.ok(flames(.7) < smoulder(.7), "flames trail the smoulder");
  assert.ok(flames(.7) < trees-20);
  assert.ok(flames(.9) > trees-10, "a fire near escape is at the trees");
  assert.ok(creep(.9).filter(c => c.flame).length > creep(.5).filter(c => c.flame).length);
  for (let u = 0; u < .99; u += .01) {
    assert.ok(smoulder(u+.01) >= smoulder(u) && flames(u+.01) >= flames(u), `it never draws back, at ${u}`);
    assert.ok(edgeGlow(u+.01) >= edgeGlow(u) && carried(u+.01) >= carried(u));
  }
  for (const {x} of creep(1)) assert.ok(Math.abs(x-195) > pit, "the line lies outside the pit");
  // By the river the left-hand fire stays on the bank: its flames stand below the water's edge.
  const water = 353, tallest = 27;
  for (const {x, y, flame} of creep(1, "river")) if (x < 195 && flame) assert.ok(y-tallest*flame > water, "a flame stands in the river");
});

test("the vector drawing shows danger from the first embers, without a flame until the grass has smouldered", () => {
  const drawn = (urgency?: number) => scene(campsiteModel({you:home.name, campsites:[{...home, ...(urgency === undefined ? {} : {sparks:true, urgency})}]}));
  const count = (svg: string, of: RegExp) => (svg.match(of) ?? []).length;
  const calm = drawn();
  assert.doesNotMatch(calm, /data-layer="danger"/);
  for (const mark of [/class="flare"/, /class="plume"/, /class="stray"/]) assert.match(drawn(0), mark);
  assert.equal(count(drawn(0), /class="smoulder"/g), 0);
  assert.ok(count(drawn(.35), /class="smoulder"/g) > 0);
  assert.equal(count(drawn(.35), /class="flame"/g), count(calm, /class="flame"/g));
  assert.ok(count(drawn(.9), /class="flame"/g) > count(drawn(.5), /class="flame"/g));
  assert.ok(count(drawn(.5), /class="flame"/g) > count(calm, /class="flame"/g));
});

test("the spirit unfurls from above its place at the fire, outward to both sides, and stays in the sky", () => {
  const [sx, sy] = spiritHome({fire:"burning", things:[]});
  const tall = (line: ReturnType<typeof unfurled>[number]) => line.map(([, y, , tipY]) => y-tipY);
  // Unopened, nothing stands.
  for (const line of unfurled(0, 0)) assert.ok(Math.max(...tall(line)) < 1);
  for (const t of [0, 7, 40, 300]) {
    const open = unfurled(t, 1), rays = open.flat();
    assert.ok(Math.min(...rays.map(([x]) => x)) < 40 && Math.max(...rays.map(([x]) => x)) > 350, "it reaches across the sky");
    for (const line of open) assert.ok(Math.max(...tall(line)) > 60, "every ribbon stands tall");
    for (const [x, y, tipX, tipY] of rays) {
      // The hem hangs above the far ridge, where the land hides nothing of it, and well clear of the spirit below.
      assert.ok(y < 215 && y < sy-80, `a hem at ${y} hangs into the land`);
      assert.ok(tipY <= y, "rays stand up from the hem");
      assert.ok(Math.hypot(tipX-sx, tipY-sy) >= Math.hypot(x-sx, y-sy), "rays fan out from the spirit");
    }
  }
  // The two great ribbons leave the land just above the spirit, one to each side.
  const roots = unfurled(0, 1).slice(1).map(line => line[0]!);
  for (const [x] of roots) assert.ok(Math.abs(x-sx) < 12);
  assert.ok(unfurled(0, 1)[1]!.at(-1)![0] > sx && unfurled(0, 1)[2]!.at(-1)![0] < sx);
  // It opens from there outward and never draws back: the near rays stand first, and a ribbon only gains rays and height.
  // (A single ray may lean as its ribbon spreads beneath it, so the ribbon is measured whole.)
  const half = unfurled(0, .3)[2]!;
  assert.ok(tall(half)[4]! > 10 && tall(half).at(-8)! < 1, "the far end waits for the ribbon to reach it");
  const standing = (line: ReturnType<typeof unfurled>[number]) => tall(line).filter(height => height > 4).length;
  const height = (line: ReturnType<typeof unfurled>[number]) => tall(line).reduce((sum, h) => sum+h, 0);
  for (let open = 0; open < 1; open += .05) unfurled(0, open).forEach((line, n) => {
    const later = unfurled(0, open+.05)[n]!;
    assert.ok(standing(later) >= standing(line) && height(later) >= height(line)-1e-9, `ribbon ${n} drew back at ${open}`);
  });
});

test("the sky opens once for whoever is there, and is found as it is by whoever arrives", () => {
  const cast = skyAfter(null, "gold", true, 1000, false)!;
  assert.deepEqual([0, 2600, 5200, 9000].map(after => unfurling(cast, 1000+after, false)), [0, .5, 1, 1]);
  assert.ok(surge(cast, .25) > .99 && surge(cast, .5) < 1e-9 && surge(cast, 1) < 1e-9, "the spirit flares as it lets go, once");
  // While the answer lasts nothing starts again, whatever else changes here.
  assert.equal(skyAfter(cast, "gold", true, 3000, false), cast);
  // Arriving, or returning to the tab, finds it open, with no flare.
  for (const found of [skyAfter(null, "gold", false, 1000, false)!, skyAfter(cast, "gold", false, 1200, false)!]) {
    assert.equal(unfurling(found, 1200, false), 1);
    assert.equal(surge(found, 1), 0);
  }
  // Undone part-way, it folds from where it had got to, and then it is gone.
  const undone = skyAfter(cast, undefined, true, 3600, false)!;
  assert.deepEqual([undone.color, undone.lit], ["gold", false]);
  assert.deepEqual([0, 450, 900, 5000].map(after => unfurling(undone, 3600+after, false)), [.5, .25, 0, 0]);
  assert.equal(skyAfter(undone, undefined, true, 3700, false), undone, "a second snapshot does not restart the fold");
  assert.equal(skyAfter(undone, undefined, true, 4600, false), null);
  // Cast again while folding, it opens from where it is.
  assert.equal(unfurling(skyAfter(undone, "gold", true, 4050, false), 4050, false), .25);
  // Expired or undone while nobody was here, it is simply not there. So is one in a campsite just arrived at.
  assert.equal(skyAfter(cast, undefined, false, 9000, false), null);
  assert.equal(skyAfter(null, undefined, true, 9000, false), null);
  // Another spell's answer opens in its own colour from nothing.
  const next = skyAfter(cast, "violet", true, 9000, false)!;
  assert.deepEqual([next.color, unfurling(next, 9000, false)], ["violet", 0]);
  // Where motion is reduced it is whole or absent, never part-way.
  assert.equal(unfurling(skyAfter(null, "gold", true, 1000, true), 1000, true), 1);
  assert.equal(unfurling(cast, 1001, true), 1);
  assert.equal(skyAfter(cast, undefined, true, 3600, true), null);
});

test("each spell's colour is its own in the sky", () => {
  const channels = (hex: string) => [1, 3, 5].map(i => parseInt(hex.slice(i, i+2), 16)) as [number, number, number];
  const light = (hex: string) => Math.max(...channels(hex))+Math.min(...channels(hex));
  const names = ["gold", "orange", "red", "rust", "green", "violet", "white", "navy", "black", "silver"];
  assert.equal(new Set(names.map(name => JSON.stringify(sheerInks(name)))).size, names.length);
  // Rust is redder and deeper than orange, and gold yellower than either.
  const [gold, orange, rust, red] = ["gold", "orange", "rust", "red"].map(name => channels(sheerInks(name).fold)) as unknown as [number[], number[], number[], number[]];
  assert.ok(rust[1]! < orange[1]!-25 && orange[1]! < gold[1]!-25 && red[1]! < rust[1]!);
  // White and silver stay pale and unsaturated: a colour is not invented where the spell had none.
  for (const name of ["white", "silver"]) { const [r, g, b] = channels(sheerInks(name).fold); assert.ok(Math.max(r, g, b)-Math.min(r, g, b) < 70 && light(sheerInks(name).fold) > 380); }
  // Navy is blue, and a deep one. Black hangs as dark folds between pale tips and a moonlit hem, with little of its own light.
  const navy = channels(sheerInks("navy").fold);
  assert.ok(navy[2]! > navy[0]!+60 && light(sheerInks("navy").fold) < 300);
  const black = sheerInks("black");
  assert.ok(light(black.fold) < 140 && light(black.hem) > 2*light(black.fold) && black.gleam < sheerInks("gold").gleam);
  assert.ok(light(sheerInks("navy").fold) > light(black.fold), "navy is not black");
});

test("the vector drawing hangs the unfurled spirit behind the moon, the hills and the trees, in the spell's colour", () => {
  const drawn = (aurora?: string, more: Loose = {}) => scene({...campsiteModel({you:home.name, campsites:[{...home, lichen:aurora ?? "gold", aurora}]}), ...more});
  const plain = drawn(), gold = drawn("gold");
  assert.match(plain, /<g data-layer="sky"><\/g>/);
  assert.doesNotMatch(plain, /class="rising"/);
  // Taking the sky and the spirit's rising light away leaves the campsite exactly as it is without them.
  const without = gold.replace(/(<g data-layer="sky">).*?(<\/g><\/g><g class="moon once">)/s, "$1$2").replace(/<g class="rising">.*?(<g class="hover">)/s, "$1");
  assert.equal(without, plain);
  // Painted in order: night and stars, the sky, then the moon, the far hills, the trees and everything nearer.
  const order = ['url(#night)', 'data-layer="sky"', 'url(#sheer)', 'class="moon once"', 'fill="#405775"', 'fill="#203e50"', 'data-layer="terrain"', 'id="spirit"'].map(mark => gold.indexOf(mark));
  assert.ok(order.every((at, i) => at > (order[i-1] ?? -1)), `layers out of order: ${order}`);
  // The sky and the spirit's light are the spell's colour.
  const inks = sheerInks("gold");
  for (const ink of [inks.hem, inks.fold, inks.tip]) assert.ok(gold.includes(ink));
  assert.ok(!drawn("violet").includes(inks.hem) && drawn("violet").includes(sheerInks("violet").hem));
  assert.match(gold, new RegExp(`<g class="rising">.*${inks.stream}.*<g class="hover">`, "s"));
  assert.equal((gold.match(/class="spore"/g) ?? []).length, 18);
  // It hangs open and still: all three ribbons stand, and nothing in it is animated.
  const sky = gold.match(/<g data-layer="sky">(.*?)<\/g><\/g><g class="moon once">/s)![1]!;
  assert.equal((sky.match(/<g opacity=/g) ?? []).length, 3);
  assert.ok((sky.match(/fill-opacity/g) ?? []).length > 150);
  assert.doesNotMatch(sky+gold.match(/<g class="rising">.*?<g class="hover">/s)![0], /animat/);
  // A burnt forest has no sky left.
  assert.doesNotMatch(drawn("gold", {burned:true}), /url\(#sheer\)|class="rising"/);
});
