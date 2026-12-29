// Vector fallback, map and Chronicle illustrations.
import type { Sprig } from "./contract.ts";
import type { Model, Opening } from "./campsite-model.ts";
import { CROWN, RAYS, RIBBONS, aglow, carried, creep, edgeGlow, lichenShadow, lichens, moonlit, hasFlames, freshFire, LOGS, filament, blooms, blossom, glints, hue, petalPath, rand, rosette, sheerInks, spiritHome, unfurled } from "./campsite-model.ts";
export {esc, tree, flame, coals, many, scene, sprig};

type Place = Model & { readonly burned?: boolean };
const esc = (s: string) => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const tree = (x: number, y: number, s: number, fill: string) => `<path fill="${fill}" d="M${x} ${y - 34 * s}l${11 * s} ${17 * s}h${-5 * s}l${9 * s} ${17 * s}h${-30 * s}l${9 * s} ${-17 * s}h${-5 * s}z"/>`;
const flame = (x: number, y: number, s: number) => `<g transform="translate(${x} ${y}) scale(${s})"><path class="flame" fill="url(#coal)" d="M0 0C-16 0-15-15-7-22-7-15-2-15-2-19-3-28 3-33 5-36 4-26 16-18 13-8 11-2 6 0 0 0z"/><path class="flame" fill="#fff2a4" d="M0 0C-8 0-8-8-3-12-2-8 1-9 2-16 6-11 8-8 7-4 6-1 3 0 0 0z"/></g>`;
/* A campsite, at eye level: the trees close round it, the sky above, and the fire in the middle. */
const many = (n: number, f: (i: number) => string) => Array.from({ length: n }, (_, i) => f(i)).join("");
// A single silhouette per pine, with uneven skirts of needles.
function spruce(x: number, y: number, h: number, fill: string) {
  const edge = (side: number) => many(9, i => {
    const w = side * (4 + i * 2.2) * (.8 + rand(i + x + side) * .4), j = 10 + i * 10;
    return `L${w*.7} ${j-3}l${w*.3} 4L${w*.7} ${j}l${-w*.1} 2L${w*.36} ${j}`;
  });
  return `<path fill="${fill}" transform="translate(${x} ${y-h}) scale(${h/100})" d="M0 0${edge(1)}L0 100Z M0 0${edge(-1)}L0 100Z"/>`;
}
const rock = (x: number, y: number, w: number, fill: string, top: string) => `<path fill="${fill}" d="M${x - w} ${y}q${-w * .1} ${-w * .7} ${w * .6} ${-w * .95}q${w * .7} ${-w * .2} ${w} ${w * .25}q${w * .5} ${w * .2} ${w * .4} ${w * .7}z"/><path fill="${top}" d="M${x - w * .75} ${y - w * .5}q${w * .2} ${-w * .4} ${w * .5} ${-w * .42}q${w * .5} ${-w * .12} ${w * .75} ${w * .15}q${-w * .7} 0 ${-w * 1.25} ${w * .27}z"/>`;

// The lichen the spirit is before a fire, in moonlight and its own colour. At the spark the patches drain toward where it hid.
function patches(c: Model, draining: boolean) {
  const {patches, gather:[gx,gy]} = lichens(c.terrain, true), ink = moonlit(c.lichen), dark = lichenShadow(c.lichen);
  return `<g class="patches${draining ? " draining" : ""}" style="transform-origin:${gx}px ${gy}px" fill="${ink}" stroke="${ink}">${patches.map(([x,y,kind,size], i) => {
    const at = `translate(${x} ${y}) scale(${size})`, n = (j: number, k: number) => rand(i*31+j*7+k)-.5;
    if (kind === "crust") return `<g transform="${at}" stroke="none">${many(12, j => `<ellipse fill="${j < 4 ? dark : ink}" cx="${n(j,1)*9*j/12}" cy="${n(j,2)*18*j/12}" rx="${2.6+n(j,3)*2}" ry="${3.4+n(j,4)*2.6}" opacity=".45"/>`)}</g>`;
    if (kind === "rosette") return `<g transform="${at}" stroke="none">${many(12, j => { const reach = 4.5+n(j,5)*3; return `<path fill="${j%3 ? ink : dark}" opacity=".65" transform="rotate(${j*30+n(j,6)*20})" d="M0 0Q${reach*.5} -2.6 ${reach} -1.6Q${reach+1.6} 0 ${reach} 1.6Q${reach*.5} 2.6 0 0Z"/>`; })}<ellipse rx="2.4" ry="2" fill="${dark}" opacity=".4"/></g>`;
    return `<g transform="${at}" fill="none" stroke-width=".7" stroke-linecap="round" opacity=".7">${many(10, j => { const from = n(j,7)*12, long = 22+n(j,8)*18; return `<path d="M${from} 0C${from+2} ${long*.4} ${from-2} ${long*.7} ${from+n(j,9)*3} ${long}"/>`; })}</g>`;
  }).join("")}</g>`;
}

