import { showCampsite } from "./campsite.ts";
import { $, motionPreference } from "./dom.ts";
import { esc, tree, flame, coals, many, sprig } from "./art.ts";
import { sheerInks, rand, hasFlames, logCount, freshFire } from "./campsite-model.ts";
import { data, mine } from "./session.ts";
import { sound } from "./sound.ts";
import { burst } from "./effects.ts";
import { burnSheet, campAt, campsOnSheet, charted, PITH_AT, sheetAt, viewAt } from "./rings.ts";
import type { Point } from "./campsite-model.ts";
import type { Campsite, Forest, Light, Mark } from "./contract.ts";
import type { Conversation } from "./conversation.ts";

export type MapOptions = {
  readonly conversation: Conversation;
  readonly refresh: (find?: string) => Promise<Forest | undefined>;
  readonly invalidate: () => void;
  readonly preview: (words: string) => unknown;
  readonly enter: (title: string) => unknown;
  readonly follow: (light: Light) => unknown;
  readonly tell: (line: string) => void;
};
export type ForestMap = ReturnType<typeof createMap>;

// A campsite where the map draws it, and the group that holds its one glade.
// On the forest's own sheet a glade sits at its camp, small. Without a sheet, glades fill a grid.
type Placed = Campsite & { readonly plot: Point; readonly size: number };
type Slot = SVGGElement & { readonly firstElementChild: SVGGElement | null };
type Focusable = HTMLElement | SVGElement;

