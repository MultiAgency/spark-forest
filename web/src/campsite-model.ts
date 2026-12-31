import type { Campsite, Demonstration, Forest, Mark, Plot, Sprig } from "./contract.ts";
import type { Drawing, Prompt } from "./conversation.ts";
import COLOURS from "../../colours.json" with { type: "json" };

export type Point = readonly [x: number, y: number];
// These read a campsite as the keeper sent it or as it is drawn.
type Stock = { readonly things: readonly string[]; readonly logs?: number | undefined };
type Fed = { readonly fed?: number | undefined; readonly mark?: Mark | undefined };
type Hearth = Pick<Model, "fire" | "things">;

// A renderable place contains no drafts, commands, player credentials or engine objects.
// Fire stages and discoveries have already been decided by the server.
export type Model = {
  readonly name: string; readonly terrain: Campsite["terrain"]; readonly title: string | undefined; readonly mark: Mark | undefined;
  readonly look: string | undefined; readonly things: readonly string[];
  readonly fire: Campsite["fire"] | ""; readonly lit: boolean; readonly doused: boolean; readonly fed: number; readonly logs: number;
  readonly tended: number; readonly lichen: string; readonly threads: string;
  // laid: kindling waits for a spark. urgency: 0 to 1 while an unfed fire's sparks head for the trees, else null.
  readonly laid: boolean; readonly urgency: number | null;
  // The colour the sky answers in, while it lasts, after a spell is spoken at a third campsite.
  readonly aurora: string | undefined; readonly distant: number;
};

export const hasFlames = (c: { readonly lit: boolean; readonly fire: Model["fire"] | null }) => c.lit && c.fire !== "embers";
export const logCount = (c: Stock) => c.logs ?? 0;
export const freshFire = (c: Fed, was: Fed) => (c.fed ?? 0) > (was.fed || 0) && was.mark === c.mark;

// The spirit imagines its own magic, the lichen, before it happens. The sky is never imagined: it only answers.
// Nothing made is imagined: a fire is only ever real.
// A review is pictured whole or not at all.
export const pictured = (demo: Demonstration | undefined) => demo && !demo.things?.length ? demo : undefined;

export function campsiteModel(data: Forest, prompt?: Prompt | Drawing): Model | null {
  const home = data.campsites.find(c => c.name === data.you);
  const c: Campsite | Plot | undefined = home ?? data.free?.[0];
  if (!c) return null;
  // Apply only the reviewed visual fields to a new drawing on each live snapshot.
  const demo = home && home.mark && !data.over && prompt?.mode === "confirm" &&
    prompt.question?.mark === home.mark ? pictured(prompt.demonstration) : null;
  const place: Partial<Campsite> = c;
  // A review imagines the spirit's color and never makes it: the spirit tries it on its threads alone.
  const lichen = place.lichen ?? "green";
  const distant = c.terrain === "ridge"
    ? data.campsites.filter(other => other.name !== c.name && other.lit).length : 0;
  return {
    name:c.name, terrain:c.terrain, title:place.title, mark:place.mark, look:place.look,
    things:[...c.things], fire:place.fire || "", lit:!!place.lit, doused:!!place.doused, fed:place.fed || 0,
    logs:logCount(c), tended:place.tended || 0, lichen, threads:demo?.lichen ?? lichen,
    aurora:place.aurora, laid:!!place.laid, urgency:place.sparks ? place.urgency ?? 0 : null,
    distant:Math.min(9, distant)
  };
}

// A new lesson elsewhere can change the threads without changing anything at home.
export type Memory = { readonly lessons: number; readonly rings: number; readonly composed: boolean };
export function memoryModel(data: Forest): Memory {
  return {lessons:data.phrases?.length || 0, rings:data.rings || 0,
    composed:data.last?.status === "merged" && !!data.last.composed};
}