// The rosette itself. A new colour soaks outward from its heart over the one it had; under reduced motion they cross.
function rosetteMarkup(name: string, color: string, soaking = false) {
  const {lobes} = rosette(name, color);
  const petals = lobes.map(({angle,width,length,color}) => {
    return `<g transform="rotate(${angle.toFixed(1)}) scale(${width} ${length.toFixed(2)})">
      <path fill="${color}" stroke="#def7cb" stroke-width=".65" stroke-opacity=".65"
        d="M-2-4C-9-13-3-13-8-18Q-12-23-6-24Q-6-29-1-26L1-22Q0-28 5-26Q10-27 9-22Q13-20 8-17C3-15 8-9 2-4Z"/>
      <path fill="#204b49" opacity=".34" d="M-2-4Q-8-13-5-16L-8-21Q-1-19-2-13L1-18L5-20Q0-14 2-7Z"/>
      <path fill="none" stroke="#ebffcf" opacity=".65" stroke-width=".85" d="M0-8Q-3-13 2-18L4-23M0-16L-4-20"/>
      <circle cx="-4" cy="-23" r=".95" fill="#edf5bf"/></g>`;
  }).join("");
  return `<g data-layer="lichen"${soaking ? ` class="soak" clip-path="url(#soak)"` : ""}>
      <g transform="scale(1 .77) rotate(-18)">
        ${petals}
      </g>
      <path fill="#244e47" d="M-13 0Q-11-10-3-7Q4-12 12-4Q16 6 5 9Q-7 13-13 0Z"/>
      <path fill="#112f35" d="M-11 1Q-6-7 0-5Q9-8 11 1Q7 8 0 7Q-9 9-11 1Z"/>
      ${([[-12,-12,3.3],[-6,-15,2],[15,6,2.4],[19,3,1.5]] as const).map(([x,y,r])=>`<g transform="translate(${x} ${y}) rotate(-25)">
        <ellipse rx="${r}" ry="${r*.8}" fill="#f5e4a6"/><ellipse rx="${r*.72}" ry="${r*.56}" fill="#b65536"/></g>`).join("")}
    </g>`;
}

// A floating rosette of shield lichen. Pixi reuses the same lobes and fruiting cups.
function lichen(name: string, color: string, threads = color, before?: string, bloom?: Sprig, sky?: string) {
  const {seed} = rosette(name, color);
  return `<g id="spirit">${sky ? rising(sky) : ""}<g class="hover"><circle class="aura" r="50" fill="url(#leaf)"/>
    <g class="rhizines" fill="none" stroke="${filament(threads)}" stroke-width=".85" stroke-linecap="round">
      ${many(5,i=>{ const x=(i-2)*6, y=34-Math.abs(x)*.7+rand(seed+i)*5;
        return `<path d="M${x*.5} 9 Q${x-6} 24 ${x} ${y}m-2-9q5 1 6 6"/><circle cx="${x}" cy="${y}" r=".72"/>`; })}
    </g>
    ${before ? `<circle class="soak-glow" r="40" fill="${hue(color)}"/>${rosetteMarkup(name, before)}<clipPath id="soak"><path class="soak-blot" d="M0-30Q14-31 22-20Q34-12 30 3Q31 18 17 25Q4 34-9 28Q-25 27-29 12Q-35-3-24-16Q-14-30 0-30Z"/></clipPath>` : ""}
    ${rosetteMarkup(name, color, !!before)}
    ${bloom ? `<g class="arrival" transform="translate(0 ${CROWN}) scale(.75) rotate(${blossom(bloom).turn})">${petalRing(bloom, 0)}</g>` : ""}
    <g class="stardust" fill="#ffdd83">${[[-31,-14],[23,-24],[34,3],[-27,18],[14,28]].map(([x,y]) => `<path transform="translate(${x} ${y})" d="M0-5Q1-1 4 0Q1 1 0 5Q-1 1-4 0Q-1-1 0-5"/>`).join("")}</g>
    <path class="closed" d="M-7 1q2.5 3 5 0M2 1q2.5 3 5 0" stroke="#cfefbb" stroke-linecap="round" stroke-width="1.3" fill="none"/>
    <g class="blink" fill="#ebffd0"><ellipse cx="-4.4" cy="1" rx="1.55" ry="2.7"/><ellipse cx="4.4" cy="1" rx="1.55" ry="2.7"/></g>
  </g></g>`;
}
// While it is unfurled overhead the spirit wears the same light, and spores hang in the air above its crown, on their
// way up after it.
function rising(color: string) {
  const {stream, hem} = sheerInks(color);
  return `<g class="rising"><defs><radialGradient id="rise"><stop stop-color="${stream}" stop-opacity=".62"/><stop offset=".5" stop-color="${stream}" stop-opacity=".2"/><stop offset="1" stop-color="${stream}" stop-opacity="0"/></radialGradient></defs>
    <circle r="46" fill="url(#rise)"/><ellipse cy="-58" rx="30" ry="92" fill="url(#rise)" opacity=".5"/>
    ${many(18, i => {
      const u = i*.382%1, wide = (i%7-3)*3.2, tall = 118+i%3*22;
      return `<g class="spore" transform="translate(${(wide*(1+u*1.6)).toFixed(1)} ${(-16-u*tall).toFixed(1)})" opacity="${(Math.sin(Math.PI*u)**.7).toFixed(2)}"><circle r="${3.4+i%4*1.2}" fill="url(#rise)"/><circle r="${.9+i%4*.25}" fill="${hem}"/></g>`;
    })}</g>`;
}

