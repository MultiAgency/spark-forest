// The forest's map: woodland seen from straight above at night, as the spirit remembers it. The woods have no edge and
// run on past the sheet over the whole page. The rings lie inside them, the way they lie inside a trunk: every forest
// that stood is a band of canopy, as wide as it lasted, and the bare seam closing a band is the fire that ended it:
// charred ground, a few snags, young growth coming in along its inner side. The oldest bands, at the centre, are the
// tallest, thickest and coolest. The outer band, the youngest and greenest, is the forest standing now. Nothing glows
// except the fires people are keeping in it, and the lichen at the centre where the first spark fell.
// Painted once per change in the game's own medium: washes on paper, no image assets.
import { $ } from "./dom.ts";
import { showChart } from "./campsite.ts";
import type { Forest } from "./contract.ts";
import { sheerInks } from "./campsite-model.ts";
import { bleed, blend, blooms, drift, ink, MOON, NIGHT, OPEN, outlying, rand, SPACING, stand, stature, tooth, tree, WIND, type Spot, type Standing, type Tone } from "./woods.ts";

// What a renderer needs to show the map: the sheet in parts for one that lays the trees down itself, or `plain` to
// have it whole as a picture in #rings; its fires and how each burns; its heart, where the first spark fell; how far
// out each ring closes, the standing forest's last; and the campsite this visitor has come to. A forest that has fallen to fire
// gives the way the fire went round it, from where it began, and is told when it has been shown burnt. Where the sky
// is answering a spell spoken at three campsites, one aurora runs over all of them in the spell's colour. Nothing is
// painted until one or the other is asked for.
// A fire as the forest shows it to everyone: where it is, how it burns, and how near it is to getting loose.
// "unknown" is a fire the server says is lit without saying how it burns: an older server, or a withdrawn word. It is
// drawn as fires always were and is never called safe.
export type Stage = "kindling" | "blazing" | "burning" | "embers" | "unknown";
// `room` is how much of its light a fire keeps, from 0 to 1, where other fires in sight stand close to it.
export type Hearth = { readonly at: Spot; readonly stage: Stage; readonly urgency: number | null; readonly room: number };
// How closely the forest is framed: the whole sheet at 1, and nearer the heart of a young forest above it. Whatever
// is drawn over the sheet reads this, and hears here when it changes.
let zoom = 1, framedFor = -1, homed = false;
export const framing = () => ({zoom, centre:[W / 2, PITH_AT[1] - (PITH_AT[1] - H / 2) / zoom] as const});
export const reframed = new EventTarget();
// An unfed fire is in danger from the moment its urgency is not null, here as at its campsite: sparks drift past its
// stones and the ground round them smoulders. Later it reaches the crowns, and then it is close to getting loose.
export const REACHING = .25, LOOSE = .7;
// How far from a fire its danger has come, on the sheet.
export const frontOf = (urgency: number) => urgency < REACHING ? 5 + urgency / REACHING * 5 : 10 + (urgency - REACHING) / (1 - REACHING) * 15;
const stageOf = (forest: Forest, i: number): Stage | null => {
  if (forest.over || !forest.glades[i]) return null;
  const stage = forest.stages?.[i];
  if (stage && stage !== "[withdrawn]") return stage;
  // Only embers come near the trees, so a fire in danger is known for one even where the word for it is withheld.
  return (forest.urgencies?.[i] ?? null) === null ? "unknown" : "embers";
};
// The lichen over the first spark's hollow: [x, y, radius] of each tuft in a small ring.
const lichen = ([x, y]: Spot) => Array.from({length:9}, (_, n) => {
  const angle = n / 9 * Math.PI * 2 + .4, far = 3.1 + rand(n * 3.7) * 1.3;
  return [x + Math.cos(angle) * far, y + Math.sin(angle) * far * .9, 1.5 + rand(n * 1.9) * .9] as const;
});
// How far a fire's light reaches over the crowns round it, and how strongly.
const LIGHT: Record<Stage, readonly [number, number]> = {kindling:[9, .34], blazing:[30, .82], burning:[19, .5], embers:[6, .08], unknown:[17, .42]};
// Where fires in sight stand close, each keeps a smaller pool, so that two never read as one. Only what is shown counts.
const roomFor = (at: Spot, others: readonly Spot[]) => {
  const near = Math.min(Infinity, ...others.filter(other => other !== at).map(other => Math.hypot(other[0] - at[0], other[1] - at[1])));
  return Math.max(.3, Math.min(1, near / 34));
};
export const ALARM: Tone = [255, 104, 36];
export type Sheet = { readonly parts: () => Parts; readonly plain: () => void; readonly heart: Spot;
  readonly hearths: readonly Hearth[];
  readonly hushed: readonly Spot[]; readonly skies: readonly (readonly [number, number, string])[];
  readonly rings: readonly number[]; readonly here?: Spot | undefined;
  readonly gone?: { readonly round: readonly Spot[]; readonly done: () => void } | undefined };
const W = 390, H = 480, DENSITY = 3, PITH = 5, REACH = 122;
// From the oldest forest to the one standing, and the woods beyond it.
const ELDER: Tone = [60, 104, 128], YOUNG: Tone = [116, 164, 104];
export const BEYOND: Tone = [84, 128, 104];
// Woods a fire has run through: scorched brown, and dimmer under the moon.
const SCORCHED: Tone = [92, 58, 38];
export const sear = (tone: Tone, lift: number, by = 1) => ({tone:blend(tone, SCORCHED, by * .85), lift:lift * (1 - by * .5)});
const MIST: Tone = [196, 214, 226], CHAR: Tone = [20, 15, 16];