// Until a fire is lit the spirit is only lichen: pale patches on the bark and stone around the campsite, flat crusts,
// ruffled rosettes and old man's beard hanging from the boughs, wherever the painting has trees or rock to hold them.
// At the spark they gather into one rosette where it was hiding, and it comes down to the fire.
export type Patch = readonly [x: number, y: number, kind: "crust" | "rosette" | "beard", size: number];
type Lichens = { readonly patches: readonly Patch[]; readonly gather: Point };
const RIGHT: readonly Patch[] = [[377,250,"rosette",1.2],[336,262,"crust",.9],[375,188,"crust",1],[354,72,"beard",1]];
const FRAMED: Lichens = {patches:[[13,292,"crust",1],[15,236,"rosette",1.1],[57,286,"crust",.8],[36,100,"beard",1],...RIGHT], gather:[336,262]};
const LICHENS: Readonly<Record<string, Lichens>> = {
  pines:FRAMED, river:FRAMED, birch:FRAMED,
  // Old boards hold lichen as well as bark does.
  barn:{patches:[[40,300,"crust",1],[140,286,"rosette",1],[100,322,"crust",.8],...RIGHT], gather:[336,262]},
  ridge:{patches:[[30,290,"crust",1],[62,262,"rosette",1],[96,302,"crust",.8],[322,276,"rosette",1.1],[352,298,"crust",.9],[378,270,"crust",1]], gather:[322,276]},
  // Out in the grass only the far treeline has bark.
  meadow:{patches:[[40,318,"crust",.7],[118,322,"crust",.6],[262,320,"crust",.6],[346,314,"rosette",.8]], gather:[346,314]},
};
// The vector drawing has its own trees, so where they stand elsewhere its lichen does too.
const OUTLINED: Readonly<Record<string, Lichens>> = {
  pines:{patches:[[28,296,"crust",1],[38,238,"rosette",1.1],[26,176,"crust",.8],[62,42,"beard",1],
    [356,252,"rosette",1.2],[344,282,"crust",.9],[360,190,"crust",1],[328,42,"beard",1]], gather:[344,268]},
  birch:{patches:[[26,290,"crust",1],[24,232,"rosette",1.1],[74,280,"crust",.8],[62,42,"beard",1],
    [368,250,"rosette",1.2],[322,266,"crust",.9],[366,186,"crust",1],[328,42,"beard",1]], gather:[322,266]},
  river:LICHENS.meadow!,
  barn:{patches:[[40,300,"crust",1],[140,286,"rosette",1],[100,322,"crust",.8],[60,250,"crust",.8]], gather:[140,286]},
};
// How the painting stands on this page. See camera.ts.
export type Stand = { readonly half: number; readonly tuck: number; readonly lean: number };
const UPRIGHT: Stand = {half:195, tuck:0, lean:0};
// Lichen goes where its bark goes: the framing trees keep to the page's edges, the barn and the rocks lean partway
// after them, and the far treeline stays.
export function lichens(terrain: string, vector = false, {tuck, lean} = UPRIGHT): Lichens {
  if (vector) return OUTLINED[terrain] ?? LICHENS[terrain] ?? FRAMED;
  const {patches, gather} = LICHENS[terrain] ?? FRAMED;
  const moved = (x: number) => x+Math.sign(x-195)*(terrain === "meadow" ? 0 : terrain === "ridge" || (terrain === "barn" && x < 195) ? lean : tuck);
  return {patches:patches.map(([x, y, kind, size]) => [moved(x), y, kind, size] as const), gather:[moved(gather[0]), gather[1]]};
}
// Moonlight on lichen: the spirit's own colour, paler and greyer. Real lichen catches the moon; it never glows.
export const moonlit = (color: string) => shade(hue(color), .04, -.04);
// The older, greyer heart of a patch, and the shadow under its lobes.
export const lichenShadow = (color: string) => shade(hue(color), -.16, -.3);

export function spiritHome(c: Hearth, attentive=false): Point {
  return attentive ? [265,297] : c.fire === "cold" ? [258,411] : c.fire === "embers" ? [252,368] : [247,304];
}

