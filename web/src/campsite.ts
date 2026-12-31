import { $, motionPreference } from "./dom.ts";
import { changed, lichens, campsiteModel, memoryModel, carryPose, freshFire, hasFlames, skyAfter } from "./campsite-model.ts";
import { limb, scene } from "./art.ts";
import { camera, FOOT, MID } from "./camera.ts";
import { sound } from "./sound.ts";
import type { Memory, Model, Opening, Sky } from "./campsite-model.ts";
import type { Forest, Sprig } from "./contract.ts";
import type { Drawing, Prompt } from "./conversation.ts";
import type { createGrove } from "./grove.ts";
import type { Sheet } from "./rings.ts";

type Pose = ReturnType<typeof carryPose>;
// How the spirit holds itself. Both renderers read the same cues.
export type Cues = {
  near: boolean; first: boolean; reduced: boolean; familiar: boolean; learning: boolean; mood: string; shy: boolean;
  carry?: Pose | null; wake?: number | null; echo?: number | null; emerge?: number | null; heard?: number | null;
  sky?: Sky | null;
} & Partial<Memory>;
type Grove = Awaited<ReturnType<typeof createGrove>>;

// Paint the first snapshot immediately. Upgrade only the drawing, so loading or
// losing WebGL never resets the conversation, the map or a trip to the pile.
const view = $("scene");
const vector = document.createElementNS("http://www.w3.org/2000/svg", "svg");
vector.setAttribute("viewBox", "0 0 390 480");
vector.setAttribute("preserveAspectRatio", "xMidYMax slice");
vector.setAttribute("aria-hidden", "true");
const cues: Cues = {near:true, first:false, reduced:motionPreference.matches, familiar:false, learning:false, mood:"", shy:false};
let grove: Grove | null | undefined, loading: Promise<boolean> | undefined, painted = true, late = false;
let drawing: Model | null | undefined, displayed: Model | null | undefined, signature: string | undefined, tripFrame = 0;
let sheet: Sheet | null = null;

function fallback(error: unknown) {
  const failed = grove;
  grove = null;
  painted = false;
  draw(drawing);
  failed?.destroy();
  console.warn("Using the vector campsite.", error);
}

function load() {
  // A painted stage that is slow to come is not waited for: the sheet is shown plain until it does.
  setTimeout(() => { if (grove === undefined) { late = true; refresh(); } }, 1200);
  loading = import("./grove.ts").then(module => module.createGrove(fallback)).then(renderer => {
    grove = renderer;
    draw(drawing);
    return !!grove;
  }).catch(error => { fallback(error); return false; });
}

// Only the isolated study switches between renderers by hand.
export async function useWatercolor(enabled: boolean) {
  painted = enabled;
  if (enabled && !loading) load();
  await loading;
  draw(drawing);
  return !!grove;
}

function refresh() {
  // The painted stage shows the map too. Without it, #rings shows the same sheet as plain elements.
  const charted = painted && !!grove && !!drawing && !!sheet;
  $("view").classList.toggle("charted", charted);
  view.classList.toggle("aloft", charted && !cues.near);
  // While the painted stage is on its way the sheet waits a moment for it, so as not to be painted twice.
  if (sheet && !charted && (grove !== undefined || !painted || late)) sheet.plain();
  if (!grove) return;
  try {
    grove.survey(sheet);
    grove.update(cues, painted && !!drawing && (cues.near || charted) && !document.hidden);
  } catch (error) { fallback(error); }
}

// The forest's map, and whether it is all a visitor sees yet.
export function showChart(next: Sheet | null, first: boolean) {
  sheet = next;
  cues.first = first && !!next;
  refresh();
}

export function spiritCue(change: Partial<Cues>) {
  if ((Object.keys(change) as (keyof Cues)[]).every(key => cues[key] === change[key])) return;
  Object.assign(cues, change);
  for (const key of ["familiar","learning"] as const) view.classList.toggle(key, !!cues[key]);
  view.dataset.mood = cues.mood;
  refresh();
}

// The visitor is speaking. While the spirit is still only lichen, every patch glimmers faintly together: once at a
// time, however fast they type, and as a steady brightening where motion is reduced.
let hush = 0;
export function heard() {
  if (!cues.shy) return;
  const now = performance.now();
  if (cues.heard && now - cues.heard < 600) return;
  cues.heard = now;
  view.toggleAttribute("data-heard", true);
  clearTimeout(hush);
  hush = window.setTimeout(() => { view.removeAttribute("data-heard"); refresh(); }, 1100);
  refresh();
}

// A fire lit in front of the visitor brings the spirit out of the trees.
let arriving = 0;
function reveal() {
  cues.emerge = performance.now();
  $("spirit")?.classList.add("emerging");
  // Nothing to ask it until it has reached the fire.
  view.classList.add("emerging");
  clearTimeout(arriving);
  arriving = window.setTimeout(() => view.classList.remove("emerging"), cues.reduced ? 600 : 1600);
  sound?.chime();
}

export function showCampsite(near: boolean) {
  cues.near = near;
  view.classList.toggle("on", near);
  refresh();
}

document.addEventListener("visibilitychange", refresh);
motionPreference.addEventListener("change", () => {
  cues.reduced = motionPreference.matches;
  refresh();
});