// Every ring shares one terrain, turning a little as it widens, so rings nest and never cross.
// Past the sheet the turning stops and the ground rolls more broadly, still without two lines meeting.
const lay = (angle: number, radius: number) => {
  const turn = Math.min(radius, 260), open = Math.max(0, Math.min(1, (radius - 170) / 300));
  return radius * (1 + .1 * Math.sin(2 * angle + .6 + turn * .004)
    + .07 * Math.sin(3 * angle + 2.1 - turn * .006) + .035 * Math.sin(5 * angle + 4.4 + turn * .008)
    + .016 * Math.sin(11 * angle + 1.3) + .011 * Math.sin(19 * angle + 5.2)
    + open * (.05 * Math.sin(4 * angle + radius * .004) + .04 * Math.sin(7 * angle + 1 - radius * .005)));
};
// A contour, as an offset from the pith in the sheet's units. The page beyond the sheet carries the same lines on.
export const contour = (angle: number, radius: number): Spot =>
  [Math.cos(angle) * lay(angle, radius), Math.sin(angle) * lay(angle, radius)];
export const PITH_AT = [195, 250] as const;
const point = (angle: number, radius: number): Spot =>
  [PITH_AT[0] + Math.cos(angle) * lay(angle, radius), PITH_AT[1] + Math.sin(angle) * lay(angle, radius)];
// Which ring a place lies on: the radius whose contour passes through it.
const ringOf = (dx: number, dy: number) => {
  const angle = Math.atan2(dy, dx), far = Math.hypot(dx, dy);
  let low = 0, high = far * 1.5;
  for (let n = 0; n < 14; n++) { const mid = (low + high) / 2; if (lay(angle, mid) < far) low = mid; else high = mid; }
  return low;
};
// How far a place lies down in a hollow, from 0 to 1: where the contours draw in toward the pith. Mist pools there.
const hollow = (dx: number, dy: number) => {
  const far = Math.hypot(dx, dy);
  return far < 1 ? 0 : Math.max(0, Math.min(1, (1 - far / ringOf(dx, dy)) / .1));
};
// Mist over the ground: a pale wash wherever it lies in a hollow, thicker in some than others.
export function mist(g: CanvasRenderingContext2D, x: number, y: number, unit: number, reachX: number, reachY: number, strength: number) {
  const step = 17;
  for (let j = -Math.ceil(reachY / step); j <= reachY / step; j++) for (let i = -Math.ceil(reachX / step); i <= reachX / step; i++) {
    const seed = i * 41.7 + j * 113.3, dx = (i + rand(seed) - .5) * step, dy = (j + rand(seed + .4) - .5) * step;
    const lies = hollow(dx, dy) * drift(dx, dy, 8.1) * 1.7 - .3;
    if (lies <= 0) continue;
    const cx = x + dx * unit, cy = y + dy * unit, wide = (16 + rand(seed + .7) * 20) * unit, veil = g.createRadialGradient(cx, cy, 0, cx, cy, wide);
    veil.addColorStop(0, ink(MIST, Math.min(.2, lies * .15) * strength)); veil.addColorStop(1, ink(MIST, 0));
    g.fillStyle = veil; g.fillRect(cx - wide, cy - wide, wide * 2, wide * 2);
  }
}

// How long a forest stood, in words that cannot be taken for a distance.
function span(seconds: number) {
  const [d, h, m] = [Math.floor(seconds / 86400), Math.floor(seconds % 86400 / 3600), Math.floor(seconds % 3600 / 60)];
  const some = (n: number, one: string) => n ? `${n} ${one}${n === 1 ? "" : "s"}` : "";
  return [some(d, "day"), some(h, "hour"), d ? "" : some(m, "minute")].filter(Boolean).join(" ") || "under a minute";
}

// Long-lived forests are wider, but a forest of seconds still leaves a ring.
const width = (seconds: number) => 6 + 4 * Math.log1p(seconds / 60);
function rings(forest: Forest) {
  // A forest that has burnt is already among the past ones: its ring is the last of them, and there is none beyond.
  const widths = [...forest.past.map(width), ...forest.over ? [] : [Math.max(22, width(forest.age ?? 0))]];
  const scale = Math.min(1.25, (REACH - PITH) / widths.reduce((sum, w) => sum + w, 0));
  let radius = PITH;
  const edges = widths.map(w => radius += w * scale), living = edges.length - 1;
  // A campsite lies where it was made. One made before that could be chosen keeps its place in the standing forest.
  const glades = forest.glades.map((_, i): Spot => { const spot = forest.spots[i];
    return spot ? [PITH_AT[0] + spot[0], PITH_AT[1] + spot[1]] : point(i * 2.39996 + .5, ((edges[living - 1] ?? PITH) + edges[living]!) / 2); });
  return {edges, living, rim:edges[living]!, glades, pith:point(0, 0)};
}