// One path and impact clock for both renderers. The spirit goes to the edge of the trees for a log, and holds it from there.
const EDGE: Point = [334,300];  // among the trees, where dry wood falls
export function carryPose(was: Hearth, c: Hearth, progress: number) {
  const route: readonly (readonly [at: number, x: number, y: number])[] =
    [[0,...spiritHome(was)], [.34,...EDGE], [.6,268,326], [.79,204,352], [1,...spiritHome(c)]];
  const i = route.findIndex(([at], i) => i && progress <= at);
  const [a, ax, ay] = route[i-1]!, [b, bx, by] = route[i]!;
  const u = (progress-a)/(b-a);
  const spirit: Point = [ax+(bx-ax)*u, ay+(by-ay)*u];
  const log: Point = i === 4 ? [ax+(195-ax)*u,ay+(390-ay)*u] : spirit;
  return {spirit, log, held:i > 1, tilt:i === 4 ? .21*u : 0};
}

// An unfed fire's way out, from its first embers to its escape. At first everything stays within the stones: hot coals,
// smoke, and sparks that die just past the ring. Then the grass smoulders outward from the stones, and last come
// flames, small at the stones and closing on the trees. Both renderers draw from these.
export type Creep = { readonly x: number; readonly y: number; readonly heat: number; readonly flame: number };
export const CREEP_STEPS = 16;
const within = (u: number, from: number, to: number) => Math.max(0, Math.min(1, (u-from)/(to-from)));
const SMOULDERS = .25, BURNS = .5, ARRIVES = .9;
// How far the sparks carry, as a share of the way to the trees, and how brightly the flames light the forest's edge.
export const carried = (urgency: number) => .45 + .55*within(urgency, 0, ARRIVES);
export const edgeGlow = (urgency: number) => within(urgency, BURNS, ARRIVES);
export function creep(urgency: number | null, terrain?: Model["terrain"]): readonly Creep[] {
  if (urgency === null || urgency < SMOULDERS) return [];
  // The river lies low on the left. There the fire keeps to the bank, clear of the water.
  const climb = terrain === "river" ? 10 : 34, burning = urgency >= BURNS, flames = within(urgency, BURNS, ARRIVES);
  // The two sides burn unevenly: one runs a little ahead, and the grass behind each front catches in its own places.
  return ([[-1,0,[2,3,7]], [1,1,[3,5,6]]] as const).flatMap(([side,lag,caught]) => {
    const front = Math.round(within(urgency, SMOULDERS, ARRIVES)*(CREEP_STEPS-2))-lag, lead = Math.round(flames*front);
    return Array.from({length:Math.max(0,front)+1}, (_,i) => {
      const u = i/(CREEP_STEPS-1), behind = lead-i, uneven = rand(i*3+side+11);
      // The smoulder is hottest at its leading edge. The flames set out later and catch it up only at the trees.
      const flame = !burning ? 0 : behind === 0 ? .35+.45*flames+.5*urgency*flames
        : (caught as readonly number[]).includes(behind) ? (.35+.4*urgency)*(.6+.8*uneven) : 0;
      return {x:195+side*(66+u*112)+3*(uneven-.5), y:404-(side<0 ? climb : 27)*u+3.5*Math.sin(i*1.7+side*2),
        heat:Math.max(.35,1-(front-i)*.09), flame};
    });
  });
}

export const rand = (n: number) => (Math.sin(n * 127.1) * 43758.5453) % 1 / 2 + .5;

// The lichen takes any colour with a name. The server reads the same table.
const HUES: Readonly<Record<string, string>> = COLOURS;
export const hue = (color: string) => HUES[color] ?? HUES.green!;