// The spirit unfurled into the sky, as the vector drawing hangs it: for each ribbon the air alight along its course, then
// its rays standing side by side, tall and short, on a hem ruffled like the spirit's lichen. It hangs open and still:
// the painted stage is where it unfolds and sways.
function curtains(color: string) {
  const {tip, body, fold, hem, stream, gleam} = sheerInks(color), at = (n: number) => n.toFixed(1);
  const stop = (offset: number, ink: string, alpha: number) => `<stop offset="${offset}" stop-color="${ink}" stop-opacity="${alpha}"/>`;
  return `<defs><linearGradient id="sheer" x2="0" y1="1" y2="0">${stop(0, hem, 1)}${stop(.08, fold, .95)}${stop(.36, body, .62)}${stop(.68, tip, .3)}${stop(1, tip, 0)}</linearGradient>
    <radialGradient id="dawn">${stop(0, stream, .5)}${stop(.5, stream, .16)}${stop(1, stream, 0)}</radialGradient></defs>
    <ellipse cx="250" cy="196" rx="215" ry="115" fill="url(#dawn)" opacity=".5"/>` +
    unfurled(0, 1).map((line, n) => {
      const air = aglow(line);
      // The air is alight most just above the hem.
      const course = air.map(([x, y, tipX, tipY], i) => `${i ? "L" : "M"}${at(x+(tipX-x)*.3)} ${at(y+(tipY-y)*.3)}`).join("");
      const reach = Math.max(...air.map(([, y, , tipY]) => y-tipY));
      const bloom = many(7, k =>
        `<path d="${course}" stroke-width="${at(reach*(1.1-k*.15))}" opacity="${((.022+k*.006)*Math.sqrt(gleam)).toFixed(3)}"/>`);
      let rays = "", ruffle = "";
      for (let i = 0; i < RAYS-1; i++) {
        const [x, y, tipX, tipY] = line[i]!, [u, v, tipU, tipV] = line[i+1]!;
        if (y-tipY < 1.5 && v-tipV < 1.5) continue;
        // Bundles of rays, bright and faint, each its own height.
        const short = .62+.38*rand(n*17+i), glow = .16+.74*rand(n*53+Math.floor(i/3))**2*(.5+.5*rand(n*91+i))+.6*gleam*rand(n*111+i)**3;
        rays += `<path fill-opacity="${Math.min(1, glow).toFixed(2)}" d="M${at(x)} ${at(y)}L${at(u+.3)} ${at(v)}L${at(u+.3+(tipU-u)*short)} ${at(v+(tipV-v)*short)}L${at(x+(tipX-x)*short)} ${at(y+(tipY-y)*short)}Z"/>`;
        if (y-tipY > 14 && v-tipV > 14) ruffle += `M${at(x)} ${at(y)}Q${at((x+u)/2)} ${at((y+v)/2+1.4+2.4*rand(n*29+i))} ${at(u)} ${at(v)}`;
      }
      return `<g opacity="${(.9*RIBBONS[n]!.glow).toFixed(2)}"><g fill="none" stroke="${stream}" stroke-linecap="round" stroke-linejoin="round">${bloom}</g>
        <g fill="url(#sheer)">${rays}</g><path fill="none" stroke="${hem}" stroke-width="3.2" stroke-linecap="round" opacity=".16" d="${ruffle}"/>
        <path fill="none" stroke="${hem}" stroke-width=".9" stroke-linecap="round" opacity=".42" d="${ruffle}"/></g>`;
    }).join("");
}

