// The stand of trees the map is painted from, on the sheet and across the page beyond it. Every tree always grows in
// the same place, so the two paintings meet without a join. Seen from straight above under one moon: each crown is
// lit on the side toward it and lays its shadow on the ground away from it.
export type Tone = readonly [number, number, number];
export type Spot = readonly [number, number];
export const rand = (n: number) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
export const blend = (a: Tone, b: Tone, t: number): Tone => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
export const ink = (tone: Tone, alpha = 1) => `rgba(${tone.map(Math.round).join(",")},${alpha})`;

export const NIGHT: Tone = [5, 13, 19];
const MOONLIT: Tone = [208, 228, 214], SPRUCE: Tone = [52, 96, 106];
// Toward the moon, for everything on the page: up and to the left.
export const MOON: Spot = [-.62, -.78];
// The way the night air is moving, for smoke and for fire: up and to the right.
export const WIND: Spot = [.8, -.6];
export const SPACING = 4.6;
// How thick the woods must be for a tree to stand. Below it they open into gaps and glades.
export const OPEN = .31;

// Broad, slow variation over the ground, from 0 to 1.
export const drift = (x: number, y: number, k: number) => .5 + .26 * Math.sin(x * .034 + k) * Math.cos(y * .029 - k * 1.3)
  + .15 * Math.sin(x * .078 + y * .057 + k * 2.1) + .09 * Math.sin(x * .141 - y * .119 + k * 3.7);

type Tree = { readonly x: number; readonly y: number; readonly size: number; readonly conifer: boolean;
  readonly thick: number; readonly seed: number };
// Tree [i, j], as an offset from the pith in the sheet's units. Conifers and broadleaves keep to their own stands,
// and trees grow larger where the woods are thick.
export function tree(i: number, j: number): Tree {
  const seed = i * 73.13 + j * 191.71;
  const x = (i + (j & 1) / 2 + (rand(seed) - .5) * .86) * SPACING, y = (j * .87 + (rand(seed + .3) - .5) * .86) * SPACING;
  // The ground is bent before it is read, so that glades and stands never fall into a pattern.
  const bx = x + 38 * Math.sin(y * .0127 + 1.1) + 21 * Math.sin(y * .031 + x * .009), by = y + 38 * Math.sin(x * .0113 + 2.3) + 21 * Math.sin(x * .027 - y * .011);
  const thick = drift(bx, by, 1.7) + .1 * Math.sin(x * .0061 + y * .0043 + .7) + (rand(seed + .9) - .5) * .14;
  return {x, y, thick, seed, conifer:drift(bx, by, 5.3) + (rand(seed + .5) - .5) * .28 > .52,
    size:1.6 + thick * 2.2 + rand(seed + .6) ** 2 * 1.5};
}

// How tall a tree stands in open woods, as a share of its full size. A glade has no edge: the trees thin and
// shorten toward it, and here and there something small grows in the open. 0 where nothing grows.
export const stature = ({thick, seed}: Tree) => thick >= OPEN ? 1 : thick >= OPEN - .1 ? .45 + .55 * (thick - OPEN + .1) / .1
  : rand(seed + .7) < .2 ? .4 : 0;
// A tree as it stands somewhere: where, how large, of what green, and how much moonlight and substance it has.
export type Standing = { readonly at: Tree; readonly x: number; readonly y: number; readonly r: number; readonly tone: Tone;
  readonly lift: number; readonly alpha: number };
// How much moonlight reaches a tree out in the woods beyond the map. It falls away with distance and never goes out.
export const outlying = ({x, y}: Tree) => .36 + Math.round(.36 * Math.exp(-Math.max(0, Math.hypot(x, y) - 120) / 190) * 12) / 12;