// The spirit unfurled into the sky: ribbons of light that set out from above its place at the fire and open to either
// side, their rays fanning out from it as its filaments do. Each ray runs from the ribbon's ruffled hem to its tip, and
// a ribbon turns back on itself in folds. `open` is how far it has unfurled, 0 to 1. Drawn in the space of the painted
// landscape, behind everything that stands there.
export type Ray = readonly [x: number, y: number, tipX: number, tipY: number];
export const RAYS = 72;
export const RIBBONS = [
  {from:[318,66], to:[70,26], fold:30, turns:11, wave:8, tall:96, glow:.55, late:.25},
  {from:[246,186], to:[412,66], fold:23, turns:13, wave:8, tall:158, glow:.9, late:.1},
  {from:[250,192], to:[-4,74], fold:34, turns:14, wave:11, tall:176, glow:1, late:0},
] as const;
export function unfurled(t: number, open: number): readonly (readonly Ray[])[] {
  const [sx, sy] = spiritHome({fire:"burning", things:[]});
  return RIBBONS.map(({from, to, fold, turns, wave, tall, late}, n) => {
    const grown = within(open, late, 1), spread = .12+.88*grown*(2-grown);
    return Array.from({length:RAYS}, (_, i) => {
      const s = i/(RAYS-1), along = s*spread;
      const x = from[0]+(to[0]-from[0])*along+fold*(Math.sin(s*turns+n*2+t*.23)+.3*Math.sin(s*turns*2.4+n-t*.31))*Math.min(1, s*4)*spread;
      const y = from[1]+(to[1]-from[1])*along**.62+wave*Math.sin(s*turns*.62+n+t*.31);
      // It opens from the spirit outward, each ray climbing as the ribbon reaches it, and thins away at its far end.
      const lit = within(grown*1.5-s, 0, .5), rise = tall*lit*(.74+.18*Math.sin(s*9+n*3+t*.4)+.08*Math.sin(s*31-t*.7))*Math.min(1, s*6+.3)*Math.min(1, (1-s)*3.5);
      const dx = x-sx, dy = y-sy, far = Math.hypot(dx, dy);
      return [x, y, x+dx/far*rise*.62, y+dy/far*rise] as const;
    });
  });
}
// The air alight around a ribbon. It follows the ribbon's course and not its folds, so its edges stay soft, and none of
// it is alight where the ribbon has yet to open.
export function aglow(line: readonly Ray[]): readonly Ray[] {
  return line.map((_, i) => {
    const near = [-16, -8, 0, 8, 16].map(step => line[Math.max(0, Math.min(RAYS-1, i+step))]!);
    const mean = (k: 0 | 1 | 2 | 3) => near.reduce((sum, ray) => sum+ray[k], 0)/near.length;
    const full = Math.min(1, (mean(1)-mean(3))/60);
    return [mean(0), mean(1)+22*full, mean(2), mean(3)-8*full] as const;
  });
}
// The spirit unfurls for whoever is at the campsite when the sky answers, and folds away for whoever is there when the
// answer ends. Anyone who arrives finds the sky as it is, and so does anyone who asked for stillness. `at` is when it
// began to change, or null if it was found so, and `from` how far open it was then.
export type Sky = { readonly color: string; readonly lit: boolean; readonly at: number | null; readonly from: number };
const UNFURL = 5200, FOLD = 1800;
export function unfurling(sky: Sky | null | undefined, now: number, reduced: boolean) {
  if (!sky) return 0;
  if (reduced || sky.at === null) return sky.lit ? 1 : 0;
  return sky.lit ? Math.min(1, sky.from+(now-sky.at)/UNFURL) : Math.max(0, sky.from-(now-sky.at)/FOLD);
}
// The spirit flares as it lets go: brightest when the sky is a quarter open, and spent by the time it is half open.
export const surge = (sky: Sky | null | undefined, open: number) => sky?.lit && sky.at !== null ? Math.sin(Math.PI*Math.min(1, open/.5)) : 0;
export function skyAfter(before: Sky | null | undefined, color: string | undefined, here: boolean, now: number, reduced: boolean): Sky | null {
  const open = unfurling(before, now, reduced);
  if (color) return before?.lit && before.color === color && here ? before
    : {color, lit:true, at:here ? now : null, from:here && before?.color === color ? open : 0};
  return !here || reduced || !before || open <= 0 ? null : before.lit ? {color:before.color, lit:false, at:now, from:open} : before;
}
// Its colour as light, from the tips down to the hem, and the light the spirit streams with below, which is also the
// colour of its ribbon on the forest map. It is the spell's own
// colour, so rust is not orange. A colour too dark to shine hangs as dark folds between pale tips and a moonlit hem.
export function sheerInks(color: string) {
  const parts = [1, 3, 5].map(i => parseInt(hue(color).slice(i, i + 2), 16)), high = Math.max(...parts), low = Math.min(...parts);
  // Greys stay grey: a colour is only made more vivid as far as it has a hue to begin with.
  const vivid = within(high-low, 20, 90)*.12, dark = (high+low)/510 < .3;
  const wash = (light: number, turn=0) => shade(hue(color), light, vivid, turn);
  // The tips drift toward the neighbouring hue, as an aurora's do.
  const [, body, fold, hem] = (dark ? [.34, .02+vivid*1.3, vivid, .56-vivid] : [-.04, 0, .06, .26]).map(light => wash(light)) as [string, string, string, string];
  const tip = wash(dark ? .34 : -.04, dark ? 0 : vivid*-350);
  return {tip, body, fold, hem, stream:dark ? hem : fold, gleam:dark ? .3 : 1};
}