// A blank canvas the size of the sheet, at so many pixels to the unit.
function blank(density: number) {
  const canvas = document.createElement("canvas"), g = canvas.getContext("2d")!;
  canvas.width = W * density; canvas.height = H * density;
  g.scale(density, density);
  g.lineCap = g.lineJoin = "round";
  return g;
}
type Brush = CanvasRenderingContext2D;
const pool = (g: Brush, x: number, y: number, radius: number, tone: Tone, alpha: number) => {
  const light = g.createRadialGradient(x, y, 0, x, y, radius);
  light.addColorStop(0, ink(tone, alpha)); light.addColorStop(1, ink(tone, 0));
  g.fillStyle = light; g.fillRect(x - radius, y - radius, radius * 2, radius * 2);
};
const trace = (g: Brush, radius: number) => {
  g.beginPath();
  for (let i = 0; i < 160; i++) g.lineTo(...point(i / 160 * Math.PI * 2, radius));
  g.closePath();
};
// Nothing painted reaches the sheet's edge at full strength.
function fade(g: Brush) {
  g.save(); g.globalCompositeOperation = "destination-out";
  for (const [x0, y0, x1, y1] of [[0, 0, 12, 0], [W, 0, W - 12, 0], [0, 0, 0, 12], [0, H, 0, H - 12]] as const) {
    const edge = g.createLinearGradient(x0, y0, x1, y1);
    edge.addColorStop(0, "#000"); edge.addColorStop(1, "transparent");
    g.fillStyle = edge; g.fillRect(0, 0, W, H);
  }
  g.restore();
}

// Firelight on one crown, on the face turned to the fire: [x, y, radius, strength].
export type Glow = readonly [number, number, number, number];
export const HEARTH: Tone = [255, 186, 104];