const TURN = Math.PI * 2;
// No two trees are quite one green: some run warm, some cool.
const CASTS: readonly Tone[] = [[150, 164, 92], [104, 150, 104], [70, 122, 134]];
type Wash = { readonly paths: readonly Path2D[]; readonly inks: readonly string[] };
type Washes = readonly [Path2D, Path2D, Path2D, Path2D, Path2D];
const washes = () => Array.from({length:5}, () => new Path2D()) as unknown as Washes;
// The washes one tree is made of, laid one over another: the shadow it lays on the ground away from the moon, its
// body, dusk on the side turned from the moon, the moonlit side a little off register, and one small light.
function outline([shadow, body, dusk, lit, glint]: Washes, conifer: boolean, seed: number, x: number, y: number, r: number) {
  const turn = rand(seed + .2) * TURN, [mx, my] = MOON;
  const round = (path: Path2D, cx: number, cy: number, wide: number) => { path.moveTo(cx + wide, cy); path.arc(cx, cy, wide, 0, TURN); };
  round(shadow, x - mx * r * 1.1, y - my * r * 1.1, r * 1.15);
  if (conifer) {
    // A conifer from above: a close whorl of boughs round a leader.
    const points = 9 + Math.floor(rand(seed + .4) * 3);
    const whorl = (path: Path2D, cx: number, cy: number, out: number) => {
      for (let n = 0; n < points * 2; n++) {
        const a = turn + n * Math.PI / points, d = n % 2 ? out * .58 : out;
        path[n ? "lineTo" : "moveTo"](cx + Math.cos(a) * d, cy + Math.sin(a) * d);
      }
      path.closePath();
    };
    whorl(body, x, y, r * 1.06);
    whorl(dusk, x - mx * r * .26, y - my * r * .26, r * .74);
    whorl(lit, x + mx * r * .22, y + my * r * .22, r * .62);
    round(glint, x + mx * r * .06, y + my * r * .06, r * .12);
    return;
  }
  const lobes = 4 + Math.floor(rand(seed + .4) * 3);
  for (let n = 0; n < lobes; n++) {
    const a = turn + n * TURN / lobes, far = r * (.36 + .14 * rand(seed + n + .5)), lx = Math.cos(a) * far, ly = Math.sin(a) * far;
    const wide = r * (.44 + .22 * rand(seed + n));
    round(body, x + lx, y + ly, wide);
    round(dusk, x + lx - mx * r * .26, y + ly - my * r * .26, wide * .7);
    round(lit, x + lx + mx * r * .22, y + ly + my * r * .22, wide * .6);
  }
  round(glint, x + mx * r * .5, y + my * r * .5, r * .17);
}
// What each of a tree's washes is mixed from, and how strongly it goes down: shadow, body, dusk, moonlit side, light.
// `lift` is how much moonlight reaches the tree.
const SHADE: Tone = [2, 6, 10], DUSK = .34;
function mix(conifer: boolean, cast: number, tone: Tone, lift: number, alpha: number): readonly (readonly [Tone, number])[] {
  const leaf = blend(conifer ? blend(tone, SPRUCE, .5) : tone, CASTS[cast]!, .24);
  return [[SHADE, .44 * alpha], [blend(NIGHT, leaf, .22 + .4 * lift), .9 * alpha], [NIGHT, DUSK * alpha],
    [blend(leaf, MOONLIT, .2 + .1 * cast), (.4 + .08 * cast) * lift * alpha], [MOONLIT, (conifer ? .4 : .26) * lift * alpha]];
}
const castOf = (seed: number) => Math.floor(rand(seed + .8) * 3);

// Trees gathered to be painted together. Trees alike in kind, tone and light share a wash, so a whole stand goes
// down in a few strokes.
export function stand() {
  const shared = new Map<string, Wash>();
  return {
    add({conifer, seed}: Tree, x: number, y: number, r: number, tone: Tone, lift: number, alpha: number) {
      const cast = castOf(seed), key = `${conifer}|${cast}|${tone.map(Math.round)}|${lift.toFixed(2)}|${alpha.toFixed(1)}`;
      let wash = shared.get(key);
      if (!wash) shared.set(key, wash = {paths:washes(), inks:mix(conifer, cast, tone, lift, alpha).map(([colour, strength]) => ink(colour, +strength.toFixed(3)))});
      outline(wash.paths as Washes, conifer, seed, x, y, r);
    },
    // Shadows lie on the ground under every crown, so they go down on their own, first.
    shadows(g: CanvasRenderingContext2D) {
      for (const {paths, inks} of shared.values()) { g.fillStyle = inks[0]!; g.fill(paths[0]!); }
    },
    crowns(g: CanvasRenderingContext2D) {
      for (const layer of [1, 2, 3, 4]) for (const {paths, inks} of shared.values()) { g.fillStyle = inks[layer]!; g.fill(paths[layer]!); }
    },
  };
}