function coals(x: number, y: number, scale: number, warm: boolean, closeUp = false) {
  // Keep the high-value map symbols. Up close, let a few soft cores carry the heat.
  const map = warm ? ["#ac351d","#ff702a","#ffca62"] : ["#41444b","#727374","#949293"];
  const ash = warm ? ["#4c2824","#823c26","#a34826"] : ["#27242c","#48444a","#605a59"];
  const palette = closeUp ? ash : map;
  const cores = closeUp && warm ? [[-14,-5],[0,3],[14,0]].map(([cx,cy]) =>
    `<ellipse cx="${cx}" cy="${cy}" rx="10" ry="6" fill="url(#light)"/>`).join("") : "";
  const smoke = many(3, i => `<circle class="smoke" style="animation-delay:-${i*1.12}s" cx="${i*13-13}" cy="-8" r="16" fill="url(#smoke)"/>`);
  return `<g transform="translate(${x} ${y}) scale(${scale})">
    <ellipse rx="46" ry="13" fill="#0c1620"/>
    ${warm ? `<ellipse class="glow" rx="${closeUp ? 72 : 93}" ry="${closeUp ? 26 : 42}" fill="url(#light)"/>${smoke}` : ""}
    ${many(17,i => `<ellipse cx="${rand(i+76)*72-36}" cy="${rand(i+4)*16-8}" rx="${4+rand(i)*6}" ry="4" fill="${palette[i%3]}"/>`)}
    ${cores}
    </g>`;
}