// Everything the sheet is painted from, in the order it goes down. The trees and the firelight on them are also
// given as they stand, for a renderer that lays them down itself.
function painter(forest: Forest, {edges, living, rim, glades, pith}: ReturnType<typeof rings>) {
  // How young a band is, from 0 for the oldest forest to 1 for the one standing.
  const youth = (band: number) => living ? band / living : 1;
  // A fire did not burn a clean line. How far the bare ground reaches either side of seam i, at this bearing.
  const bare = (i: number, angle: number) => 2.7 + 2.4 * (.5 + .5 * Math.sin(angle * 3 + i * 2.3) * Math.sin(angle * 7 - i * 1.1))
    + .8 * Math.sin(angle * 17 + i * 4.7);
  // A forest that fell to fire keeps its rings. Its own band is char and standing dead wood, and no fire is kept.
  const gone = !!forest.over, inner = edges[living - 1] ?? PITH;
  const kept = (i: number) => !gone && forest.glades[i];
  // A fire put out a little while ago has left its opening in the trees.
  const open = (i: number) => kept(i) || !gone && !!forest.doused?.[i];
  const stumps: Spot[] = [];

  // The canopy. The sheet has the woods as far as the standing forest's edge and lets the page take them from
  // there, except round a fire out in them, which is its own. Only a fire opens the trees: a campsite without one
  // is not to be seen from above.
  const alight = glades.filter((_, i) => open(i));
  const reach = Math.ceil(250 / SPACING / .87), trees: Standing[] = [];
  for (let j = -reach; j <= reach; j++) for (let i = -reach; i <= reach; i++) {
    const at = tree(i, j), x = pith[0] + at.x, y = pith[1] + at.y;
    if (x < -6 || x > W + 6 || y < -6 || y > H + 6) continue;
    const ring = ringOf(at.x, at.y), round = ring <= rim ? 0
      : Math.max(0, ...alight.map(([gx, gy]) => (30 - Math.hypot(gx - x, gy - y)) / 9));
    if (ring < PITH + 3 || ring > rim + 30 && !round) continue;
    const band = edges.findIndex(edge => ring <= edge), angle = Math.atan2(at.y, at.x);
    if (edges.slice(0, living).some((edge, n) => Math.abs(ring - edge) < bare(n, angle) * (.8 + rand(at.seed + .15) * .4))) continue;
    if (alight.some(([gx, gy]) => Math.hypot(gx - x, gy - y) < 7.4 + rand(at.seed + .35) * 3)) continue;
    if (gone && band === living) { if (rand(at.seed + .45) < .7) stumps.push([x, y]); continue; }
    if (band < 0) {
      // Past the standing forest the woods are the page's, and the sheet lets go of them.
      const grown = stature(at);
      if (!grown) continue;
      const out = Math.min(1, Math.ceil((ring - rim) / 30 * 6) / 6), far = Math.min(1, out * 2.5);
      // A forest that has burnt took the woods beyond with it, as far as the page goes.
      const {tone, lift} = sear(blend(YOUNG, BEYOND, far), .9 + (outlying(at) - .9) * far, gone ? 1 : 0);
      trees.push({at, x, y, r:at.size * grown, tone, lift:Math.round(lift * 12) / 12, alpha:Math.max(1 - out ** 2, Math.min(1, round))});
      continue;
    }
    // Old forest is tall and close. Young forest is small, green and still has gaps in it.
    const young = youth(band);
    if (at.thick < OPEN - .14 + .14 * young) continue;
    trees.push({at, x, y, r:at.size * (1.32 - .36 * young), tone:blend(ELDER, YOUNG, young), lift:.74 + .3 * young, alpha:1});
  }
  // From small to tall, so the tall stand over the small.
  trees.sort((a, b) => a.r - b.r);

  // A fire getting loose: its light leaves the hearth and is on the trees instead, in a broken ring that is wider and
  // fuller the nearer the escape. The middle stays dark.
  const alarm: Glow[] = [], alarmed = new Set<number>();
  glades.forEach(([fx, fy], i) => {
    const urgency = stageOf(forest, i) === "embers" ? forest.urgencies?.[i] ?? null : null;
    if (urgency === null || urgency < REACHING) return;
    const near = (urgency - REACHING) / (1 - REACHING), front = frontOf(urgency);
    trees.forEach(({at, x, y, r}, n) => {
      const away = Math.hypot(x - fx, y - fy), ring = 1 - Math.abs(away - front) / (4 + near * 5);
      if (away < 6.5 || ring <= 0 || rand(at.seed + .77 + i) > .35 + near * .55) return;
      alarm.push([x + (fx - x) / away * r * .3, y + (fy - y) / away * r * .3, r * .62, (.5 + .5 * near) * ring ** .6]);
      alarmed.add(n);
    });
  });
  // Firelight comes from below and from one side: it catches the crowns round a fire on the faces turned to it. A crown
  // between two fires is lit by the brighter, not by both, and one a loose fire has caught is not warmed as well.
  const visible = glades.filter((_, i) => stageOf(forest, i));
  const brightest = new Map<number, Glow>();
  glades.forEach((fire, i) => {
    const stage = stageOf(forest, i);
    if (!stage) return;
    const [fx, fy] = fire, room = roomFor(fire, visible), far = LIGHT[stage][0] * room, strength = LIGHT[stage][1];
    trees.forEach(({x, y, r}, n) => {
      const away = Math.hypot(x - fx, y - fy);
      if (away > far || away < 1 || alarmed.has(n)) return;
      const glow: Glow = [x + (fx - x) / away * r * .46, y + (fy - y) / away * r * .46, r * .52, strength * (1 - away / far) ** 1.5];
      if (glow[3] > (brightest.get(n)?.[3] ?? 0)) brightest.set(n, glow);
    });
  });
  const glows = [...brightest.values()];

  const across: Spot = [-WIND[1], WIND[0]];
  const trail = (g: Brush, x: number, y: number, puffs: number, step: number, wide: number, grow: number, tone: Tone, alpha: number, sway: number) => {
    for (let n = 0; n < puffs; n++) {
      const bend = Math.sin(n * 1.3 + x) * sway * (n / puffs);
      pool(g, x + WIND[0] * n * step + across[0] * bend, y + WIND[1] * n * step + across[1] * bend, wide + n * grow, tone, alpha * (1 - n / puffs));
    }
  };

  return {
    trees, glows, alarm,
    // Where the ground of a burnt forest is still smoking.
    smoulder:gone ? stumps.filter((_, n) => n % Math.max(1, Math.floor(stumps.length / 14)) === 0) : [],
    // The forest floor under each band, darkest where it is oldest, with a soft edge the page's own ground takes up.
    // On it the seams, and the trodden earth round each fire.
    ground(g: Brush) {
      g.save(); g.shadowColor = g.fillStyle = ink(blend(NIGHT, YOUNG, .2)); g.shadowBlur = 9 * DENSITY;
      trace(g, rim - 3); g.fill();
      g.restore();
      if (gone) {
        trace(g, rim - 1); g.fillStyle = ink(CHAR, .93); g.fill();
        for (let n = 0; n < rim * 5; n++) {
          const angle = rand(n * 1.37) * Math.PI * 2, [x, y] = point(angle, inner + (rim - inner) * rand(n * 2.11 + .3));
          if (n % 3) { pool(g, x, y, 1.8 + rand(n + .4) * 3, [156, 148, 140], .22 + rand(n * 3.3) * .3); continue; }
          const lie = rand(n * 1.7) * Math.PI, long = 2.5 + rand(n * 2.3) * 3.5, dx = Math.cos(lie) * long, dy = Math.sin(lie) * long;
          g.lineWidth = .9; g.strokeStyle = "rgba(8,7,8,.85)"; g.beginPath(); g.moveTo(x - dx, y - dy); g.lineTo(x + dx, y + dy); g.stroke();
          g.lineWidth = .3; g.strokeStyle = "rgba(150,140,130,.4)";
          g.beginPath(); g.moveTo(x - dx + MOON[0] * .4, y - dy + MOON[1] * .4); g.lineTo(x + dx + MOON[0] * .4, y + dy + MOON[1] * .4); g.stroke();
        }
      }
      for (let i = living - 1; i >= 0; i--) {
        trace(g, edges[i]!); g.fillStyle = ink(blend(NIGHT, blend(ELDER, YOUNG, youth(i)), .15)); g.fill();
      }
      // Seams: charred ground laid down in short ragged strokes, wider in some places than others.
      for (let i = 0; i < living; i++) for (let n = 0; n < 200; n++) {
        const angle = n / 200 * Math.PI * 2, wide = bare(i, angle);
        g.beginPath(); g.moveTo(...point(angle, edges[i]!)); g.lineTo(...point(angle + Math.PI / 90, edges[i]! + (rand(i * 9 + n) - .5) * 1.4));
        g.lineWidth = wide * 2; g.strokeStyle = ink(CHAR, .56); g.stroke();
        g.lineWidth = wide; g.strokeStyle = ink([40, 26, 20], .5); g.stroke();
      }
      glades.forEach(([x, y], i) => {
        if (!open(i)) return;
        for (let n = 0; n < 7; n++) {
          const angle = rand(i * 13 + n) * Math.PI * 2, far = n ? 2 + rand(i * 5 + n + .2) * 4.4 : 0;
          pool(g, x + Math.cos(angle) * far, y + Math.sin(angle) * far, 4.6 + rand(i + n * 1.9) * 2.8, [84, 72, 56], .85);
        }
      });
    },
    // Shadows go down first so that every crown stands over them.
    canopy(g: Brush) {
      const tiers = Array.from({length:14}, (_, n) => {
        const tier = stand();
        for (const {at, x, y, r, tone, lift, alpha} of trees.slice(Math.floor(n * trees.length / 14), Math.floor((n + 1) * trees.length / 14)))
          tier.add(at, x, y, r, tone, lift, alpha);
        return tier;
      });
      for (const tier of tiers) tier.shadows(g);
      for (const tier of tiers) tier.crowns(g);
    },
    // What a fire leaves: a few snags standing in the char, each with its thin shadow, and now and then a place
    // still warm. Along the seam's inner side the next forest is coming up small and bright.
    details(g: Brush) {
      for (let i = 0; i < living; i++) {
        const edge = edges[i]!;
        for (let n = 0; n < Math.round(edge * .5); n++) {
          const angle = rand(i * 53 + n) * Math.PI * 2, [x, y] = point(angle, edge + (rand(i * 7 + n + .3) - .5) * bare(i, angle));
          g.lineWidth = .45; g.strokeStyle = "rgba(3,7,11,.5)";
          g.beginPath(); g.moveTo(x, y); g.lineTo(x - MOON[0] * 3.4, y - MOON[1] * 3.4); g.stroke();
          g.fillStyle = "rgba(176,180,176,.7)"; g.beginPath(); g.arc(x, y, .5, 0, Math.PI * 2); g.fill();
        }
        for (let n = 0; n < Math.round(edge * .6); n++) {
          const angle = rand(i * 29 + n + .6) * Math.PI * 2, [x, y] = point(angle, edge - bare(i, angle) * (.5 + rand(i + n * 3.1) * .6));
          g.fillStyle = "rgba(4,10,12,.4)"; g.beginPath(); g.arc(x - MOON[0] * .7, y - MOON[1] * .7, .9, 0, Math.PI * 2); g.fill();
          g.fillStyle = ink([128, 176, 108], .42 + rand(n + i) * .22); g.beginPath(); g.arc(x, y, .65 + rand(n * 1.7 + i) * .5, 0, Math.PI * 2); g.fill();
        }
        for (let n = 0; n < 2; n++) if (rand(i * 3.3 + n) < .55) {
          const [x, y] = point(rand(i * 71 + n) * Math.PI * 2, edge);
          g.save(); g.globalCompositeOperation = "lighter"; pool(g, x, y, 2.6, [255, 132, 60], .4); g.restore();
        }
      }
      // Here and there the burnt ground is still alight.
      g.save(); g.globalCompositeOperation = "lighter";
      stumps.forEach(([x, y], n) => { if (n % 9 === 0) pool(g, x + 1.5, y + 1, 1.3 + rand(n) * 1.5, [255, 120, 48], .6); });
      g.restore();
      for (const [x, y] of stumps) {
        g.lineWidth = .5; g.strokeStyle = "rgba(3,6,9,.55)";
        g.beginPath(); g.moveTo(x, y); g.lineTo(x - MOON[0] * 3.8, y - MOON[1] * 3.8); g.stroke();
        g.fillStyle = "rgba(150,150,148,.75)"; g.beginPath(); g.arc(x, y, .55, 0, Math.PI * 2); g.fill();
      }
      // The first spark left a hollow. Lichen has grown over it, pale as the spirit: no fire, and nothing to follow.
      trace(g, PITH); g.fillStyle = ink(CHAR, .85); g.fill();
      g.save(); g.globalCompositeOperation = "lighter";
      pool(g, pith[0], pith[1], 15, [176, 232, 150], .16);
      for (const [x, y, r] of lichen(pith)) pool(g, x, y, r, [206, 246, 178], .75);
      g.restore();
    },
    firelight(g: Brush) {
      for (const [x, y, r, strength] of glows) {
        g.fillStyle = ink(HEARTH, strength);
        g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill();
      }
    },
    // One moon for the whole sheet, colour dropped in wet, and mist lying in the hollows.
    washes(g: Brush) {
      blooms(g, pith[0], pith[1], 1, 200, 250);
      const moon = g.createLinearGradient(pith[0] + MOON[0] * 190, pith[1] + MOON[1] * 190, pith[0] - MOON[0] * 190, pith[1] - MOON[1] * 190);
      moon.addColorStop(0, "rgba(196,220,240,.13)"); moon.addColorStop(.5, "rgba(0,0,0,0)"); moon.addColorStop(1, "rgba(2,5,12,.3)");
      g.fillStyle = moon; g.fillRect(0, 0, W, H);
      mist(g, pith[0], pith[1], 1, 200, 250, 1);
    },
    // Each fire has its ring of stones, each stone with its shadow.
    stones(g: Brush) {
      glades.forEach(([x, y], i) => {
        if (!open(i)) return;
        for (let n = 0; n < 8; n++) {
          const angle = n / 8 * Math.PI * 2 + i, sx = x + Math.cos(angle) * 2.9, sy = y + Math.sin(angle) * 2.9, wide = .62 + rand(i * 9 + n) * .3;
          g.fillStyle = "rgba(4,6,8,.5)"; g.beginPath(); g.arc(sx - MOON[0] * .5, sy - MOON[1] * .5, wide, 0, Math.PI * 2); g.fill();
          g.fillStyle = "rgba(226,190,146,.95)";
          g.beginPath(); g.arc(sx, sy, wide, 0, Math.PI * 2); g.fill();
        }
      });
    },
    // Fire and smoke as they stand, where nothing can move them: where someone is keeping a fire, a small warm
    // light, and a thread of pale smoke leaning away on the air.
    fires(g: Brush) {
      glades.forEach(([x, y], i) => {
        const stage = stageOf(forest, i);
        if (!stage) return;
        trail(g, x + WIND[0] * 3, y + WIND[1] * 3, stage === "blazing" ? 8 : 4, 4.2, 2, .9, [216, 222, 228], .34, 3);
        // The still picture's marks say how each burns. Here only a fed fire throws its pool of light.
        if (stage === "embers" || stage === "kindling") return;
        g.save(); g.globalCompositeOperation = "lighter";
        pool(g, x, y, (stage === "blazing" ? 22 : stage === "burning" ? 14 : 17) * roomFor(glades[i]!, visible), [255, 168, 88], .42);
        g.restore();
      });
    },
    // The washes fall only on the forest, fading out past its edge.
    within(g: Brush) {
      g.save(); g.globalCompositeOperation = "destination-in"; g.shadowColor = g.fillStyle = "#000"; g.shadowBlur = 14;
      trace(g, rim + 8); g.fill();
      g.restore();
    },
  };
}
type Painter = ReturnType<typeof painter>;

