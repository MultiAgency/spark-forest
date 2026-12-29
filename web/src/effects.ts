import { spiritCue } from "./campsite.ts";
import { hue, lichens, rand, spiritHome } from "./campsite-model.ts";
import { $, motionPreference } from "./dom.ts";
import { sound } from "./sound.ts";
import type { Model } from "./campsite-model.ts";
import type { Sprig } from "./contract.ts";
import type { Prompt } from "./conversation.ts";

// Keep a fixed touch target around the spirit's resting point as it bobs.
type Home = Pick<Model, "fire" | "things" | "terrain">;
export function spiritPosition(c: Home) {
  const view=$("view");
  const scale=view.clientWidth/390;
  const [x,y]=$("scene").hasAttribute("data-shy") ? lichens(c.terrain, !view.classList.contains("pixi")).gather
    : spiritHome(c, $("scene").matches(".familiar,.learning"));
  const top=view.clientHeight-(480-y)*scale;
  return {scale,left:view.clientWidth/2+(x-195)*scale,
    top:view.classList.contains("pixi") ? Math.max(30*scale,top) : top};
}

// Lichen grows on more than one tree. A touch on one wakes the rest for a
// moment, nearest first: the same patches the campsite paints. Nothing is drawn at rest.
const patches = (home: Home) => lichens(home.terrain, !$("view").classList.contains("pixi")).patches.map(([x,y,,size]) => [x,y,12*size] as const);
export function wakeLichen(home: Home) {
  if (document.hidden || motionPreference.matches) return;
  const view=$("view"), {scale,left,top}=spiritPosition(home);
  for (const [x,y,size] of patches(home)) {
    const glow=document.createElement("i");
    glow.className="lichen-glow"; glow.setAttribute("aria-hidden","true");
    const at=[view.clientWidth/2+(x-195)*scale, view.clientHeight-(480-y)*scale] as const;
    glow.style.cssText=`left:${at[0]}px;top:${at[1]}px;width:${size*2.2*scale}px;height:${size*2.2*scale}px`;
    view.append(glow);
    const lit=glow.animate([{opacity:0,scale:.4},{opacity:.95,scale:1.15,offset:.3},{opacity:.7,scale:1,offset:.6},{opacity:0,scale:.9}],
      {duration:1700,delay:Math.hypot(at[0]-left,at[1]-top)*2.2,easing:"ease-out"});
    lit.onfinish=lit.oncancel=()=>glow.remove();
  }
}

// Without firelight a colour spell cannot take. The lichen reaches for the
// colour anyway: it catches, gutters twice, and fades back to its own.
export function flickerLichen(home: Home, color: string) {
  if (document.hidden) return;
  const view=$("view"), {scale,left,top}=spiritPosition(home), tint=hue(color), still=motionPreference.matches;
  const spots: (readonly [x: number, y: number, size: number])[] = [[left,top,30*scale], ...patches(home).map(([x,y,size]) =>
    [view.clientWidth/2+(x-195)*scale, view.clientHeight-(480-y)*scale, size*2.4*scale] as const)];
  for (const [x,y,size] of spots) {
    const glow=document.createElement("i");
    glow.className="lichen-glow"; glow.setAttribute("aria-hidden","true");
    glow.style.cssText=`left:${x}px;top:${y}px;width:${size}px;height:${size}px;`+
      `background:radial-gradient(${tint}, ${tint}aa 38%, ${tint}00 70%)`;
    view.append(glow);
    const frames = still ? [{opacity:0},{opacity:.6,offset:.3},{opacity:0}]
      : [{opacity:0,scale:.5},{opacity:.9,scale:1.1,offset:.18},{opacity:.25,offset:.32},{opacity:.75,scale:1,offset:.46},
         {opacity:.15,offset:.62},{opacity:.4,offset:.74},{opacity:0,scale:.85}];
    const lit=glow.animate(frames,{duration:still?900:1900,delay:still?0:Math.hypot(x-left,y-top)*1.6,easing:"ease-out"});
    lit.onfinish=lit.oncancel=()=>glow.remove();
  }
}

// A short, seeded release of spores when a meaning is recalled. No per-frame work at rest.
export function clearSparks() {
  for (const spark of document.querySelectorAll(".memory-spark")) spark.remove();
}
motionPreference.addEventListener("change",clearSparks);
export function recall(sprig: Sprig, home: Home | null | undefined, prompt: Prompt) {
  if (prompt.mode === "preview") sound?.spell(sprig, "preview");
  if (!home || document.hidden || motionPreference.matches) return;
  const seed = sprig[1];
  const view=$("view");
  const {scale,left,top}=spiritPosition(home);
  for (let i=0;i<13;i++) {
    const k=seed%65521+i, side=rand(k)-.5, size=(1.5+rand(k+47)*1.8)*scale;
    const spark=document.createElement("i");
    spark.className="memory-spark"; spark.setAttribute("aria-hidden","true");
    spark.style.cssText=`left:${left}px;top:${top}px;width:${size}px;height:${size}px`;
    view.append(spark);
    const frames=[0,.25,.5,.75,1].map(t=>{
      const x=side*(34+130*t)+Math.sin(k+t*6)*5, y=-12-(90+45*rand(k+19))*t+65*t*t;
      return {transform:`translate(${x*scale}px,${y*scale}px) scale(${1-t*.6})`,opacity:Math.sin(t*Math.PI)};
    });
    const flight=spark.animate(frames,{duration:850+rand(k+55)*500,delay:rand(k+9)*300,fill:"both"});
    flight.onfinish=flight.oncancel=()=>spark.remove();
  }
}

