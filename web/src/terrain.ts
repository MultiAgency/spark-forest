// The woods run on past the map. The page is the same sheet: the same stand of trees under the same moon, with the
// forest's rings carried outward as contours and mist lying in the same hollows, so the map has no edge to sit
// inside. Under the words the woods go on at full strength and are only shaded enough to read against. When the
// forest burns, they burn with it: the fire takes the whole forest, not the part the map holds.
// Where there is a graphics card it plants the trees, and the page is whole at once. Where there is none they are
// painted a little at a time.
import { $ } from "./dom.ts";
import { BEYOND, contour, framing, mist, PITH_AT, reframed, sear } from "./rings.ts";
import { bleed, blooms, MOON, outlying, SPACING, stand, stature, tooth, tree, type Standing } from "./woods.ts";

// The mist's own layer overhangs the page by this much, so it can drift without showing an edge.
const OVERHANG = 40;

type Card = NonNullable<Awaited<ReturnType<typeof import("./tract.ts").tract>>>;

export function surveyPage() {
  const view = $("view"), words = $("keeper");
  const layer = (id: string) => {
    const canvas = document.body.appendChild(document.createElement("canvas"));
    canvas.id = id;
    canvas.setAttribute("aria-hidden", "true");
    return canvas;
  };
  let land = layer("terrain");
  const haze = layer("mist");
  let waiting = 0, job = 0, burnt = document.body.classList.contains("ending");
  // The graphics card: not heard from yet, at hand, or (null) not to be had.
  let card: Card | null | undefined;
  // A canvas that has been given to the card cannot be painted on again.
  const renew = () => { const fresh = layer("terrain"); land.replaceWith(fresh); land = fresh; };
  const blank = (wide: number, tall: number, density: number) => {
    const g = document.createElement("canvas").getContext("2d")!;
    g.canvas.width = wide * density; g.canvas.height = tall * density;
    g.scale(density, density);
    return g;
  };

  // A soft shade where the words stand. It has no edge of its own.
  function quiet(g: CanvasRenderingContext2D, by: number, tone: string) {
    const {left, top, width, height} = words.getBoundingClientRect();
    if (!width || !height) return;
    const rx = width * .72 + 80, ry = height * .72 + 80;
    g.save(); g.translate(left + width / 2 + by, top + height / 2 + by); g.scale(rx, ry);
    const shadeOver = g.createRadialGradient(0, 0, 0, 0, 0, 1);
    shadeOver.addColorStop(0, tone); shadeOver.addColorStop(.72, tone); shadeOver.addColorStop(1, "rgba(6,11,20,0)");
    g.fillStyle = shadeOver; g.fillRect(-1, -1, 2, 2);
    g.restore();
  }

  function draw() {
    waiting = 0;
    const frame = view.getBoundingClientRect(), {innerWidth:w, innerHeight:h} = window;
    if (!frame.width || !frame.height) return;
    const mine = ++job;
    // The map is contained and centred in its frame. One of its units is this many pixels of the page.
    const {zoom, centre} = framing(), unit = Math.min(frame.width / 390, frame.height / 480) * zoom;
    const x = frame.left + frame.width / 2 + (PITH_AT[0] - centre[0]) * unit, y = frame.top + frame.height / 2 + (PITH_AT[1] - centre[1]) * unit;
    const across = Math.ceil(Math.max(x, w - x) / unit / SPACING) + 2, down = Math.ceil(Math.max(y, h - y) / unit / SPACING / .87) + 2;
    // One row of the stand as it falls on the page. Moonlight reaches the trees near the map best. Further off they
    // stand darker, and never go out.
    const row = (j: number) => {
      const trees: Standing[] = [];
      for (let i = -across; i <= across; i++) {
        const at = tree(i, j), grown = stature(at);
        if (grown) trees.push({at, x:x + at.x * unit, y:y + at.y * unit, r:at.size * grown * unit, ...sear(BEYOND, outlying(at), burnt ? 1 : 0), alpha:1});
      }
      return trees;
    };
    // Forest floor: green near the map, going to night further off. Ash, where the forest has burnt.
    const floor = (g: CanvasRenderingContext2D) => {
      g.fillStyle = "#07121a"; g.fillRect(0, 0, w, h);
      const ground = g.createRadialGradient(x, y, 60 * unit, x, y, 560 * unit);
      ground.addColorStop(0, burnt ? "rgba(36,28,26,.9)" : "rgba(24,50,40,.9)"); ground.addColorStop(1, "rgba(12,28,30,0)");
      g.fillStyle = ground; g.fillRect(0, 0, w, h);
    };
    const tint = (g: CanvasRenderingContext2D) => blooms(g, x, y, unit, Math.max(x, w - x) / unit + 50, Math.max(y, h - y) / unit + 50);
    // One moon for the whole page.
    const moonlight = (g: CanvasRenderingContext2D) => {
      const far = Math.hypot(w, h) / 2, moon = g.createLinearGradient(w / 2 + MOON[0] * far, h / 2 + MOON[1] * far, w / 2 - MOON[0] * far, h / 2 - MOON[1] * far);
      moon.addColorStop(0, "rgba(196,220,240,.1)"); moon.addColorStop(.5, "rgba(0,0,0,0)"); moon.addColorStop(1, "rgba(2,5,12,.3)");
      g.fillStyle = moon; g.fillRect(0, 0, w, h);
    };
    // The rings carried outward, a few at a time. Lines stand further apart the further out they lie, and every
    // fifth is heavier.
    function* contours(g: CanvasRenderingContext2D) {
      const out = Math.hypot(Math.max(x, w - x), Math.max(y, h - y)) / unit;
      for (let radius = 24, n = 0; radius * .72 < out; radius += 8 + radius * .014, n++) {
        g.beginPath();
        for (let i = 0; i < 240; i++) {
          const [dx, dy] = contour(i / 240 * Math.PI * 2, radius);
          g.lineTo(x + dx * unit, y + dy * unit);
        }
        g.closePath();
        g.lineWidth = n % 5 ? .7 : 1.1; g.strokeStyle = `rgba(206,238,222,${n % 5 ? .045 : .09})`; g.stroke();
        if (n % 4 === 3) yield;
      }
    }
    const shown = () => { land.classList.add("drawn"); haze.classList.add("drawn"); };

    if (card) {
      const under = blank(w, h, .5), over = blank(w, h, 1), trees: Standing[] = [];
      floor(under);
      for (let j = -down; j <= down; j++) trees.push(...row(j));
      tint(over); moonlight(over);
      for (const _ of contours(over));
      quiet(over, 0, "rgba(6,11,20,.62)");
      tooth(over, "source-over");
      card.show(w, h, under.canvas, trees.sort((a, b) => a.r - b.r), over.canvas);
      shown();
    } else if (card === null) {
      // Painting is the cost here, and it goes by the pixel. The woods are soft enough to hold at one and a half.
      const g = blank(w, h, Math.min(1.5, devicePixelRatio)), draft = g.canvas;
      // The page is painted a little at a time, so arriving never waits on it, and shown when it is whole.
      function* painting() {
        floor(g);
        const rows: ReturnType<typeof stand>[] = [];
        for (let j = -down; j <= down; j++) {
          const wash = stand();
          for (const {at, x, y, r, tone, lift, alpha} of row(j)) wash.add(at, x, y, r, tone, lift, alpha);
          rows.push(wash);
          yield;
        }
        for (const wash of rows) { wash.shadows(g); yield; }
        for (const wash of rows) { wash.crowns(g); yield; }
        bleed(g, .4); yield;
        tint(g); yield;
        moonlight(g);
        yield* contours(g);
        quiet(g, 0, "rgba(6,11,20,.62)");
        tooth(g);
      }
      const work = painting();
      const step = () => {
        if (mine !== job) return;
        for (const until = performance.now() + 6; performance.now() < until;) if (work.next().done) {
          land.width = draft.width; land.height = draft.height;
          land.getContext("2d")!.drawImage(draft, 0, 0);
          shown();
          return;
        }
        requestAnimationFrame(step);
      };
      step();
    }

    // Mist, on a layer of its own that the page lets drift. It is soft enough to paint at half size.
    const fog = haze.getContext("2d")!, wide = w + OVERHANG * 2, tall = h + OVERHANG * 2;
    haze.width = wide / 2; haze.height = tall / 2;
    fog.scale(.5, .5);
    mist(fog, x + OVERHANG, y + OVERHANG, unit, Math.max(x, w - x) / unit + 60, Math.max(y, h - y) / unit + 60, .8);
    fog.globalCompositeOperation = "destination-out";
    quiet(fog, OVERHANG, "rgba(0,0,0,1)");
  }
  const redraw = () => { waiting ||= requestAnimationFrame(draw); };
  // Without the card, or once it is lost, the woods are painted instead.
  const paintInstead = () => {
    const had = card;
    card = null;
    try { had?.destroy(); } catch { /* A card that is gone cannot be given back. */ }
    renew();
    redraw();
  };
  import("./tract.ts").then(module => module.tract(land, paintInstead)).then(found => { card = found; redraw(); }, paintInstead);
  // The forest burns, or a new one grows: the ending is on the page.
  new MutationObserver(() => {
    if (burnt === document.body.classList.contains("ending")) return;
    burnt = !burnt;
    redraw();
  }).observe(document.body, {attributes:true, attributeFilter:["class"]});
  const watch = new ResizeObserver(redraw);
  watch.observe(view); watch.observe(words);
  addEventListener("resize", redraw);
  reframed.addEventListener("change", redraw);
  draw();
}