// The whole sheet on one canvas, for a page that can only show a picture.
function whole(from: Painter) {
  const g = blank(DENSITY);
  from.ground(g); from.canopy(g); from.details(g); from.firelight(g);
  bleed(g, .4);
  g.save(); g.globalCompositeOperation = "source-atop"; from.washes(g); g.restore();
  from.stones(g); from.fires(g);
  tooth(g); fade(g);
  return g.canvas;
}
// The sheet in the parts a renderer lays down itself: the ground, then its own trees and firelight, then what stands
// above the ground, then the washes. Fire and smoke are the renderer's, since they move.
function parts(from: Painter) {
  const ground = blank(DENSITY), over = blank(DENSITY), wash = blank(1);
  from.ground(ground); bleed(ground, .4); fade(ground);
  from.details(over); from.stones(over);
  from.washes(wash); from.within(wash);
  return {ground:ground.canvas, over:over.canvas, wash:wash.canvas, trees:from.trees, glows:from.glows, alarm:from.alarm, smoulder:from.smoulder};
}
type Parts = ReturnType<typeof parts>;

let painted = "", sheet: Sheet | null = null, camps: readonly Spot[] = [];
// What the forest shows of its fires to anyone, for the marks, the words and the map's own controls. `index` is the
// campsite's place in the forest's lists, and `here` is the one this visitor is at.
export type Shown = { readonly index: number; readonly at: Spot; readonly kind: Stage | "out"; readonly urgency: number | null; readonly here: boolean; readonly room: number };
let shown: readonly Shown[] = [];
export const showing = () => shown;
// How a fire is said to burn. One reaching the trees has not got loose, and is never said to have.
export const conditionOf = ({kind, urgency}: Pick<Shown, "kind" | "urgency">) => kind === "out" ? "put out a short while ago"
  : kind === "kindling" ? "catching" : kind === "blazing" ? "blazing" : kind === "burning" ? "burning steadily" : kind === "unknown" ? "burning"
  : urgency !== null && urgency >= LOOSE ? "close to getting loose" : urgency !== null && urgency >= REACHING ? "reaching the trees"
  : urgency !== null ? "down to embers, with sparks drifting past its stones" : "down to embers";