export function createMap({conversation, refresh, invalidate, preview, enter, follow, tell}: MapOptions) {
  const drawn: Record<string, { key: string; g: Slot; c: Placed }> = {};
  let burning = false;
  let selected: Mark | null=null, missing="", searching=false, mapMessage="", mapRevision=0;
  let mapOpener: Focusable | null=null;
  // Where the visitor pointed on the forest, until a name makes a campsite of it.
  let pick: readonly [number, number] | null=null;
  const pin=$("forest").appendChild(document.createElementNS("http://www.w3.org/2000/svg","circle"));
  pin.setAttribute("class","pick"); pin.setAttribute("r","7");
  // The same choice on the opening screen, where the forest is the picture and not yet a map.
  const stake=$("view").appendChild(document.createElement("i"));
  stake.className="stake";
  const within=(spot: readonly [number, number])=>Math.hypot(...spot) <= 185 && Math.abs(spot[0]) <= 180;
  function choose(spot: typeof pick) {
    pick=spot;
    stake.hidden=true;
    pin.style.display=spot ? "" : "none";
    $("search").querySelector("button")!.textContent=spot ? "Make camp" : "Find";
    if (spot) { pin.setAttribute("cx",String(PITH_AT[0]+spot[0])); pin.setAttribute("cy",String(PITH_AT[1]+spot[1])); }
  }
  choose(null);
  function clearResult() {
    selected=null;
    missing=mapMessage="";
    clearDiscovery();
  }
  function resetLookup() {
    clearResult();
    $("query").value="";
  }
  const selectedPlace=()=>data?.campsites.find(c=>c.mark && c.mark===selected);
  const fireReport: Record<string, string>={kindling:"The kindling is catching.",blazing:"The fire is blazing.",burning:"The fire burns steadily.",embers:"Only glowing embers remain.",cold:"The ashes are cold."};
  const reportFor=(c: Campsite)=>c.fire && fireReport[c.fire] || "No fire here yet.";
  /* Show the current campsite and the result of the latest lookup. */
  const X = (c: Placed) => c.plot[0], Y = (c: Placed) => c.plot[1];
  function shown(): Placed[] {
    const places=data!.campsites.filter(c=>c.title && (c.name===data!.you || c.mark===selected));
    const rows=Math.ceil(places.length/2);
    return places.map((c,i)=>{
      const camp=campAt(c.at);
      if (camp) return {...c,plot:camp,size:.3};
      const x=i===places.length-1 && i%2===0 ? 195 : 100+i%2*190;
      const y=74+144*Math.floor(i/2)+72*Math.max(0,3-rows);
      return {...c,plot:[x,y],size:1};
    });
  }
  const LAND: Record<string, string> = {
    pines: tree(-63, 1, 1.46, "#103532") + tree(-47, 7, 1.04, "#1e5041") + tree(62, 3, 1.34, "#123d34") + tree(48,-6,.86,"#27614c"),
    birch: [-60, 62, -48].map((x, i) => `<path stroke="#e6ebe2" stroke-width="5" d="M${x} ${6 + i * 9}v-38"/><path stroke="#34413c" stroke-width="5" stroke-dasharray="2 8" d="M${x} ${3 + i * 9}v-34"/><circle cx="${x}" cy="${-38 + i * 9}" r="14" fill="#6d9a62"/>`).join(""),
    meadow: `<path d="M-62 0q-4-14-11-18M-61 0q0-16 5-25M50-5q0-19 8-23M51-4q5-14 13-12" stroke="#8aab79" stroke-width="2" fill="none"/>
      <path d="M-74-18l-3-5 7 2zM-56-25l-2-6 7 3zM58-28l1-6 5 5zM64-16l2-6 4 6z" fill="#edc293"/>`, ridge: `<path fill="#5d6f7d" d="M-74 8l16-38 12 14 10-22 18 46z"/><path fill="#77899a" d="M36 4l14-30 22 32z"/>`,
    river: `<path fill="none" stroke="#4b8fb5" stroke-width="15" stroke-linecap="round" d="M-72-14C-40-34-14-22 12-32S52-40 74-26"/><path fill="none" stroke="#a8d4e6" stroke-width="2" stroke-dasharray="12 16" d="M-66-15C-40-32-14-20 12-30S52-38 70-26"/>`,
    barn: `<path fill="#7c3b2e" d="M-66 4v-32l24-18 24 18v32z"/><path fill="#3a1a15" d="M-52 4v-22h20v22z"/><path stroke="#a65a45" stroke-width="3" fill="none" d="M-70-26l28-21 28 21"/>` };
  const PIT = `<path stroke="#5a3a22" stroke-width="5" stroke-linecap="round" d="M-11 11l22-6M-11 5l22 6"/>`;
  // Dry wood lying near the fire, one log for each that has fallen.
  const wood = (count: number) => `<g fill="#9a6b3f" stroke="#5c3c22">${[[48, 30], [58, 30], [53, 22]].slice(0, count).map(([x, y]) => `<circle cx="${x}" cy="${y}" r="5"/>`).join("")}</g>`;

  function glade(c: Placed, was: Campsite | undefined) {
    const fresh = hasFlames(c) && was && freshFire(c, was), ash = c.burned, dim = c.lit ? 1 : .7;
    const label=c.title || c.name;
    const heat={kindling:.45,blazing:1,burning:.72,embers:.28}[String(c.fire)] || 0;
    const seed=c.at[0]*2+c.at[1];
    const grass=many(32,i=>{
      const a=i*2.4, r=Math.sqrt(rand(seed+i));
      return `M${Math.cos(a)*71*r} ${Math.sin(a)*37*r+5}l${rand(seed+i+6)*7-4} -2`;
    });
    const edge="M-83 3Q-84-24-50-33C-23-49 15-42 39-38Q78-29 83-2Q90 20 59 35C33 52-15 51-39 44Q-81 32-83 3Z";
    // On the painted forest a campsite is only an opening in the canopy: a ring, its light, and its name.
    // The sheet already shows the fire, so the marker adds no picture of its own. The clear disc is the touch area.
    if (c.size < 1) return `<g class="glade spot ${c.name === data!.you ? "mine" : ""}" tabindex="0" role="button" aria-pressed="false" aria-label="${esc(label)}. ${reportFor(c)}" data-name="${esc(c.name)}" transform="translate(${X(c)} ${Y(c)}) scale(${c.size})">
      <circle class="ground" r="72" fill="transparent"/>
      <circle class="ring" r="24" fill="none"/>
      <text dominant-baseline="central">${esc(label)}</text></g>`;
    return `<g class="glade ${c.name === data!.you ? "mine" : ""} ${fresh ? "new" : ""}" tabindex="0" role="button" aria-pressed="false" aria-label="${esc(c.title || c.name)}. ${reportFor(c)}" data-name="${esc(c.name)}" transform="translate(${X(c)} ${Y(c)}) scale(${c.size})">
      <path d="${edge}" transform="scale(1.08 1.15)" fill="#071715" opacity=".68"/>
      <path class="ground" d="${edge}" fill="${ash ? "#1c1b1e" : c.terrain === "ridge" ? "#314652" : "url(#grassWash)"}"/>
      ${!ash ? `<path d="${grass}" stroke="#c8d399" stroke-linecap="round" opacity=".27"/>` : ""}
      ${heat ? `<ellipse class="reach" cy="9" rx="${40+51*heat}" ry="${12+36*heat}" fill="url(#hearthWash)" opacity="${.25+.64*heat}"/>` : ""}
      <g opacity="${ash ? .3 : dim}">${LAND[c.terrain] ?? ""}</g>
      ${heat ? `<circle class="glow" r="${heat*65}" fill="url(#light)"/>` : ""}
      ${c.aurora && !ash ? `<path d="M-64-30Q-27-55 0-35T64-43" fill="none" stroke="${sheerInks(c.aurora).stream}" stroke-width="4" opacity=".6"/>` : ""}
      <g opacity="${ash ? .25 : dim}">${wood(logCount(c))}${c.things.includes("fire pit") ? PIT : ""}</g>
      ${hasFlames(c) ? flame(0, 9, c.fire === "kindling" ? .55 : c.fire === "burning" ? .76 : 1.35) : c.fire === "embers" ? coals(0, 9, .42, true) : c.fire === "cold" ? coals(0, 9, .42, false) : ""}
      ${c.lit ? [-34, -14, 6, 22, 38].map(x => `<circle class="spark" style="--x:${x}px" cx="0" cy="-12" r="2.5" fill="#ffd98a"/>`).join("") : ""}
      ${ash ? [-22, 10, 30].map((x, i) => `<circle class="smoke" style="animation-delay:${i * 1.1}s" cx="${x}" cy="4" r="9" fill="#8d949c"/>`).join("") : ""}
      <path class="chosen" fill="#f1ffd6" d="M0-62Q1-54 6-53Q1-52 0-44Q-1-52-6-53Q-1-54 0-62"/>
      <text y="66">${esc(label)}</text></g>`;
  }

  // A light shows the way there. Every fire burning where this visitor is not, and has not looked up by name, is a
  // light to follow: one control each, over the fire, on the opening forest and on the map alike. It has no name
  // here. Following is the only thing it does, and the keeper decides whether the fire is still there to reach.
  type Distant = { readonly light: Light; readonly at: Point };
  const lights=$("view").appendChild(document.createElement("div"));
  lights.id="lights";
  let lightsKey="", choosing: readonly Distant[] | null=null;
  function distant(): Distant[] {
    // The sheet is in view on the opening forest and on the map, never at a campsite or once the forest has burnt.
    if (!data || data.over || burning || !charted() || (near && data.you)) return [];
    const camps=campsOnSheet(), named=new Set(shown().map(c=>c.at[0]*2+c.at[1]));
    return (data.lights ?? []).flatMap((light,i)=>light && camps[i] && !named.has(i) ? [{light, at:camps[i]}] : []);
  }
  const TOUCH=22, APART=8;
  function distanceFrom(e: MouseEvent) {
    const {left,top}=$("view").getBoundingClientRect();
    return (point: Point) => {
      const [x,y]=viewAt(point);
      return Math.hypot(x+left-e.clientX,y+top-e.clientY);
    };
  }
  // Touch targets can overlap on a short map. Resolve a pointer by the
  // painted centers, not the stacking order of transparent controls.
  function nearestSpot(distance: (point: Point) => number, radius = TOUCH) {
    if (near) return;
    let closest: Placed | undefined;
    for (const {c} of Object.values(drawn)) {
      if (c.size >= 1) continue;
      const d = distance(c.plot);
      if (d < radius || (d === radius && c.name === data!.you)) {
        closest = c;
        radius = d;
      }
    }
    return closest;
  }
  function drawLights() {
    const fires=distant().map(fire=>({...fire, on:viewAt(fire.at)}));
    if (choosing && !choosing.every(chosen=>fires.some(fire=>fire.light===chosen.light))) choosing=null;
    const key=JSON.stringify([fires,choosing]);
    if (key===lightsKey) return;
    lightsKey=key;
    const held=(document.activeElement as HTMLElement | null)?.dataset?.light;
    lights.replaceChildren(...fires.map(({light,on:[left,top]})=>{
      const button=document.createElement("button");
      button.type="button"; button.className="light"; button.dataset.light=light;
      button.setAttribute("aria-label","A distant fire. Follow its light.");
      button.style.left=`${left}px`; button.style.top=`${top}px`;
      return button;
    }));
    if (choosing) {
      // Fires too close to tell apart by pointing are offered one by one.
      const [left,top]=viewAt(choosing[0]!.at), choice=lights.appendChild(document.createElement("div"));
      choice.className="light-choice"; choice.setAttribute("role","group"); choice.setAttribute("aria-label","Fires close together");
      choice.style.left=`${left}px`; choice.style.top=`${top}px`;
      choosing.forEach(({light},i)=>{
        const button=choice.appendChild(document.createElement("button"));
        button.type="button"; button.dataset.light=light; button.dataset.chosen="";
        button.textContent=i ? "Another fire" : "A fire";
      });
      choice.querySelector("button")!.focus({preventScroll:true});
    } else if (held) lights.querySelector<HTMLElement>(`.light[data-light="${held}"]`)?.focus({preventScroll:true});
  }
  lights.onclick=e=>{
    // A light is never a place to make camp: nothing under it is asked.
    e.stopPropagation();
    const button=(e.target as Element).closest<HTMLButtonElement>("button[data-light]");
    if (!button || burning || searching || data?.over) return;
    const fires=distant();
    let fire=fires.find(({light})=>light===button.dataset.light);
    // A pointer means the fire nearest it. Where two are as near as each other, the visitor says which.
    if (e.detail>0 && !("chosen" in button.dataset)) {
      const distance=distanceFrom(e), away=({at}: Distant)=>distance(at);
      const reached=fires.filter(candidate=>away(candidate)<=TOUCH*1.5).sort((a,b)=>away(a)-away(b));
      const spot=nearestSpot(distance, reached[0] ? away(reached[0]) : TOUCH);
      if (spot) return visitSpot(spot);
      const close=reached.filter(candidate=>away(candidate)-away(reached[0]!)<APART);
      if (close.length>1 && conversation.canEnter) { choosing=close; return drawLights(); }
      fire=reached[0] ?? fire;
    }
    if (!conversation.canEnter) { mapMessage="Finish your words before following a light."; return render(); }
    choosing=null;
    if (fire) follow(fire.light);
  };
  lights.onkeydown=e=>{ if (e.key==="Escape" && choosing) { e.stopPropagation(); e.preventDefault(); choosing=null; drawLights(); } };

  // The only named spots are home and the search result. Put their names on
  // opposite sides of the pair, at reading size even on a short map.
  function placeSpots() {
    if (near) return;
    const spots = Object.values(drawn).filter(({c}) => c.size < 1).sort((a,b) => Y(a.c)-Y(b.c));
    const view = $("view").getBoundingClientRect();
    const scale = $("forest").getScreenCTM()?.a;
    if (!scale || !view.height) return;
    spots.forEach(({g,c}, i) => {
      const label = g.querySelector("text")!;
      const unit = scale*c.size;
      g.querySelector(".ground")!.setAttribute("r", String(TOUCH/unit));
      const [x,y] = viewAt(c.plot);
      const half = label.getComputedTextLength()/2 + 4;
      const dx = Math.max(half, Math.min(x, view.width-half)) - x;
      const above = spots.length > 1 ? i === 0 : y > view.height-30;
      const dy = Math.max(10, Math.min(y + (above ? -21 : 21), view.height-10)) - y;
      label.setAttribute("transform", `scale(${1/unit}) translate(${dx} ${dy})`);
    });
  }

  function draw(campsites: Placed[]) {
    woods(campsites);
    $("forest").classList.toggle("bright",campsites.length>1 && campsites.every(c=>c.lit));
    for (const name in drawn) if (!campsites.some(c => c.name === name)) { drawn[name]!.g.remove(); delete drawn[name]; }
    for (const c of campsites) {
      const key = JSON.stringify(c) + data!.you, old = drawn[c.name];
      if (old && old.key === key) continue;
      const g = old ? old.g : $("glades").appendChild(document.createElementNS("http://www.w3.org/2000/svg", "g")) as Slot;
      const focused=g.contains(document.activeElement);
      g.innerHTML = c.title ? glade(c, old && old.c) : ""; drawn[c.name] = { key, g, c };
      if (focused) g.firstElementChild?.focus({preventScroll:true});
      const label=g.querySelector("text"), limit=c.size < 1 ? 260 : 166;
      if (label && label.getComputedTextLength()>limit) {
        label.setAttribute("textLength",String(limit)); label.setAttribute("lengthAdjust","spacingAndGlyphs");
      }
    }
  }
  /* The map has its own search field so opening it preserves the conversation. */
  let near = true;
  function look(close: boolean) {
    const map = $("map"), changed=near!==close;
    if (close && pick) { choose(null); mapMessage=""; }
    if (changed && !close) mapOpener=document.activeElement as Focusable | null;
    document.body.classList.toggle("exploring",!close && !data!.over);
    near = close;
    map.inert=near || !!data!.over;
    if (!near && !data!.over) { showMap(); placeSpots(); }
    showCampsite(near); map.classList.toggle("on", !near);
    drawLights();
    $("where").hidden = !!data!.over;
    if (!changed || data!.over) return;
    if (near) {
      if (searching) { invalidate(); ++mapRevision; setSearching(false); }
      clearDiscovery();
      // With a keyboard to hand, coming down from the map leaves the visitor ready to speak.
      const focus=mapOpener?.isConnected && mapOpener!==document.body && mapOpener.getClientRects().length ? mapOpener
        : matchMedia("(hover:hover)").matches ? $("text") : $("where");
      focus.focus({preventScroll:true});
      mapOpener=null;
    } else {
      if (selected) refresh();
      if (matchMedia("(hover:hover)").matches) $("query").focus({preventScroll:true});
    }
  }
  /* The fire that ends a forest burns on the painted map. */
  async function burn() {
    look(false); $("where").hidden = true;
    burning = true;
    $("keeper").inert = true;
    tell(""); $("job").textContent = "";
    await burnSheet();
    draw(shown());
    document.body.classList.add("ending");
    $("keeper").inert = false;
    burning = false;
  }
  /* Dark woods everywhere but the glades. */
  function woods(campsites: Placed[]) {
    const rows = Math.max(3,Math.ceil(campsites.length/2));
    // The sheet is 390 × 480 and fitted whole, so glades drawn in the same box land on their camps.
    const height=campsites.some(c=>c.size<1) ? 480 : rows*144+12;
    if (woods.count === campsites.length && woods.height === height) return;
    woods.count = campsites.length; woods.height = height;
    $("forest").setAttribute("viewBox", `0 0 390 ${height}`);
    const pines = Array.from({ length: (rows * 6 + 10) * 15 }, (_, i) => [(i % 15) * 30 - 18 + rand(i) * 22, Math.floor(i / 15) * 26 - 70 + rand(i + 999) * 18, i] as const)
      .filter(([x, y]) => !campsites.some(c => Math.hypot((x - X(c)) / 96, (y - 16 - Y(c)) / 64) < 1)).sort((a, b) => a[1] - b[1])
      .map(([x,y,i])=>{
        const shade=["#0b1825","#102934","#0c1d27","#153036"][Math.floor(rand(i+77)*4)];
        return `<g transform="translate(${x} ${y}) scale(${.85+rand(i+5)*.6})">
          <path fill="${shade}" d="M0-40L8-21 5-22 12-10 8-11 16 0Q0 4-16 0L-8-11-12-10-5-22-8-21Z"/>
          <path fill="#7cc2aa" opacity=".09" d="M0-40L8-21 5-22 12-10 8-11 16 0 5-4 1-17 4-16Z"/></g>`;
      }).join("");
    const flecks=many(rows*9,i=>`<circle cx="${rand(i+44)*390}" cy="${rand(i+900)*height}"
      r="${.45+rand(i+82)*.7}" fill="#d8ffae" opacity="${.15+rand(i+1)*.5}"/>`);
    $("woods").innerHTML=pines+`<ellipse cx="92" cy="50" rx="300" ry="230" fill="url(#pool)"/>`+flecks;
  }
  woods.count = -1; woods.height = 0;
  motionPreference.addEventListener("change",clearDiscovery);
  // Only an explicit lookup plays the discovery effect.
  function clearDiscovery() {
    $("glades").querySelector(".tracks")?.remove();
  }
  function revealPlace(place: Campsite) {
    clearDiscovery();
    if (document.hidden || near || data!.over) return;
    sound?.discover();
    if (motionPreference.matches) return;
    const marker=drawn[place.name]?.g.firstElementChild;
    if (!marker) return;
    // A winding stem and two thinner forks share points along each root.
    const strands=many(9,i=>{
      const angle=(i+rand(i+14)*.8)*Math.PI*2/9;
      const x=72*Math.cos(angle), y=39*Math.sin(angle);
      const tilt=angle*180/Math.PI, length=.65+rand(i+8)*.55;
      return `<g transform="translate(${x} ${y}) rotate(${tilt}) scale(${length} ${i%2 ? 1 : -1})">
        <path pathLength="1" d="M0 0C14 0 19 11 34 6S50-7 63-4Q74 0 88-8"/>
        <path pathLength="1" stroke-width=".75" d="M34 6Q40 9 45 20T68 29M45 20Q45 32 54 39M63-4Q67-17 80-22"/>
      </g>`;
    });
    marker.insertAdjacentHTML("afterbegin",`<g class="tracks" fill="none" stroke="#f8cb6e" stroke-width="1.2" stroke-linecap="round" aria-hidden="true">${strands}</g>`);
    const tracks=marker.firstElementChild!;
    tracks.addEventListener("animationend",()=>tracks.remove(),{once:true});
  }
  // Keep the name and flame together when the details or the viewport change height.
  function framePlace() {
    if (near || data?.over) return;
    const node=document.activeElement!.closest(".glade") || $("glades").querySelector(".selected");
    if (!node || node.classList.contains("spot")) return;
    const map=$("map"), frame=map.getBoundingClientRect();
    const top=node.querySelector(".chosen")!.getBoundingClientRect().top;
    const bottom=node.querySelector("text")!.getBoundingClientRect().bottom;
    if (top<frame.top || bottom>frame.bottom) map.scrollTop+=(top+bottom-frame.top-frame.bottom)/2;
  }
  // Search, the keyboard and a turn of the phone can all change the
  // available space without a window resize.
  new ResizeObserver(() => {
    placeSpots();
    drawLights();
    if (!stake.hidden) plant();
    framePlace();
  }).observe($("view"));
  function showMap() {
    const place=selectedPlace();
    for (const c of data!.campsites) {
      const node=drawn[c.name]?.g.firstElementChild;
      if (!node || node.classList.contains("selected")===(c.mark===selected)) continue;
      node.classList.toggle("selected",c.mark===selected);
      node.setAttribute("aria-pressed",String(c.mark===selected));
    }
    const canMove = conversation.canEnter;
    const paused = !canMove && place && place.name !== data!.you ? " Finish your words before moving here." : "";
    const line=mapMessage || (place ? `${/^[aeiou]/i.test(place.name) ? "An" : "A"} ${place.name}. ${reportFor(place)}${paused}`
      : selected || searching ? "Looking for the campsite…"
      : (mine() ? "You are here."
        : "Enter the full name of a campsite to find it."));
    const result=$("result");
    const headingText=place ? place.title+" " : "";
    if (result.textContent!==headingText+line) {
      result.textContent=line;
      if (place) {
        const title=document.createElement("strong");
        title.textContent=headingText; result.prepend(title);
      }
    }
    // Reading is always free. Moving to a place is an explicit choice, and a
    // draft or a preview makes the map a read-only detour until it is closed.
    // With nothing else chosen, the way in is to the visitor's own campsite.
    const home = !missing && (!place || place.name === data!.you) ? mine() : undefined;
    // Going back to your own campsite moves nowhere, so an open draft waits there for you.
    $("visit").hidden = home ? conversation.busy : !canMove || !(place || missing);
    $("visit").textContent = home ? "Enter " + home.title : place ? "Enter " + place.title : "Start a new campsite";
    $("borrow").textContent = mine()?.title ? "Preview at " + mine()!.title : "Preview here";
    const memory=place && data!.memory?.mark===selected ? data!.memory : null;
    const canBorrow=!!(memory && data!.you && conversation.idle && place!.name!==data!.you);
    if (!canBorrow && document.activeElement===$("borrow")) $("mapNotes").focus({preventScroll:true});
    $("borrow").hidden=!canBorrow;
    $("memory").hidden=!memory;
    if (!memory) return;
    const key=JSON.stringify(memory);
    if ($("memory").dataset.entry===key) return;
    $("memory").dataset.entry=key;
    $("memoryArt").innerHTML=memory.sprig ? sprig(memory.sprig) : "";
    $("memoryWords").textContent=`“${memory.words}”`;
    $("memoryUse").textContent=memory.change;
  }
  $("visit").onclick=()=>{
    if ($("visit").hidden || searching || burning) return;
    const place = selectedPlace();
    if (!missing && mine() && (!place || place.name === data!.you)) return look(true);
    const title = place?.title || missing;
    if (title && conversation.canEnter) enter(title);
  };
  $("borrow").onclick=()=>{
    if ($("borrow").hidden || searching || !selected || data!.memory?.mark!==selected) return;
    return preview(data!.memory!.words);
  };
  function setSearching(busy: boolean) {
    searching=busy;
    $("search").setAttribute("aria-busy",String(busy));
    $("query").readOnly=busy;
  }
  async function findPlace(title?: string) {
    if (!title || searching || conversation.busy || burning || data!.over) return;
    const previous=selected, revision=++mapRevision;
    clearResult(); choose(null);
    if (near) look(false);
    setSearching(true);
    $("query").value=title;
    render();
    try {
      const result=await refresh(title);
      if (revision!==mapRevision || data!.over) return;
      const place=result?.campsites.find(c=>c.name===result.match);
      selected=place?.mark || null;
      missing=!place && result ? title : "";
      mapMessage=place ? "" : result ? "Nobody has taken that path yet. It’s yours if you want it." : "I couldn’t reach the forest. Try again.";
      $("mapNotes").scrollTop=0;
      render();
      if (place) {
        $("query").value="";
        $("query").blur();
        drawn[place.name]?.g.firstElementChild?.focus({preventScroll:true});
        framePlace();
        if (previous!==place.mark && place.name!==data!.you) revealPlace(place);
      }
    } finally {
      if (revision===mapRevision) {
        setSearching(false);
        if (!selected && !near && !data!.over) { $("query").focus(); $("query").select(); }
      }
    }
  }
  $("query").oninput=()=>{
    // A chosen spot keeps its prompt while its name is typed.
    if (!pick && (missing || selected || mapMessage)) {
      clearResult();
      render();
    }
  };
  $("search").onsubmit=e=>{
    e.preventDefault();
    const title=$("query").value.trim();
    if (pick && title) {
      if (conversation.canEnter) return enter(title);
      return;
    }
    findPlace(title);
  };
  $("view").addEventListener("click",e=>{
    if (!near || !data || data.you || data.over || conversation.busy || conversation.prompt.mode!=="enter" || !charted()) return;
    const [x,y]=sheetAt(e.clientX,e.clientY), spot=[Math.round(x-PITH_AT[0]), Math.round(y-PITH_AT[1])] as const;
    if (!within(spot)) return;
    choose(spot);
    staked=[x,y];
    plant();
    stake.hidden=false;
    burst(e.clientX,e.clientY,"ember");
    $("text").focus();
  });
  // The stake is held in the sheet's units, so it stays on its spot when the page resizes, as it does when a keyboard opens.
  let staked: readonly [number, number] = [0,0];
  function plant() {
    const [left,top]=viewAt(staked);
    stake.style.left=`${left}px`; stake.style.top=`${top}px`;
  }
  // Anywhere in the forest that is not already a campsite can become one.
  $("forest").onclick=e=>{
    if ((e.target as Element).closest(".glade") || burning || data!.over || searching || !conversation.canEnter || woods.height!==480) return;
    const [x,y]=sheetAt(e.clientX,e.clientY);
    const spot=[Math.round(x-PITH_AT[0]), Math.round(y-PITH_AT[1])] as const;
    if (!within(spot)) return;
    clearResult();
    choose(spot);
    $("query").value="";
    mapMessage="Make camp here. Give it a new name.";
    burst(e.clientX,e.clientY,"ember");
    render();
    $("query").focus();
  };
  function visitSpot(c: Campsite) {
    if (c.name===data!.you) return look(true);
    if (c.mark===selected) ($("visit").hidden ? $("mapNotes") : $("visit")).focus();
  }
  $("glades").onclick=e=>{
    if (burning || data!.over || searching) return;
    const target=e.target as Element, g=target.closest<SVGGElement>(".glade");
    if (!g) return;
    const pointed=e.detail>0 && !target.closest("text") ? nearestSpot(distanceFrom(e)) : undefined;
    const c=pointed ?? data!.campsites.find(c=>c.name===g.dataset.name);
    if (c) visitSpot(c);
  };
  $("where").onclick=()=>{ if (!conversation.busy && !burning) look(!near); };
  $("glades").onkeydown=e=>{
    if (e.key==="Enter" || e.key===" ") { e.preventDefault(); e.target!.dispatchEvent(new MouseEvent("click",{bubbles:true})); return; }
    const offset={ArrowLeft:-1,ArrowRight:1,ArrowUp:-2,ArrowDown:2}[e.key];
    if (!offset) return;
    e.preventDefault();
    const nodes=shown().map(c=>drawn[c.name]!.g.firstElementChild);
    nodes[nodes.indexOf(e.target as SVGGElement | null)+offset]?.focus();
  };
  document.addEventListener("keydown",e=>{
    if (e.key==="Escape" && !near && !burning && !data!.over && !document.querySelector("dialog[open]")) {
      e.preventDefault(); look(true);
    }
  });

  function query(find: string) {
    if (burning || (searching && !find)) return null;
    // Keep the last result available across a draft detour, until another lookup.
    return {focus:near ? null : selected, find};
  }

  function render() {
    draw(shown());
    drawLights();
    if (!near && !data!.over) { showMap(); placeSpots(); }
  }

  return {look, findPlace, burn, render, query, selectedPlace, resetLookup,
    get near() { return near; },
    get pick() { return pick; },
    dropPick() { choose(null); },
    get burning() { return burning; }
  };
}