// One colour in a lighter or darker wash, keeping its hue unless turned some degrees around the wheel.
function shade(hex: string, light: number, sat = 0, turn = 0) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255) as [number, number, number];
  const max = Math.max(r, g, b), min = Math.min(r, g, b), l = (max + min) / 2, d = max - min;
  const s = d ? d / (1 - Math.abs(2 * l - 1)) : 0;
  const h = (!d ? 0 : max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4+turn/60+6)%6;
  const L = Math.min(.96, Math.max(.06, l + light)), S = Math.min(1, Math.max(0, s + sat));
  // As hex: both renderers read it.
  const c = (1 - Math.abs(2 * L - 1)) * S, x = c * (1 - Math.abs(h % 2 - 1)), m = L - c / 2;
  const [R, G, B] = h < 1 ? [c, x, 0] : h < 2 ? [x, c, 0] : h < 3 ? [0, c, x] : h < 4 ? [0, x, c] : h < 5 ? [x, 0, c] : [c, 0, x];
  return "#" + [R, G, B].map(v => Math.round((v + m) * 255).toString(16).padStart(2, "0")).join("");
}

export const filament = (color: string) => color === "silver" ? "#d6edff" : color === "copper" ? "#f6b596" : color === "gold" ? "#f7e6a3"
  : color === "green" || !HUES[color] ? "#b6dec0" : shade(hue(color), .18);

const SPOT: Readonly<Record<string, Point>> = { "fire pit": [195, 412] };  // where the spirit's magic shows

// A spell's blossom, the same on its Chronicle plate and where it lands.
// Relatives share the leaf; the petals belong to the expression.
export function blossom([stem, flower]: Sprig) {
  return {leaf:["#88bda1","#9bbcd1","#b8ca81","#6bbdb8"][stem % 4]!,
    petal:["#ffb393","#bee7fa","#d3b3ff","#f4d081","#efacab"][flower % 5]!,
    petals:5+(flower>>>5)%5, radius:10+(flower>>>10)%5, turn:flower%57};
}
export const petalPath = (radius: number) => `M0 1Q-8 -8 0 -${radius}Q8 -8 0 1`;

// What a change just did here: the things it made, and the lichen if it took a new colour. Entering a place does nothing.
type Seen = Pick<Model, "mark" | "things" | "lichen">;
export const changed = (c: Seen, was: Seen | null | undefined) => !was || was.mark !== c.mark ? [] :
  [...c.things.filter(t => SPOT[t] && !was.things.includes(t)), ...c.lichen !== was.lichen ? ["lichen"] : []];