// The most urgent fires first, each counted once. It says what can be seen, as the painting does, and never what may
// come of it: that is for visitors to find out. No place is named but the one the visitor is at.
function spoken(seen: readonly Shown[], home?: string) {
  const many = (n: number, one: string, more: string) => n === 1 ? `One ${one}` : `${n} ${more}`;
  const lit = seen.filter(({kind}) => kind !== "out"), danger = lit.flatMap(({urgency}) => urgency === null ? [] : [urgency]);
  const loose = danger.filter(near => near >= LOOSE).length, reaching = danger.filter(near => near >= REACHING).length - loose, stray = danger.length - loose - reaching;
  const out = seen.length - lit.length, here = seen.find(mark => mark.here);
  return [
    !lit.length ? "No fires are burning in it." : danger.length ? "" : `${many(lit.length, "fire is", "fires are")} burning in it.`,
    loose ? `${many(loose, "fire is", "fires are")} close to getting loose.` : "",
    reaching ? `${many(reaching, "fire's embers are", "fires' embers are")} reaching the trees.` : "",
    stray ? `${many(stray, "fire is down to embers, with sparks drifting past its stones", "fires are down to embers, with sparks drifting past their stones")}.` : "",
    danger.length && lit.length > danger.length ? `${many(lit.length - danger.length, "other fire is", "other fires are")} burning.` : "",
    out ? `${many(out, "fire was", "fires were")} put out a short while ago.` : "",
    here ? `The fire where you are${home ? `, at ${home},` : ""} ${here.kind === "out" ? "was" : "is"} ${conditionOf(here)}.` : home ? `No fire is lit where you are, at ${home}.` : "",
    lit.some(mark => !mark.here) ? "A distant fire’s light can be followed to it." : "",
    seen.some(mark => mark.kind === "out" && !mark.here) ? "Fireflies can be followed to where a fire was." : "",
  ].filter(Boolean).join(" ");
}
// The still picture is framed as the painted one is.
function frameStill() {
  const view = $("rings"), canvas = view.querySelector("canvas");
  if (!canvas) return;
  const {width, height} = view.getBoundingClientRect(), unit = Math.min(width / W, height / H);
  canvas.style.transformOrigin = `50% calc(50% + ${((PITH_AT[1] - H / 2) * unit).toFixed(1)}px)`;
  canvas.style.transform = `scale(${zoom})`;
}
// The view can change size without the window doing so, as it does when a keyboard opens.
new ResizeObserver(frameStill).observe($("rings"));
// Settles once a forest that has just fallen has been shown burnt, and at once when none is burning.
let burning = Promise.resolve();
export const burnSheet = () => burning;
// Where a campsite lies on the sheet, for whatever is drawn over it.
export const campAt = (at: readonly [number, number]) => sheet ? camps[at[0] * 2 + at[1]] : undefined;
// The place on the sheet under a point of the page, in the sheet's units, while the sheet fills the view.
export function sheetAt(clientX: number, clientY: number): Spot {
  const {left, top, width, height} = $("view").getBoundingClientRect(), unit = Math.min(width / W, height / H) * zoom, [cx, cy] = framing().centre;
  return [(clientX - left - width / 2) / unit + cx, (clientY - top - height / 2) / unit + cy];
}
// The sky answers the campsites a spell was spoken at together: one ribbon of light in the spell's colour, running
// west to east just north of each of them. Its points, for each renderer to draw as one smooth curve.
export function auroras(skies: Sheet["skies"]) {
  const answered = new Map<string, Spot[]>();
  for (const [x, y, colour] of skies) answered.set(colour, [...answered.get(colour) ?? [], [x, y - 15]]);
  return [...answered].map(([colour, spots]) => {
    const [first, ...rest] = spots.sort((a, b) => a[0] - b[0]), last = rest.at(-1) ?? first!;
    // A ribbon trails off a little beyond the campsites at either end.
    return {colour, spots:[[first![0] - 24, first![1] + 4], ...spots, [last[0] + 24, last[1] - 4]] as Spot[]};
  });
}
// A smooth curve through the points: straight to the first midpoint, then bending through each point to the next.
export function curve(spots: readonly Spot[], to: (x: number, y: number) => void, bend: (cx: number, cy: number, x: number, y: number) => void) {
  const mid = (a: Spot, b: Spot) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] as const;
  to(...spots[0]!);
  for (let i = 1; i < spots.length - 1; i++) bend(...spots[i]!, ...mid(spots[i]!, spots[i + 1]!));
  bend(...spots.at(-2)!, ...spots.at(-1)!);
}