// The painting lies behind the whole page, wherever #view happens to be in it. In the plain drawing the distant
// landscape stretches to fill a taller page, and is mirrored on either side to fill a wider one.
function frameCampsite() {
  const {scale, x, foot, left, top, tuck, tall, wide, high}=camera();
  Object.assign(view.style, {left:-left+"px", top:-top+"px"});
  vector.setAttribute("viewBox",`${MID-x/scale} ${FOOT-foot/scale} ${wide/scale} ${high/scale}`);
  vector.style.setProperty("--landscape-scale",String(Math.max(1,(tall+480-FOOT)/480)));
  vector.style.setProperty("--tuck",String(tuck));
  // Where the spirit hovers, for the words that come from it.
  document.body.style.setProperty("--spirit-y",foot-(FOOT-304)*scale+"px");
  document.body.style.setProperty("--spirit-x",x+(247-MID)*scale+"px");
  document.body.style.setProperty("--unit",scale+"px");
}
new ResizeObserver(frameCampsite).observe($("view"));
addEventListener("resize",frameCampsite);

function draw(c: Model | null | undefined, was?: Model | null, opening?: Opening) {
  drawing = c;
  const active = painted ? grove : null;
  $("view").classList.toggle("pixi", !!active);
  document.body.classList.toggle("painted", !!active);
  if (!c) { view.replaceChildren(); refresh(); return; }
  const sheet = active ? active.canvas : vector;
  if (active) {
    try { active.paint(c, was, opening); }
    catch (error) { fallback(error); return; }
    vector.replaceChildren();
  } else {
    vector.innerHTML = scene(c, was, opening);
    if (cues.carry) {
      vector.insertAdjacentHTML("beforeend", `<g id="carried">${limb("translate(0 24) scale(.56)")}</g>`);
    }
  }
  Object.assign(sheet.dataset, {place:c.name, heat:c.fire, logs:c.logs});
  if (view.firstChild !== sheet) view.replaceChildren(sheet);
  if (!active && cues.carry) moveLog(cues.carry);
  refresh();
}

// A returning visitor sees the remembered spell open over what it made.
export function rememberSpell(spell: Sprig | null | undefined, thing: string) {
  if (spell && displayed && !cues.carry) draw(displayed, undefined, {spell, things:[thing]});
}

function moveLog(pose: Pose) {
  cues.carry = pose;
  if (painted && grove) return; // The ticker samples the same pose.
  const at = ([x,y]: Pose["spirit"]) => `translate(${x}px,${y}px) scale(1.16)`;
  $("spirit")!.style.transform = at(pose.spirit);
  $("carried")!.style.visibility = pose.held ? "" : "hidden";
  $("carried")!.style.transform = at(pose.log) + ` rotate(${pose.tilt}rad)`;
}

// A spell names the sprig of the cast that produced this snapshot, if any.
export function renderCampsite(data: Forest, near: boolean, prompt?: Prompt | Drawing, spell?: Sprig | null) {
  if (!loading) load();
  const c = campsiteModel(data, prompt);
  const memory = memoryModel(data);
  const key = JSON.stringify(c);
  if (signature === key) {
    spiritCue(memory);
    return;
  }
  Object.assign(cues, memory);
  const was = displayed;
  displayed = c;
  signature = key;
  cancelAnimationFrame(tripFrame);
  cues.carry = null;
  view.classList.remove("carrying");
  cues.sky = skyAfter(cues.sky, c?.aurora, !!c && !!was && was.name === c.name && was.mark === c.mark && !document.hidden,
    performance.now(), cues.reduced);
  view.dataset.sky = c?.aurora || "";
  view.dataset.fire = c?.fire || "";
  view.dataset.lichen = c?.lichen === "green" ? "" : c?.lichen || "";
  view.dataset.threads = c?.threads === "green" ? "" : c?.threads || "";
  // The spirit keeps to the trees wherever no fire has been lit.
  const hid = cues.shy;
  cues.shy = !!c && !c.fire;
  // Revealed once the new drawing is in place: the vector fallback rebuilds the spirit's node.
  const emerging = hid && !cues.shy && !!c && was?.mark === c.mark;
  view.toggleAttribute("data-shy", cues.shy);
  // Where the vector drawing's spirit hides among its own trees, and comes out from.
  if (c) lichens(c.terrain, true).gather.forEach((at, i) => view.style.setProperty(i ? "--hide-y" : "--hide-x", at + "px"));
  view.setAttribute("aria-label", c?.mark
    ? `${c.title || c.name}. ${c.look} Here: ${c.things.join(", ") || "nothing yet"}.${c.fire === "cold" ? " The spirit is asleep beside the ashes." : ""}${cues.shy ? " The spirit keeps to the trees." : ""}${c.logs ? " Dry wood lies among the trees." : " No dry wood is left nearby."}`
    : "A campsite in the forest.");
  if (!c) return draw(null);
  const prior = was && c.mark && was.mark === c.mark && !document.hidden && !data.over ? was : undefined;
  const fresh = prior && freshFire(c, prior);
  const feed = fresh && prior?.lit && (c.fire === "blazing" || c.fire === "kindling");

  const finish = () => {
    cues.carry = null;
    view.classList.remove("carrying");
    const waking = fresh && prior?.fire === "cold" && hasFlames(c);
    cues.wake = waking && !cues.reduced ? performance.now() : null;
    draw(c, prior, prior && spell ? {spell, things:changed(c, prior)} : undefined);
    if (emerging) reveal();
    if (feed && !document.hidden) sound?.land();
    if (waking) {
      $("spirit")?.classList.add("waking");
      sound?.chime();
    }
  };
  if (!feed || !prior || !near || cues.reduced) return finish();

  // Only a new place snapshot can supersede a trip. A new lesson cannot.
  view.classList.add("carrying");
  cues.carry = carryPose(prior,c,0);
  draw({...prior, logs:c.logs});
  const start = performance.now();
  const travel = (now: number) => {
    const progress = Math.max(0, (now-start)/1050);
    if (progress >= 1 || cues.reduced || !cues.near) return finish();
    moveLog(carryPose(prior,c,progress));
    tripFrame = requestAnimationFrame(travel);
  };
  tripFrame = requestAnimationFrame(travel);
}