// The lichen is the spirit itself, so magic worked on it shows wherever the spirit is.
const spot = (thing: string, spirit: Point) => thing === "lichen" ? spirit : SPOT[thing]!;

// A spell that built something arrives in its own colors. Other changes keep the renderer's green.
export function glints(c: Seen, was: Seen | null | undefined, spell: Sprig | null | undefined, spirit: Point) {
  const colors = spell && blossom(spell);
  return changed(c, was).flatMap(t => Array.from({length:10}, (_,i) =>
    [spot(t,spirit)[0]+rand(i)*90-45, spot(t,spirit)[1]+rand(i+9)*50-30, 1.5+rand(i+3)*2, i*.07,
      colors && (i%3 === 2 ? colors.leaf : colors.petal)] as const));
}

// An opening names a spell and the things it is responsible for: what a cast
// just made, or what a returning visitor finds. Its blossom opens just above
// each. The hearth's opens in front of the flames.
const BLOOM: Readonly<Record<string, Point>> = { "fire pit": [195, 446] };
export type Opening = { readonly spell: Sprig; readonly things: readonly string[] };
// Where a spell's blossom opens over what it changed: over the lichen, just above the rosette's crown, where the
// rosette does not hide it. A renderer that carries the blossom on the spirit itself gives no spirit.
export const CROWN = -30;
export const blooms = (c: Pick<Model, "things">, opening: Opening | null | undefined, spirit: Point | null): readonly Point[] => !opening ? [] :
  opening.things.flatMap(t => t === "lichen" ? spirit ? [[spirit[0], spirit[1]+CROWN] as const] : []
    : SPOT[t] && c.things.includes(t) ? [BLOOM[t] || [SPOT[t]![0], SPOT[t]![1]-22]] : []);

// The palette can change without replacing the individual spirit.
export function rosette(name: string, color: string) {
  const seed = Array.from(name).reduce((n,ch) => (n*31 + ch.codePointAt(0)!) >>> 0, 0) % 65521;
  const palette = color === "silver"
    ? [["#698bb2","#bed7e6","#7095a5","#94adc9"],["#e4f4ff","#bdc9ff","#fffdfa","#c8f1fa"]]
    : color === "copper"
    ? [["#9d4948","#d37358","#934431","#b97063"],["#ef8e64","#dd6d51","#ffd7aa","#efab94"]]
    : color === "gold"
    ? [["#a9782b","#dcb450","#96692a","#c79a45"],["#ffe08a","#f2c458","#fff2c2","#ecd27c"]]
    : color === "green" || !HUES[color]
    ? [["#579c8b","#92b599","#397a75","#73aa89"],["#c6d68b","#91bb76","#d6e4ab","#86c7a5"]]
    : [[-.16,.02,-.24,-.06].map(l => shade(hue(color), l)), [.08,-.02,.18,.12].map(l => shade(hue(color), l, -.08))];
  const whorl = (count: number, size: number, offset: number, colors: readonly string[]) => Array.from({length:count}, (_,i) => {
    const k = seed+offset+i;
    return {angle:(i+rand(k)*.34)*360/count, width:size, length:size*(.76+rand(k+28)*.38),
      color:colors[i%colors.length]!};
  });
  return {seed, lobes:[...whorl(11,1,0,palette[0]!), ...whorl(8,.72,40,palette[1]!)]};
}

// A woven spell carries the first two notes of its ancestor, just as it carries its stem.
export function spellNotes([stem, flower]: Sprig) {
  const scale = [392, 440, 523.25, 587.33, 659.25, 784, 880, 1046.5];
  const start = stem % 4;
  const answer = (flower >>> 8) % 4 + 2;
  return [scale[start]!, scale[start + 1 + (stem >>> 5) % 3]!,
          scale[answer + 1 + (flower >>> 16) % 2]!, scale[answer]!];
}