// The reverse: where a place on the sheet lies within the view, for marks pinned over it.
export function viewAt([x, y]: Spot): Spot {
  const {width, height} = $("view").getBoundingClientRect(), unit = Math.min(width / W, height / H) * zoom, [cx, cy] = framing().centre;
  return [(x - cx) * unit + width / 2, (y - cy) * unit + height / 2];
}
// Whether the sheet has been drawn, so a place on it can be chosen. A new forest has no campsites yet.
export const charted = () => !!sheet;
// The sheet is kept current whenever a forest stands. It opens the game, and lies under the Forest view after that.
export function drawRings(forest: Forest, first: boolean) {
  const view = $("rings");
  view.classList.toggle("on", first);
  view.classList.add("drawn");
  draft(forest, view);
  showChart(sheet, first);
}

function draft(forest: Forest, view: HTMLElement) {
  const shape = rings(forest), home = forest.campsites.find(c => c.name === forest.you);
  camps = shape.glades;
  // Nobody is anywhere in a forest that has burnt.
  const here = home && !forest.over ? camps[home.at[0] * 2 + home.at[1]] : undefined;
  // The sky answers over campsites whether or not their fires are still lit, each by its place alone, as the fires are
  // shown. A forest that has burnt has no sky left.
  const skies = forest.over ? [] : forest.skies.flatMap((colour, i) => colour && camps[i] ? [[...camps[i], sheerInks(colour).stream] as const] : []);
  const hereAt = home && !forest.over ? home.at[0] * 2 + home.at[1] : -1;
  // Everything the forest shows of its fires, to anyone: where each is and how it burns, or that it was put out.
  const lit = shape.glades.filter((_, i) => stageOf(forest, i));
  const seen: Shown[] = shape.glades.flatMap((at, i): Shown[] => { const stage = stageOf(forest, i);
    return stage ? [{index:i, at, kind:stage, urgency:stage === "embers" ? forest.urgencies?.[i] ?? null : null, here:i === hereAt, room:roomFor(at, lit)}]
      : !forest.over && forest.doused?.[i] ? [{index:i, at, kind:"out", urgency:null, here:i === hereAt, room:1}] : []; });
  // The frame. Close on a young forest that someone is in, by what anyone can see of it: how far it has
  // grown, the fires that show, and where this visitor is. Chosen when a forest is first seen and when the visitor
  // makes camp. After that it only ever steps back, so no fire changing moves it in. A forest that burns keeps its
  // frame while it does: it is already among the past ones, so it is told from the next by those before it.
  const places = [...seen.map(({at}) => at), ...here ? [here] : []];
  const far = Math.max(0, ...places.map(([x, y]) => Math.max(Math.abs(x - PITH_AT[0]), Math.abs(y - PITH_AT[1]) * .82)));
  let aim = !places.length || forest.over ? 1 : shape.rim <= 46 ? 2 : shape.rim <= 64 ? 1.5 : 1;
  while (aim > 1 && far > W / 2 / aim - 24) aim -= .5;
  const before = forest.past.length - (forest.over ? 1 : 0), fresh = framedFor !== before || !!home && !homed, was = zoom;
  zoom = fresh ? aim : forest.over ? zoom : Math.min(zoom, aim); framedFor = before; homed = !!home;
  // Repaint only when a ring has visibly widened, or something the map shows or says has changed.
  const state = JSON.stringify([forest.past, seen, Math.round(width(forest.age ?? 0) * 3), here, home?.title, !!forest.over, skies, zoom]);
  if (state === painted) return;
  painted = state;
  shown = seen;
  const count = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`, earlier = forest.over ? forest.past.slice(0, -1) : forest.past;
  view.setAttribute("aria-label", `Woodland at night from above, with rings in it like the rings of a trunk. ${earlier.length
    ? `${count(earlier.length, "inner ring")}, each an earlier forest that ended in fire. The longest stood for ${
      span(Math.max(...earlier))}.` : "No rings yet inside this one."} `
    + (forest.over ? "The outer ring is this forest, burnt to char and standing dead wood." : `The outer ring is this forest${
      forest.age === null ? "" : `, standing for ${span(forest.age)}`}. ${spoken(seen, home?.title)}`));
  // Only the fires and the mark of where this visitor has come move. Everything else is the sheet.
  const hearths = seen.flatMap(({at, kind, urgency, room}): Hearth[] => kind === "out" ? [] : [{at, stage:kind, urgency, room}]);
  // A fire put out safely a little while ago goes on steaming for a few minutes.
  const hushed = seen.filter(({kind}) => kind === "out").map(({at}) => at);
  const f = (n: number) => n.toFixed(1);
  // The still picture, for a page that cannot paint. Each fire by its shape as well as its colour: a point
  // for one catching, a disc for one fed, three coals for embers, a broken ring for one reaching the trees, and
  // scattered pale points where one was put out.
  const still = ({at:[x, y], kind, urgency}: Shown) => kind === "out"
    ? [[-3, -2, .7], [2.5, -3.5, .55], [4, 1.5, .7], [-1.5, 3, .5], [-5, 2.5, .45]].map(([dx, dy, r]) => `<circle cx="${f(x + dx!)}" cy="${f(y + dy!)}" r="${r}" fill="#e6ffb4"/>`).join("")
    : kind === "embers" ? [[-1.6, .6], [1.3, -.9], [.6, 1.7]].map(([dx, dy]) => `<circle cx="${f(x + dx!)}" cy="${f(y + dy!)}" r=".8" fill="#e0481c"/>`).join("")
      + (urgency !== null ? `<circle cx="${f(x)}" cy="${f(y)}" r="${f(frontOf(urgency))}" fill="none" stroke="#ff6824" stroke-width="${f(1.6 + urgency * 1.6)}" stroke-dasharray="${f(2 + urgency * 5)} ${f(6 - urgency * 3)}"/>` : "")
    : `<circle class="ring-fire" cx="${f(x)}" cy="${f(y)}" r="${kind === "kindling" ? .9 : kind === "blazing" ? 2.6 : 1.7}" fill="#fff0c4"/>`
      + (kind === "blazing" || kind === "burning" ? `<circle cx="${f(x)}" cy="${f(y)}" r="${kind === "blazing" ? 9 : 6}" fill="#ffb060" opacity=".22"/>` : "");
  const [cx, cy] = framing().centre;
  view.innerHTML = `<svg viewBox="${f(cx - W / 2 / zoom)} ${f(cy - H / 2 / zoom)} ${f(W / zoom)} ${f(H / zoom)}" aria-hidden="true">${lichen(shape.pith).map(([x, y]) => `<circle cx="${f(x)}" cy="${f(y)}" r=".9" fill="#a9cf95"/>`).join("")
    }${seen.map(still).join("")
    }${auroras(skies).map(({colour, spots}, i) => {
      let d = "";
      curve(spots, (x, y) => d += `M${x.toFixed(1)} ${y.toFixed(1)}`, (cx, cy, x, y) => d += `Q${cx.toFixed(1)} ${cy.toFixed(1)} ${x.toFixed(1)} ${y.toFixed(1)}`);
      return `<path class="ring-sky" style="animation-delay:${(-i * 1.9).toFixed(1)}s" d="${d}" fill="none" stroke="${colour}" stroke-width="5" stroke-linecap="round"/>`;
    }).join("")
    }${here ? `<circle class="ring-here" cx="${here[0].toFixed(1)}" cy="${here[1].toFixed(1)}" r="${f(8 / zoom)}" fill="none" stroke="#f1ffd6" stroke-width="${f(1.2 / zoom)}"/>` : ""}</svg>`;
  if (zoom !== was) queueMicrotask(() => reframed.dispatchEvent(new Event("change")));
  // A forest seen to fall is shown burning before it is shown burnt. Whoever waits on that is not kept for ever.
  let done = () => {};
  if (forest.over && sheet && !sheet.gone) burning = new Promise(resolve => { done = resolve; setTimeout(resolve, 4000); });
  // The fire began at the campsite where it was left burning, and ran both ways round the standing forest until it met
  // itself.
  const left = forest.over && forest.campsites.find(c => c.title === forest.over!.from);
  const [ox, oy] = (left ? camps[left.at[0] * 2 + left.at[1]] : undefined) ?? sheet?.hearths[0]?.at ?? point(.5, shape.rim);
  const bearing = Math.atan2(oy - PITH_AT[1], ox - PITH_AT[0]), middle = ((shape.edges[shape.living - 1] ?? PITH) + shape.rim) / 2;
  const gone = forest.over ? {done, round:Array.from({length:16}, (_, n) => point(bearing + (n % 2 ? 1 : -1) * Math.ceil(n / 2) * Math.PI / 8, middle))} : undefined;
  let from: Painter | undefined, pieces: Parts | undefined;
  const brush = () => from ??= painter(forest, shape);
  sheet = {heart:shape.pith, hearths, hushed, skies, rings:shape.edges, here, gone, parts:() => pieces ??= parts(brush()),
    plain() { if (!view.querySelector("canvas")) view.prepend(whole(brush())); frameStill(); done(); }};
  frameStill();
}