// The same trees for a renderer that lays each down as stamps: a sheet of crowns cut once with the brushwork above,
// in white, for the renderer to colour. Each row is one wash of one kind of tree, `SORTS` of them side by side, and
// the last row is a single soft disc for shadows and for light. A crown `CROWN` pixels in radius sits in the middle
// of each `CELL`.
export const CELL = 112, CROWN = 30, SORTS = 8;
const LIT = .62;
export function stamps() {
  const canvas = document.createElement("canvas"), g = canvas.getContext("2d")!;
  canvas.width = CELL * SORTS; canvas.height = CELL * 5;
  for (const conifer of [true, false]) for (let sort = 0; sort < SORTS; sort++) {
    const paths = washes(), x = (sort + .5) * CELL, y = ((conifer ? 0 : 2) + .5) * CELL;
    outline(paths, conifer, sort * 7.77 + (conifer ? 0 : 3.1), x, y, CROWN);
    g.fillStyle = "#fff"; g.fill(paths[1]);
    g.fillStyle = `rgba(0,0,0,${DUSK})`; g.fill(paths[2]);
    g.translate(0, CELL);
    g.fillStyle = `rgba(255,255,255,${LIT})`; g.fill(paths[3]);
    g.fillStyle = "#fff"; g.fill(paths[4]);
    g.translate(0, -CELL);
  }
  g.fillStyle = "#fff"; g.beginPath(); g.arc(CELL / 2, CELL * 4.5, CROWN, 0, TURN); g.fill();
  bleed(g, .4);
  return canvas;
}
export const hue = (tone: Tone) => Math.round(tone[0]) << 16 | Math.round(tone[1]) << 8 | Math.round(tone[2]);
// How one tree is stamped: which crown, where its shadow falls, and the colour and strength of shadow, body and
// moonlit side. Columns and rows count cells on the sheet of stamps.
export function stamp({conifer, seed}: Tree, tone: Tone, lift: number, alpha: number) {
  const cast = castOf(seed), [shadow, body, , lit] = mix(conifer, cast, tone, lift, alpha) as [readonly [Tone, number], readonly [Tone, number], unknown, readonly [Tone, number]];
  return {column:Math.floor(rand(seed + .2) * SORTS), row:conifer ? 0 : 2, shadow:[hue(shadow[0]), shadow[1]] as const,
    body:[hue(body[0]), body[1]] as const, lit:[hue(lit[0]), Math.min(1, lit[1] / LIT)] as const};
}

// Wet pigment spreads a little past where the brush put it. Everything painted so far is laid over itself once
// more, softened, so edges bleed while the sharp ones still show through.
export function bleed(g: CanvasRenderingContext2D, alpha: number) {
  const {canvas} = g, soft = document.createElement("canvas"), s = soft.getContext("2d")!;
  soft.width = Math.ceil(canvas.width / 4); soft.height = Math.ceil(canvas.height / 4);
  s.drawImage(canvas, 0, 0, soft.width, soft.height);
  g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = alpha; g.imageSmoothingQuality = "high";
  g.drawImage(soft, 0, 0, canvas.width, canvas.height);
  g.restore();
}
// Paper tooth: fine light and dark specks, laid at the canvas's own scale and fixed to it so it never crawls. They
// fall on whatever has been painted, unless told to fall everywhere.
export function tooth(g: CanvasRenderingContext2D, onto: GlobalCompositeOperation = "source-atop") {
  const grain = document.createElement("canvas"), specks = grain.getContext("2d")!, speck = specks.createImageData(160, 160);
  grain.width = grain.height = 160;
  for (let i = 0, seed = 7654321; i < speck.data.length; i += 4) {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    const dark = seed >>> 31;
    speck.data[i] = speck.data[i + 1] = speck.data[i + 2] = dark ? 0 : 255;
    speck.data[i + 3] = (seed >>> 24 & 15) + (dark ? 6 : 0);
  }
  specks.putImageData(speck, 0, 0);
  g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = onto;
  g.fillStyle = g.createPattern(grain, "repeat")!; g.fillRect(0, 0, g.canvas.width, g.canvas.height);
  g.restore();
}
// Broad washes dropped in wet: the woods run bluer in some reaches and warmer in others.
export function blooms(g: CanvasRenderingContext2D, x: number, y: number, unit: number, reachX: number, reachY: number) {
  const step = 44;
  for (let j = -Math.ceil(reachY / step); j <= reachY / step; j++) for (let i = -Math.ceil(reachX / step); i <= reachX / step; i++) {
    const dx = (i + (j & 1) / 2) * step, dy = j * step, lean = drift(dx, dy, 3.3);
    if (lean > .42 && lean < .58) continue;
    const cx = x + dx * unit, cy = y + dy * unit, wide = 52 * unit, wash = g.createRadialGradient(cx, cy, 0, cx, cy, wide);
    const tone: Tone = lean < .5 ? [52, 104, 176] : [176, 158, 84], strength = Math.min(.13, Math.abs(lean - .5) * .5);
    wash.addColorStop(0, ink(tone, strength)); wash.addColorStop(1, ink(tone, 0));
    g.fillStyle = wash; g.fillRect(cx - wide, cy - wide, wide * 2, wide * 2);
  }
}