let lessonTimer: ReturnType<typeof setTimeout> | undefined;
export function celebrate(seed: Sprig | null | undefined, casting = false) {
  if (document.hidden) return;
  // A trial gets its one phrase only if the campsite actually changes.
  if (!casting) sound?.spell(seed, "learn");
  spiritCue({learning:true});
  clearTimeout(lessonTimer);
  lessonTimer = setTimeout(() => { spiritCue({learning:false}); }, 1400);
}

// Each real use sends one pulse through the roots. Pixi has its own version.
export function echoLight() {
  const spirit=$("spirit");
  if (!$("scene").matches(".on") || motionPreference.matches) return;
  spiritCue({echo:performance.now()});
  if (!spirit) return;
  const {e:x,f:y}=new DOMMatrix(getComputedStyle(spirit).transform);
  const group=document.createElementNS("http://www.w3.org/2000/svg","g");
  group.classList.add("echo");
  group.setAttribute("aria-hidden","true");
  group.style.cssText="pointer-events:none;filter:drop-shadow(0 0 3px #ffb64c)";
  spirit.before(group);
  const root=`M-10 399 Q49 390 76 412 T150 434 Q206 413 225 428 T${x} ${y+18}`;
  const paths=[root,"M76 412 Q91 426 89 449 L108 459","M150 434 Q173 445 180 465","M225 428 Q246 447 278 434 L298 441"];
  paths.forEach((d,i)=>{
    const path=document.createElementNS("http://www.w3.org/2000/svg","path");
    for (const [key,value] of Object.entries({d,fill:"none",stroke:"#ffe299","stroke-width":i?1:2,pathLength:1,"stroke-dasharray":"1 1"}))
      path.setAttribute(key,String(value));
    group.append(path);
    const motion=path.animate([{strokeDashoffset:1,opacity:0},{strokeDashoffset:0,opacity:1,offset:.65},
      {strokeDashoffset:-1,opacity:0}],{duration:i?1100:2400,delay:i*290,fill:"both"});
    if (!i) motion.onfinish=()=>group.remove();
  });
}

// Every press answers at once, in the forest's own light: embers where something is chosen or sent,
// spores where the spirit is asked, and motes drawn back in where something is undone.
type Burst = "ember" | "spore" | "undo" | "star";
const MOTES: Readonly<Record<Burst, readonly [core: string, glow: string]>> = {
  ember:["#ffe7ad", "#ffb45c"], spore:["#e6fbd0", "#93d9a7"], undo:["#e2edf7", "#9fbad3"], star:["#ffffff", "#a5e1ff"]
};
let bursts = 0;
export function burst(x: number, y: number, kind: Burst, host: Element = document.body) {
  if (document.hidden || motionPreference.matches) return;
  const [core, glow] = MOTES[kind], seed = ++bursts * 31, rising = kind === "ember" || kind === "star" ? 18 : 4;
  // A dialog is its own top layer: what lights inside it is placed against it.
  const origin = host === document.body ? {left:0, top:0} : host.getBoundingClientRect();
  for (let i = 0; i < 9; i++) {
    const mote = document.createElement("i"), size = 3 + rand(seed + i) * 2.5;
    mote.className = "mote"; mote.setAttribute("aria-hidden", "true");
    mote.style.cssText = `left:${x - origin.left}px;top:${y - origin.top}px;width:${size}px;height:${size}px;background:${core};box-shadow:0 0 8px 2px ${glow}`;
    host.append(mote);
    const turn = i / 9 * Math.PI * 2 + rand(seed + i + 9) * .6, reach = 16 + rand(seed + i + 17) * 26;
    const [dx, dy] = [Math.cos(turn) * reach, Math.sin(turn) * reach * .7 - rising];
    const frames = kind === "undo"
      ? [{transform:`translate(${dx}px,${dy}px)`, opacity:0}, {opacity:1, offset:.45}, {transform:"translate(0,0) scale(.4)", opacity:0}]
      : [{transform:"scale(.6)", opacity:1}, {transform:`translate(${dx}px,${dy}px)`, opacity:.9, offset:.55},
         {transform:`translate(${dx * 1.15}px,${dy * 1.15 - rising}px) scale(.3)`, opacity:0}];
    const flight = mote.animate(frames, {duration:520 + rand(seed + i + 29) * 260, easing:"cubic-bezier(.2,.7,.3,1)"});
    flight.onfinish = flight.oncancel = () => mote.remove();
  }
}
// From the pointer when there is one, else from the middle of what was pressed.
function at(e: MouseEvent, target: Element) {
  const box = target.getBoundingClientRect();
  return e.detail ? [e.clientX, e.clientY] as const : [box.left + box.width / 2, box.top + box.height / 2] as const;
}
const PRESSES: readonly (readonly [selector: string, kind: Burst])[] = [
  ["#picks button:not([aria-expanded]), #steps button, #visit, #borrow, #sendWish", "ember"],
  ["#listen", "spore"],
  ["#undo", "undo"],
];
// Read before the button's own handler runs, which may disable it or take it away.
document.addEventListener("click", e => {
  const target = (e.target as Element | null)?.closest?.("button");
  if (!target || target.disabled) return;
  const press = PRESSES.find(([selector]) => target.matches(selector));
  if (!press) return;
  burst(...at(e, target), press[1], target.closest("dialog") ?? document.body);
  if (press[1] !== "spore") sound?.tap();
}, {capture:true});
// Words sent rise from the button that sends them, however they were sent.
document.addEventListener("submit", e => {
  const button = (e.target as HTMLFormElement).querySelector<HTMLButtonElement>("button:not([type=button])");
  if (!button) return;
  const box = button.getBoundingClientRect();
  burst(box.left + box.width / 2, box.top + box.height / 2, "ember");
  sound?.rise();
});