function scene(c: Place, was?: Model | null, opening?: Opening | null) {
  const lit = hasFlames(c), ash = c.burned, has = (t: string) => c.things.includes(t), t = c.terrain, pick = (dark: string, warm: string, burnt?: string) => ash ? burnt || "#17171a" : lit ? warm : dark;
  // The woods are drawn by moonlight. What a fire can reach is drawn again in its warm colours, fading with distance.
  const woods = (draw: (pick: (dark: string, warm: string, burnt?: string) => string) => string) =>
    draw((dark, _, burnt) => ash ? burnt || "#17171a" : dark) + (lit ? `<g mask="url(#reach)">${draw((_, warm) => warm)}</g>` : "");
  const range = c.fire === "kindling" ? 150 : c.fire === "burning" ? 200 : 265;
  const reach = lit ? `<defs><radialGradient id="warmth" gradientUnits="userSpaceOnUse" cx="195" cy="405" r="${range}"><stop stop-color="#fff"/><stop offset=".35" stop-color="#fff" stop-opacity=".72"/><stop offset=".7" stop-color="#fff" stop-opacity=".22"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
    <mask id="reach" maskUnits="userSpaceOnUse" x="-10" y="-10" width="410" height="500"><path fill="url(#warmth)" d="M-10-10h410v500H-10z"/></mask></defs>` : "";
  const open = t === "meadow" || t === "ridge", horizon = t === "ridge" ? 318 : 300;
  const moon = t === "birch" ? 178 : 213;
  const stars = many(86, i => `<circle cx="${rand(i)*390}" cy="${rand(i+50)*216}" r="${.4+rand(i+90)}" fill="#f2f7ff" opacity="${.38+rand(i+20)*.6}"/>`);
  const sky = `<g class="moon"><circle cx="${moon}" cy="108" r="148" fill="url(#halo)"/>
    <circle cx="${moon}" cy="108" r="24" fill="#f3f6ff"/></g>
    <path fill="#d0edf2" opacity=".25" d="M68 140q53-9 101-5 23-10 63-3l75 6zM187 157q67-11 83-4 66-2 90 6z"/>
    <path fill="#405775" d="M0 163l63 22 42-24 56 45 25-9 40 20 87-60 84 33v148H0z"/>
    <path fill="#2c495e" d="M0 186l104 26 45 24 62-7 92-29 87-3v146H0z"/>`;
  const far = many(42, i => spruce(i*10, horizon, 34+rand(i)*27+Math.abs(i-20)*1.7, "#203e50"))
    + many(28, i => spruce(i*15, horizon+6, 20+rand(i+2)*36+Math.abs(i-13)*(open?2:8), "#132f3a"))
    + (open ? "" : woods(pick => many(10, i => spruce([10,40,62,98,120,292,317,342,376,398][i]!, horizon+24,
        142+rand(i+14)*91+(i===0||i===9?124:0), pick("#0b2229","#33352a")))));
  const motes = ash ? "" : many(12, i => `<g class="mote" style="animation-delay:-${i*1.23}s"><circle cx="${rand(i+32)*380}" cy="${241+rand(i+85)*133}" r="1.5" fill="#daffae"/></g>`);
  const ground = woods(pick => `<path fill="${pick(t === "ridge" ? "#1c2730" : "#10241f", t === "ridge" ? "#4c4a48" : "#5d4a2b", "#1d1c1f")}" d="M-10 ${horizon + 8}Q195 ${horizon - 14} 400 ${horizon + 8}V490H-10z"/>`) + `
    <ellipse cx="195" cy="353" rx="200" ry="145" fill="url(#pool)"/>
    ${many(108, i => `<path stroke="${i%3 ? "#070f18" : "#a9dcc2"}" opacity=".17" stroke-width="${1+rand(i)*2}" stroke-linecap="round" d="M${rand(i)*390} ${317+rand(i+55)*162}l${3+rand(i+8)*12} -1"/>`)}`;
  const backs = (pick: (dark: string, warm: string, burnt?: string) => string): Record<string, string> => ({
    pines: ([[34, 34], [352, 40]] as const).map(([x, w]) => `<path fill="${pick("#14201d", "#4a3525")}" d="M${x - w / 2} -10h${w}l8 356q-${w / 2 + 8} 10-${w + 16} 0z"/><path stroke="${pick("#0d1614", "#2f2118")}" stroke-width="2" fill="none" d="M${x - 6} 20v60M${x + 5} 90v80M${x - 8} 180v70M${x + 4} 260v60"/>`).join(""),
    birch: ([[26, 20], [74, 13], [322, 14], [368, 21]] as const).map(([x, w], k) => `<path fill="${pick("#5e6b69", "#d9cdb4", "#3a3a3d")}" d="M${x - w / 2} -10h${w}l3 ${342 + k % 2 * 8}h-${w + 6}z"/>${many(9, i => `<path stroke="${pick("#1d2827", "#3d332a")}" stroke-width="3" d="M${x - w / 2 + rand(i + k) * 4} ${14 + i * 36 + k * 7}h${w * .55}"/>`)}`).join(""),
    meadow: "",
    river: `<path fill="${pick("#173a4d", "#2c5a6c", "#20282e")}" d="M-10 316Q100 300 210 312T400 306V338Q300 330 200 344T-10 348z"/>${many(16, i => `<path stroke="${pick("#4e8aa3", i % 3 ? "#8fc0cf" : "#ffc278")}" stroke-width="1.6" stroke-linecap="round" d="M${rand(i) * 380} ${318 + rand(i + 30) * 20}h${10 + rand(i + 60) * 22}"/>`)}${rock(44, 352, 20, pick("#26343a", "#59605c"), pick("#3a4b52", "#8c8a7a"))}${rock(352, 350, 25, pick("#26343a", "#59605c"), pick("#3a4b52", "#8c8a7a"))}`,
    barn: `<path fill="${pick("#2c1a18", "#6b3325", "#232022")}" d="M8 342V196L92 132l84 64v146z"/><path stroke="${pick("#1f1210", "#4d231a")}" stroke-width="2" d="M28 182v160M50 166v176M134 166v176M156 182v160"/><path fill="none" stroke="${pick("#402622", "#94503a")}" stroke-width="7" stroke-linejoin="round" d="M-2 204L92 130l94 74"/><path fill="#0b0807" d="M58 342V228h68v114z"/>${has("lantern") ? '<path fill="#ffbe4d" opacity=".28" d="M58 342V228h68v114z"/>' : ""}`,
    ridge: `<path fill="${pick("#202d38", "#4a4a4c")}" d="M-10 330L40 214l34 40 26-22 44 100z"/><path fill="${pick("#2b3b48", "#6f6860")}" d="M40 214l34 40-18 30-26-18z"/><path fill="${pick("#1b2731", "#434447")}" d="M280 332l42-84 24 30 54-44v100z"/>` + many(c.distant, i => `<circle cx="${130 + i * 17}" cy="${306 - i % 3 * 5}" r="2.4" fill="#ffbe4d"/><circle cx="${130 + i * 17}" cy="${306 - i % 3 * 5}" r="9" fill="url(#light)"/>`) });
  // Ground with no name of its own has nothing behind it.
  const back = woods(pick => backs(pick)[t] ?? "");
  // Overhanging boughs frame the sky, leaving the moonlit pass open.
  const canopy = t === "pines" || t === "birch" ? [0,390].map((x, side) =>
    `<g transform="translate(${x} ${side*24}) scale(${side?-1:1} 1)">
      ${many(3, i => `<g transform="translate(0 ${i*64-9}) scale(${1.1-i*.25})">
        <path fill="#09191e" d="M0 0Q68 37 153 36L91 39 122 58Q76 42 0 24Z"/>
        ${many(11,j => `<path transform="translate(${j*12} ${14+Math.sqrt(j)*7}) rotate(${rand(i*20+j+side)*22-14})" fill="${j%2?"#081a20":"#0d2227"}" d="${t==="birch"?"M0 0Q23-3 26 19Q3 20 0 0":"M0-3Q26 3 40 21L22 14 33 27 14 18 20 33Q-1 18 0-3"}"/>`)}
      </g>`)}
    </g>`).join("") : "";
  const stumps = t === "birch" ? woods(pick => ([[112, 342], [268, 338], [306, 362]] as const).map(([x, y]) => `<path fill="${pick("#2a2a24", "#5b4430")}" d="M${x - 15} ${y}l-4 24h38l-4-24z"/><ellipse cx="${x}" cy="${y}" rx="15" ry="5" fill="${pick("#4a493d", "#a5835a")}"/><path fill="${pick("#10241f", "#5d4a2b")}" d="M${x - 4} ${y - 3}q6 9 12 0l-2 18q-5 3-8-1z"/>`).join("")) : "";
  // A fire pit is a ring of stones: the far ones behind the fire, the near ones in front of it.
  const stones = (front: boolean) => has("fire pit") ? (front ? [[137, 424], [163, 435], [195, 439], [228, 435], [254, 424]] as const : [[142, 402], [170, 393], [221, 393], [249, 402]] as const).map(([x, y], i) => rock(x, y + 6, 13 * [1, .82, 1.12, .9, 1.04][i]!, pick("#3b474c", "#6b5546"), pick("#59686e", "#e6a66c"))).join("") : "";
  // Dry wood lies where it fell, near the fire: one log on its side for each that could feed it.
  const wood = LOGS.slice(0, c.logs).map(([x, y, turn]) => `<g transform="translate(${x} ${y}) rotate(${(turn * 57.3).toFixed(1)})">
    <ellipse cy="8" rx="25" ry="4.5" fill="#06100f" opacity=".5"/><rect x="-22" y="-6.5" width="44" height="13" rx="6.5" fill="${pick("#5c3f2b", "#9c6a42")}" stroke="${pick("#221710", "#4f3320")}" stroke-width="2"/>
    <path d="M-15 -2h22M-9 3h19" stroke="${pick("#2c1e14", "#6e4a2d")}" stroke-width="1.3" stroke-linecap="round"/>
    <ellipse cx="20" rx="4.6" ry="6.4" fill="${pick("#8a6a4c", "#e0b07a")}" stroke="${pick("#221710", "#4f3320")}" stroke-width="1.5"/><ellipse cx="20" rx="1.8" ry="2.6" fill="none" stroke="${pick("#5e4632", "#a5764a")}"/></g>`).join("");
  // Each log leaves a little charcoal and wears a trail to the woodpile.
  const wear = Math.min(c.tended || 0, 16);
  const history = !wear ? "" : `<g class="worn">
    <path d="M213 433Q248 458 313 428" fill="none" stroke="${pick("#665646","#cb9256")}" stroke-width="${6+wear}" stroke-linecap="round" opacity="${.08+wear*.022}"/>
    ${many(wear*2, i => `<ellipse cx="${235+rand(i+72)*65}" cy="${438+rand(i+53)*12}" rx="${2+rand(i)*5}" ry="1.6" fill="${pick("#645342","#e2ad74")}" opacity=".45"/>`)}
    ${has("fire pit") ? `<ellipse cx="195" cy="420" rx="${39+wear}" ry="${13+wear*.6}" fill="#1d120f" opacity=".62"/>
    ${many(wear*3,i => `<ellipse cx="${195+Math.cos(i*2.4)*(40+rand(i)*17)}" cy="${420+Math.sin(i*2.4)*(14+rand(i)*8)}" rx="${1+rand(i)*3}" ry="1.7" fill="#231512" opacity=".7"/>`)}` : ""}
  </g>`;
  const pit = c.fire === "embers" || c.fire === "cold" ? coals(195,418,1,c.fire === "embers",true) : has("fire pit") ? `<path stroke="#2a1a10" stroke-width="15" stroke-linecap="round" d="M163 424l64-16M164 408l62 18"/><path stroke="${lit ? "#7a4526" : "#4b3526"}" stroke-width="9" stroke-linecap="round" d="M163 422l64-16M164 406l62 18"/>` : "";
  // Kindling laid and waiting: a small cone of pale twigs over the pit, for a spark.
  const laid = c.laid && !c.fire ? `<g stroke="#a98f78" stroke-width="3" stroke-linecap="round">${many(7, i => { const a = (i/7)*Math.PI*2, x = 195+Math.cos(a)*15, y = 421+Math.sin(a)*5; return `<path d="M${x.toFixed(1)} ${y.toFixed(1)}L${(195+Math.cos(a)*2).toFixed(1)} 396"/>`; })}</g>` : "";
  // A fire just lit is small and smoky: low flames on a few twigs, catching.
  const steady = c.fire === "burning", catching = c.fire === "kindling";
  const pool = lit ? `<ellipse cx="195" cy="408" rx="${catching ? 98 : steady ? 126 : 185}" ry="${catching ? 34 : steady ? 44 : 62}" fill="url(#light)"/>` : "";
  const smoke = catching ? many(5, i => `<circle class="smoke" style="animation-delay:-${i*.68}s" cx="${183+i*6}" cy="392" r="${15+i%3*4}" fill="url(#smoke)"/>`) : "";
  const fire = lit ? `${smoke}<g class="landscape" transform="translate(195 418) scale(${catching ? .3 : steady ? .42 : .68}) translate(-195 -418)"><ellipse cx="195" cy="429" rx="53" ry="8" fill="#291914" opacity=".5"/>
    <circle class="glow" cx="195" cy="388" r="99" fill="url(#light)"/>${flame(174, 416, 2.1)}${flame(219, 417, 1.9)}${flame(195, 418, 3.5)}${many(catching ? 5 : steady ? 2 : 12, i => `<circle class="ember" style="animation-delay:${-i * .7}s;--x:${rand(i) * 80 - 40}px" cx="${178 + rand(i + 4) * 34}" cy="360" r="1.8" fill="#ffcf7a"/>`)}</g>` : "";
  const burnt = ash ? many(26, i => `<path stroke="#0c0c0e" stroke-width="2" d="M${rand(i) * 390} ${352 + rand(i + 12) * 120}l${rand(i + 5) * 8 - 4} -${6 + rand(i + 8) * 14}"/>`) + many(12, i => `<circle cx="${30 + rand(i + 3) * 330}" cy="${360 + rand(i + 33) * 100}" r="1.8" fill="#f0592b" opacity=".8"/>`) + `<g transform="translate(195 400) scale(3.4)">${[-32, 2, 34].map((x, i) => `<circle class="smoke" style="animation-delay:${i * 1.1}s" cx="${x}" r="18" fill="url(#smoke)"/>`).join("")}</g>` : "";
  const layer = (name: string, art: string) => art ? `<g data-layer="${name}">${art}</g>` : "";
  // An unfed fire's warning: its coals flare and smoke, and sparks blow out of the pit, farther as the escape nears, until
  // their glow catches the forest's edge. The fire leaves along the ground, a smouldering line with flames following it out.
  const danger = c.urgency === null ? "" : `<defs><radialGradient id="embers"><stop stop-color="#ff7a24" stop-opacity=".75"/><stop offset=".45" stop-color="#ff5a10" stop-opacity=".3"/><stop offset="1" stop-color="#ff5a10" stop-opacity="0"/></radialGradient></defs><g class="flare"><ellipse cx="195" cy="414" rx="82" ry="33" fill="url(#embers)"/><ellipse cx="195" cy="408" rx="46" ry="26" fill="url(#light)"/></g>${many(6, i => `<circle class="plume" style="animation-delay:-${(i*.7).toFixed(1)}s" cx="${184+i%3*11}" cy="398" r="${15+i%3*3}" fill="url(#smoke)"/>`)}${[-1,1].map(side => `<ellipse cx="${195+side*168}" cy="372" rx="85" ry="48" fill="url(#embers)" opacity="${(.84*edgeGlow(c.urgency!)).toFixed(2)}"/>`).join("")}${creep(c.urgency, t).map(({x, y, heat, flame:size}, i) => `<g transform="translate(${x.toFixed(1)} ${y.toFixed(1)})"><ellipse rx="12" ry="4" fill="#090608" opacity=".6"/><g class="smoulder" style="animation-delay:-${(i%7*.3).toFixed(1)}s"><ellipse rx="15" ry="6" fill="url(#embers)" opacity="${heat.toFixed(2)}"/><ellipse rx="4.5" ry="1.2" fill="#ffb14a" opacity="${heat.toFixed(2)}"/></g>${size ? flame(0, 1, size*.62) : ""}</g>`).join("")}${many(Math.round(16+18*c.urgency!), i => {
    const side = i%2 ? 1 : -1;
    return `<circle class="stray" style="--dx:${Math.round(side*(90+rand(i+60)*75)*carried(c.urgency!))}px;--dy:${-Math.round(40+rand(i+61)*100)}px;animation-delay:-${(rand(i+62)*3).toFixed(2)}s" cx="195" cy="408" r="${(1.6+rand(i+63)*1.2).toFixed(1)}" fill="${i%3 ? "#ffb347" : "#ffe08a"}"/>`;
  })}`;
  // A doused fire: fireflies rise out of the grass and wander, each on its own beat.
  const fireflies = c.doused ? many(14, i => `<g class="firefly" style="--dx:${Math.round(rand(i+40)*60-30)}px;--dy:${-40-Math.round(rand(i+41)*50)}px;animation-delay:-${(rand(i+42)*6).toFixed(2)}s,-${(rand(i+43)*3).toFixed(2)}s">
    <circle cx="${Math.round(40+rand(i+44)*310)}" cy="${Math.round(340+rand(i+45)*120)}" r="6" fill="url(#firefly)"/><circle cx="${Math.round(40+rand(i+44)*310)}" cy="${Math.round(340+rand(i+45)*120)}" r="1.6" fill="#f2ffcf"/></g>`) : "";
  return `${reach}<g class="backdrop">
    <g class="landscape"><rect width="390" height="480" fill="url(#night)"/>${stars}<g data-layer="sky">${c.aurora && !ash ? curtains(c.aurora) : ""}</g>${sky}${far}</g>
    ${layer("trees", t === "river" || t === "ridge" ? "" : back)}<g class="landscape">${ground}</g>${layer("terrain", (t === "river" || t === "ridge" ? back : "") + canopy + stumps)}<g class="landscape">${motes}</g></g>
    ${pool}${lit ? `<circle class="landscape" cx="195" cy="372" r="${steady ? 124 : 170}" fill="url(#light)" opacity="${catching ? .38 : steady ? .5 : .7}"/>` : ""}
    <g class="${lit && was && freshFire(c, was) ? "new" : ""}">${layer("trail", history)}
      ${layer("stones", stones(false))}${layer("pit", pit + laid)}${fire}${layer("rim", stones(true))}
      ${layer("wood", wood)}${lit ? `<g transform="translate(195 392) scale(2.4)">${[-34, -14, 6, 22, 38].map(x => `<circle class="spark" style="--x:${x}px" cy="-12" r="2" fill="#ffd98a"/>`).join("")}</g>` : ""}</g>
    ${layer("danger", danger)}${layer("fireflies", fireflies)}<g data-layer="foreground">${burnt}
    </g><g data-layer="fronds">${[0,390].map(x => `<path transform="translate(${x} 480) scale(${x?-1:1} 1)" fill="#06151a" d="M0 0v-76q17 15 16 39 5-29 26-32-3 23-17 36 23-12 36-9-6 16-25 23 24-6 45 1-14 6-22 7L102 0Z"/>`).join("")}</g>
    ${blooms(c,opening,null).map(([x,y]) => `<g class="arrival" transform="translate(${x} ${y}) scale(.75) rotate(${blossom(opening!.spell).turn})">${petalRing(opening!.spell, 0)}</g>`).join("")}
    ${glints(c,was,opening?.spell,spiritHome(c)).map(([x,y,r,delay,color="#c9f7a0"]) => `<circle class="glint" style="animation-delay:${delay}s" cx="${x}" cy="${y}" r="${r}" fill="${color}"/>`).join("")}${!c.fire || was && was.mark === c.mark && !was.fire ? patches(c, !!c.fire) : ""}${lichen(c.name, c.lichen, c.threads, was && was.mark === c.mark && was.lichen !== c.lichen ? was.lichen : undefined,
      opening?.things.includes("lichen") ? opening.spell : undefined, ash ? undefined : c.aurora)}`;
}

// Petals open one after another from the given delay, around a seed.
function petalRing(spell: Sprig, delay: number) {
  const {petal, petals, radius} = blossom(spell);
  return many(petals,i=>`<g transform="rotate(${360*i/petals})"><g class="petal" style="--delay:${delay+30*i}ms">
    <path d="${petalPath(radius)}" fill="${petal}" fill-opacity=".76" stroke="${petal}" stroke-width=".65"/>
    <path d="M0 -2L0 -${radius-2}" stroke="#fff6ce" stroke-width=".65"/></g></g>`) +
    `<circle r="4.6" fill="#633e34" stroke="#fff1b8"/><circle r="2" fill="#ffd278"/>`;
}

// Original vector botanical plate, 64 × 76. Relatives share stem, foliage and curl.
// The blossom belongs to the expression. Keep player text out of the SVG.
function sprig([stem, flower]: Sprig) {
  const {leaf, petal, turn} = blossom([stem, flower]);
  const bend = stem % 2 ? 1 : -1, reach=12+stem%7, pairs=3+stem%3;
  const frond = many(pairs, i => [-1,1].map(side=>{
    const y=61-32*i/pairs+(side>0?3:0), length=side*(reach-i*1.2);
    const x=bend*4*Math.sin((68-y)/15);
    return `<g transform="translate(${x} ${y})">
      <path d="M0 0Q${length*.3} -11 ${length} -10Q${length*.8} -1 0 0Z" fill="${leaf}" opacity="${.62+i*.08}"/>
      <path d="M0 0Q${length*.3} -4 ${length*.77} -8" fill="none" stroke="#e7f9ce" stroke-width=".65"/></g>`;
  }).join(""));
  return `<svg class="sprig" aria-hidden="true" viewBox="0 0 64 76"><g transform="translate(32 0)">
    <path d="M0 72Q${11*bend} 43 0 20" fill="none" stroke="#d4ddad" stroke-width="1.6" stroke-linecap="round"/>
    ${frond}<g transform="translate(0 18) rotate(${turn})">${petalRing([stem, flower], 220)}</g>
    ${stem===flower?"":`<path d="M${bend*5} 49Q${bend*23} 41 ${bend*21} 26" fill="none" stroke="${leaf}" stroke-width="1.4"/>
      <circle cx="${bend*21}" cy="25" r="4" fill="${petal}" stroke="#ffe9c5"/>`}
  </g></svg>`;
}
