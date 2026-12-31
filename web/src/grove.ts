// A single 390 × 480 stage, bottom aligned like the vector fallback.
// The forest's map is a layer of the same stage, so it shares the paper and the firelight,
// and a visitor comes down out of it into their campsite.
import { Application, BlurFilter, Container, Graphics, GraphicsContext, GraphicsPath, Sprite as PixiImage, Texture, isWebGLSupported } from "./pixi.min.mjs";
import { $ } from "./dom.ts";
import { camera, FOOT, MID, REACH } from "./camera.ts";
import { nursery } from "./canopy.ts";
import { paperFilter } from "./procedural.ts";
import { watercolor } from "./watercolor.ts";
import { CREEP_STEPS, blooms, blossom, carried, creep, edgeGlow, glints, petalPath, rand } from "./campsite-model.ts";
import type { Kit } from "./watercolor.ts";
import type { Creep, Model, Opening, Point } from "./campsite-model.ts";
import type { Sprig } from "./contract.ts";
import type { Cues } from "./campsite.ts";
import { ALARM, auroras, contour, curve, framing, frontOf, HEARTH, PITH_AT, REACHING, type Sheet } from "./rings.ts";
import { hue, WIND } from "./woods.ts";

type Glints = ReturnType<typeof glints>;

export async function createGrove(fallback: (error: unknown) => void) {
  if (!isWebGLSupported()) throw Error("WebGL unavailable");
  const resolution = () => Math.min(2, devicePixelRatio);
  const app = new Application();
  await app.init({width:390, height:480, resolution:resolution(),
    preference:"webgl", antialias:true, autoStart:false, backgroundAlpha:0});
  const canvas = app.canvas;
  canvas.id = "grove";
  canvas.setAttribute("aria-hidden", "true");
  const textures = new Set<Texture>();
  app.ticker.maxFPS = 40;
  const stage = app.stage.addChild(new Container());
  const paper = paperFilter();
  // The camp is framed by the page and the map by #view, which it never leaves.
  const camp = stage.addChild(new Container()), pane = stage.addChild(new Container()), chart = pane.addChild(new Container());
  const sill = stage.addChild(new Graphics());
  pane.mask = sill;
  // The canvas is clear so the map can lie straight on the page. The camp brings its own night.
  const ground = camp.addChild(new Graphics());
  const group = (parent=camp) => parent.addChild(new Container());
  const backdrop = group();
  backdrop.pivot.set(195,480);
  backdrop.position.set(195,480);
  const mountains = group(backdrop), stars = group(backdrop), mist = group(backdrop);
  const light = group(), roots = group(), rear = group(), flames = group(), sparks = group();
  const front = group(), effects = group(), spirit = group(), cargo = group(), firelit = group();
  const {sin, cos, PI} = Math;
  let seed = 23;
  function random() {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  function addImage(layer: Container, texture: Texture, x: number, y: number, w: number, h: number, tint=0xffffff) {
    const s = layer.addChild(new PixiImage(texture));
    s.anchor.set(.5); s.position.set(x,y); s.width = w; s.height = h; s.tint = tint;
    return s;
  }
  // Generate texture art once. No network assets or per-frame canvas uploads.
  function paint(w: number,h: number,fn: (g: CanvasRenderingContext2D) => void) {
    const canvas = document.createElement("canvas");
    canvas.width = 2*w; canvas.height = 2*h;
    const ctx = canvas.getContext("2d")!;
    ctx.scale(2,2);
    fn(ctx);
    const texture = Texture.from(canvas);
    textures.add(texture);
    texture.once("destroy", () => textures.delete(texture));
    return texture;
  }
  const glow = paint(96,96, g => {
    const fade = g.createRadialGradient(48,48,0,48,48,48);
    ["#fff","#ffffffad","#ffffff52","#ffffff18","#ffffff00"].forEach((v,i)=>fade.addColorStop(i/4,v));
    g.fillStyle = fade; g.fillRect(0,0,96,96);
  });
  const point = paint(8,8,g => { g.fillStyle="#fff"; g.beginPath(); g.arc(4,4,3.8,0,2*PI); g.fill(); });
  function shine(layer: Container,x: number,y: number,w: number,h: number,color: number,alpha=1) {
    const s = addImage(layer,glow,x,y,w,h,color);
    s.alpha = alpha; s.blendMode = "add";
    return s;
  }
  const starsInSky = Array.from({length:180},(_,i)=>{
    const r=i%7===0?2.4:1.35;
    return addImage(stars,point,195+(random()-.5)*1000,random()*171,r,r,0xfff7de);
  });
  const mists = Array.from({length:7},(_,i)=>
    shine(mist,0,235+i*10,420+random()*200,26+random()*46,0x9cbeff,.18));
  const embers=shine(light,195,414,215,54,0xff3d08);
  const pool=shine(light,195,414,470,144,0xff9e32);
  const bloom=shine(light,195,375,340,325,0xff7021);
  const heat=shine(light,195,390,142,148,0xff7c18);
  const tongues = flames.addChild(new Graphics());
  flames.position.set(195,412);
  const cinders = Array.from({length:36},(_,i)=>
    addImage(sparks,point,0,0,1.6+random()*2,3+random()*3,i%2?0xffc44e:0xfff3a3));
  // An unfed fire's warning: its coals flare and smoke, and sparks blow out of the pit, farther as the escape nears,
  // until their glow catches the forest's edge. Safe embers show none of it.
  const flare = [shine(light,195,412,150,62,0xff5a14,0), shine(light,195,398,84,74,0xffa040,0)] as const;
  const edges = [-1,1].map(side=>shine(sparks,195+side*168,372,1,1,0xff7a24,0));
  // The fire leaving its hearth: a scorched, smouldering line creeping through the grass, and flames following it out.
  const trail = Array.from({length:2*CREEP_STEPS},() => ({
    scorch:addImage(sparks,glow,0,0,24,9,0x090608), heat:shine(sparks,0,0,30,13,0xff5a10,0), core:addImage(sparks,point,0,0,9,2.4,0xffb14a)
  }));
  const licks = sparks.addChild(new Graphics());
  let crept: readonly Creep[] = [], creptTo: string | undefined;
  const strays = Array.from({length:42},(_,i)=>{
    const size=2.2+random()*2;
    return {s:addImage(sparks,point,0,0,size,size,i%3?0xffb347:0xffe08a), halo:shine(sparks,0,0,size*5,size*5,0xff8a2a,0),
      side:i%2 ? 1 : -1, reach:.6+random()*.4, lift:30+random()*110, speed:.18+random()*.16, phase:random()};
  });
  // Firelight over everything near the fire, stones, ferns, trunks and spirit alike: the night pressed in at the edges
  // (multiplied, so it only darkens) and a warm cast laid over what the fire can reach, both growing with the fire.
  // The lit circle is an eighth of the texture, so even the smallest fire's night still reaches past every edge.
  const vignette = paint(256,256, g => {
    g.fillStyle = "#737c9c"; g.fillRect(0,0,256,256);
    const fade = g.createRadialGradient(128,128,0,128,128,32);
    fade.addColorStop(0,"#ffffff"); fade.addColorStop(.45,"#f6eef0"); fade.addColorStop(1,"#737c9c");
    g.fillStyle = fade; g.fillRect(0,0,256,256);
    // Firelight stops at the treetops. Above them the sky keeps its own light, and the moon stays bright.
    const sky = g.createLinearGradient(0,105,0,119);
    sky.addColorStop(0,"#ffffff"); sky.addColorStop(1,"#ffffff00");
    g.fillStyle = sky; g.fillRect(0,0,256,119);
  });
  const night = addImage(firelit,vignette,195,404,2400,2000);
  night.blendMode = "multiply";
  const cast = shine(firelit,195,398,330,220,0xff8a3c,0);
  const painting = watercolor({
    mountains, rear, front, cargo, spirit, addImage, shine, point, paint
  });

  const survey = forestChart(chart, addImage, shine, point);
  const atmosphere = campEffects(effects, addImage, shine, point);
  const echo = memoryPulse(roots, effects, shine);
  stage.filters = [paper];
  stars.alpha = .24;
  mist.alpha = .48;
  let c: Model, cues: Cues, visible = false, burst = 0, time = 0, destroyed = false;
  function frame(ticker: {readonly deltaMS: number}) {
    const dt = cues.reduced ? 0 : Math.min(.06,ticker.deltaMS/1000);
    time += dt;
    const t = cues.reduced ? 0 : time, level = c.fire;
    camp.visible = cues.near && !cues.first;
    survey.animate(t, dt, cues);
    if (!camp.visible) return;
    // Kindling is lit but small: low flames, more smoke, heat between embers and a steady fire.
    const hot=level==="blazing", catching=level==="kindling", burning=hot||catching||level==="burning", low=level==="embers";
    const power = hot ? 1 : catching ? .45 : burning ? .64 : low ? .16 : 0;
    burst=Math.max(0,burst-dt*1.25);
    const pulse=power*(.91+sin(t*11)*.06+sin(t*7.1)*.045+sin(t*23)*.026)+burst*.34;
    const danger=c.urgency;
    atmosphere.animate(t,low || catching || danger !== null,catching,danger !== null,cues.reduced,c.doused);
    painting.animate(t,c,cues,pulse);
    // Under reduced motion the canvas is drawn only when something changes; a change still settling keeps it drawing until it has.
    if (cues.reduced && !painting.busy()) app.stop();
    echo(spirit, cues.echo, cues.reduced);

    starsInSky.forEach((s,i)=>s.alpha=.52+.4*sin(i*19+t*(1+i%3*.4)));
    mists.forEach((s,i)=>s.x=-240+i*145+sin(t*.16+i*5)*55);

    // Once the flames die down, keep the light close to the coals.
    embers.alpha=pulse*(low ? 2.6 : .83);
    pool.alpha=low ? 0 : pulse*.74;
    bloom.alpha=low ? 0 : pulse*.44;
    heat.alpha=pulse*.86;
    bloom.x=195+sin(t*5)*6; heat.y=389-9*pulse;
    // The lit circle widens with the fire and flickers with it; with no fire the moonlit night stays as it was.
    const reach=.45+.75*Math.min(1,pulse);
    night.visible=power>0;
    night.alpha=Math.min(.85,power*1.6);
    night.setSize(2400*reach,1700*reach);
    cast.alpha=pulse*.5;
    cast.setSize(420*reach,280*reach);
    flames.visible=burning;
    if(burning) {
      const size=.73;
      flames.scale.set(((hot?1:catching?.5:.71)+burst*.1)*size,((hot?1:catching?.4:.6)+burst*.17)*size);
      tongues.clear();
      // Bent cubic silhouettes share a base, with independently moving tips.
      for(const [x,w,height,phase,color] of [
        [-19,26,73,1,0xe94719],[18,26,83,3,0xff601a],[0,31,113,5,0xff9326],
        [-10,23,69,2,0xffbf34],[11,20,57,4,0xffdd49],[0,18,44,0,0xfff6b5]
      ] as const) {
        const f=t*5+phase, h=height*(1+sin(f)*.084+cos(2.8*f)*.034);
        // Narrow translucent washes split into wisps above the coals.
        const sway=sin(f*.78)*9, tip=x+sway+cos(f*1.4)*7;
        const a=w*.85;
        tongues.moveTo(x-a,3)
          .bezierCurveTo(x-a*1.3,-h*.38,x+sway+5,-h*.39,tip,-h)
          .bezierCurveTo(x+sway+9,-h*.78,x+a*.64,-h*.52,x+a,-h*.29)
          .quadraticCurveTo(x+a*1.35,9,x-a,3).fill({color,alpha:.68});
      }
    }
    cinders.forEach((s,i)=>{
      const u=(t*(.4+i%5*.063)+i*.618)%1;
      s.visible=i<(hot?24:catching?6:burning?10:low?3:0)+burst*12;
      if(!s.visible)return;
      s.position.set(195+sin(i*17)*(20+u*38)+sin(t*3+i)*8,404-u*(low?42:148+i%7*8));
      s.rotation=.4*sin(t*3+i);s.alpha=sin(PI*u)*(low? .48:.94)*.64;
    });
    flare.forEach((s,i)=>{
      s.alpha=danger===null ? 0 : (i ? .75 : .9)*(cues.reduced ? 1 : .82+.12*sin(t*3.1+i)+.06*sin(t*8.3));
    });
    const count=danger===null ? 0 : Math.round(16+20*danger), far=carried(danger ?? 0);
    strays.forEach(({s,halo,side,reach,lift,speed,phase},i)=>{
      s.visible=halo.visible=i<count;
      if(!s.visible) return;
      // Out of the pit, then carried sideways and up on the draught, fading out no farther than the danger has come.
      const u=cues.reduced ? (phase*.8+.1) : (t*speed+phase)%1, gust=cues.reduced ? 0 : sin(t*2.3+i)*10;
      s.position.set(195+side*(165*far*reach*u)+gust*u*far,408-lift*u*(1.3-u*.5)-16*sin(PI*u));
      halo.position.copyFrom(s.position);
      s.alpha=(cues.reduced ? .9 : sin(PI*u)**.5)*(.85+.15*(danger ?? 0));
      halo.alpha=s.alpha*.45;
    });
    edges.forEach((e,i)=>{
      if(danger===null) { e.alpha=0; return; }
      // The glow climbs the trunks as the escape nears.
      e.alpha=.84*edgeGlow(danger)*(cues.reduced ? 1 : .82+.18*sin(t*6.3+i*2));
      e.setSize(170+70*danger,170+190*danger); e.y=378-40*danger;
    });
    const going=danger+c.terrain;
    if(going!==creptTo) { crept=creep(danger,c.terrain); creptTo=going; }
    trail.forEach(({scorch,heat,core},i)=>{
      const at=crept[i];
      scorch.visible=heat.visible=core.visible=!!at;
      if(!at) return;
      const beat=cues.reduced ? 1 : .8+.2*sin(t*(2.4+i%5*.4)+i);
      for(const s of [scorch,heat,core]) s.position.set(at.x,at.y);
      scorch.alpha=.75; heat.alpha=at.heat*.95*beat; core.alpha=at.heat*beat;
    });
    licks.clear();
    crept.forEach(({x,y,flame},i)=>{
      if(!flame) return;
      const h=24*flame*(1+.14*sin(t*8+i)), w=6*flame, tip=x+3*sin(t*5+i*2);
      for(const [k,color] of [[1,0xff6a1e],[.55,0xffd868]] as const)
        licks.moveTo(x-w*k,y+1).bezierCurveTo(x-w*k*1.3,y-h*k*.45,x,y-h*k*.5,tip,y-h*k)
          .bezierCurveTo(x+w*k*.6,y-h*k*.6,x+w*k*1.4,y-h*k*.3,x+w*k,y+1).quadraticCurveTo(x,y+3,x-w*k,y+1).fill({color,alpha:.88});
    });
  }

  function sync() {
    app.stop();
    if (!visible || !c || destroyed) return;
    if (cues.reduced) burst = 0;
    frame({deltaMS:0});
    app.render();
    if (!cues.reduced || painting.busy()) app.start();
  }

  function resize() {
    const {clientWidth:w,clientHeight:h} = canvas;
    if (!w || !h || destroyed) return;
    app.renderer.resize(w,h,resolution());
    const at = camera(), up = at.tall+480-FOOT;
    painting.resize(up,at);
    if (c) painting.select(c);
    ground.clear().rect(MID-REACH,480-up,2*REACH,at.high/at.scale+60).fill(0x061127);
    backdrop.scale.set(Math.max(1,up/480));
    camp.scale.set(at.scale);
    camp.position.set(at.x-MID*at.scale,at.foot-FOOT*at.scale);
    const unit = at.width/390;
    survey.fit(at.height/unit);
    pane.scale.set(unit);
    pane.position.set(at.left,at.foot-480*unit);
    sill.clear().rect(at.left,at.top,at.width,at.height).fill(0xffffff);
    sync();
  }
  function onResize() {
    try { resize(); } catch(error) { fallback(error); }
  }
  const observer = new ResizeObserver(onResize);
  observer.observe(canvas);
  observer.observe($("view"));
  // Moving between displays can leave the CSS size unchanged. Watch the
  // actual density even above the cap, so a later move back is detected.
  let density: MediaQueryList;
  function watchDensity() {
    if (destroyed) return;
    density = matchMedia(`(resolution: ${devicePixelRatio}dppx)`);
    density.addEventListener("change", watchDensity, {once:true});
    if (app.renderer.resolution !== resolution()) onResize();
  }
  watchDensity();
  function contextLost() { fallback("WebGL context lost"); }
  canvas.addEventListener("webglcontextlost", contextLost);
  app.ticker.add(frame);
  return {
    canvas,
    paint(place: Model, was?: Model | null, opening?: Opening | null) {
      c = place;
      painting.select(c);
      const near = [spirit.x, spirit.y] as const;
      atmosphere.select(glints(c,was,opening?.spell,near),time,blooms(c,opening,near),opening?.spell);
      burst = was && c.fed > was.fed && (c.fire === "blazing" || c.fire === "kindling") ? 1 : 0;
    },
    survey(sheet: Sheet | null) {
      if (sheet !== survey.sheet) survey.show(sheet);
    },
    update(state: Cues, shown: boolean) {
      cues = state;
      visible = shown;
      if (shown && (canvas.clientWidth !== app.screen.width || canvas.clientHeight !== app.screen.height ||
                    app.renderer.resolution !== resolution())) resize();
      else sync();
    },
    destroy() {
      destroyed = true;
      observer.disconnect();
      density.removeEventListener("change", watchDensity);
      canvas.removeEventListener("webglcontextlost", contextLost);
      survey.release();
      app.destroy(false, {children:true});
      atmosphere.release();
      for (const texture of textures) texture.destroy(true);
    }
  };
}

// The map from rings.ts: woodland at night from above. The ground and what stands on it come painted. The trees are
// laid down here, each a stamped crown over its shadow, and so is the firelight on them, which moves with its fire.
// What else moves is fire and what fire makes, and the sky's answer to a spell spoken at three campsites, one ribbon
// of light rippling over all of them in the spell's colour: the fires people are keeping and their threads of smoke, a mote
// passing now and then from one fire to another, and the mark of the campsite this visitor has come to. The first
// time it is seen it grows outward from the first spark, ring by ring,
// and each fire that ended a forest shows again for a moment as the growth passes it.
function forestChart(chart: Container, addImage: Kit["addImage"], shine: Kit["shine"], point: Texture) {
  const chance = (n: number) => { const x = Math.sin(n*127.1+311.7)*43758.5453; return x-Math.floor(x); };
  const grower = nursery();
  const ground = chart.addChild(new PixiImage()), canopy = chart.addChild(grower.bed(390,480,false)), over = chart.addChild(new PixiImage());
  const firelight = chart.addChild(grower.bed(390,480,true)), wash = chart.addChild(new PixiImage()), painted = [ground,over,wash];
  // How strongly each crown is lit when its fire burns steadily.
  let glowing: number[] = [];
  const unpaint = () => { for (const layer of painted) { const old = layer.texture; layer.texture = Texture.EMPTY; if (old !== Texture.EMPTY) old.destroy(true); } };
  const flares = chart.addChild(new Container()), glare = chart.addChild(new Container());
  const smoke = chart.addChild(new Container()), steam = chart.addChild(new Container()), quenched = chart.addChild(new Container());
  // The fires people are keeping, each drawn as it burns, and the dark a put-out fire lets back in. What flickers is
  // listed with how: [node, steady alpha, how fast, where in its beat, how deep].
  const hearths = chart.addChild(new Container()), dusk = chart.addChild(new Container());
  let flickers: (readonly [Container, number, number, number, number])[] = [];
  // One soft blur for every aurora. Each band is blurred once into its own texture, then only fades and sways.
  const curtains = chart.addChild(new Container()), haze = new BlurFilter({strength:1.2});
  // Sparks leaving a hearth are never under the sky's light.
  const loose = chart.addChild(new Container());
  // The edge of the growing forest, and what is hidden beyond it.
  const edge = chart.addChild(new Graphics()), veil = chart.addChild(new Graphics());
  const round = (radius: number) => Array.from({length:96}, (_,n) => {
    const [dx,dy] = contour(n/96*Math.PI*2,radius);
    return {x:PITH_AT[0]+dx, y:PITH_AT[1]+dy};
  });
  // How far out the forest has grown since it was first seen. Infinity once it is whole.
  let reach = Infinity, seen = false;
  // Each puff of smoke: where it rises from, and its place in the line.
  let puffs: { readonly from: readonly [number, number]; readonly turn: number }[] = [];
  // Steam where a fire was put out safely. A fire seen going out first shrinks to nothing, and the steam follows it.
  type Out = { at: number };
  let wisps: { readonly from: readonly [number, number]; readonly thread: Graphics; readonly out: Out }[] = [];
  let outs: { readonly glow: PixiImage; readonly core: PixiImage; readonly out: Out }[] = [];
  const mark = chart.addChild(new Graphics().circle(0,0,8).stroke({width:1.2, color:0xf1ffd6}));
  // A word carried from one fire to another.
  const motes = [0,1].map(() => {
    const halo = shine(chart,0,0,12,12,0xffb866,0), spark = addImage(chart,point,0,0,1.7,1.7,0xfff0c4);
    spark.blendMode = "add";
    return {halo, spark};
  });
  // Fire taking the whole forest: it spreads from where it began, and the burnt forest is what it leaves.
  const pyres = chart.addChild(new Container());
  let sheet: Sheet | null = null, falling: Sheet | null = null, blaze = 0, still = false, lift = 0, fitted = 1, middle = 240;
  chart.visible = false;
  return {
    get sheet() { return falling ?? sheet; },
    show(next: Sheet | null) {
      if (next?.gone && sheet && !sheet.gone && !still) {
        falling = next; blaze = 0;
        for (const [x,y] of next.gone.round) { shine(pyres,x,y,96,96,0xff5a1a,0); shine(pyres,x,y,36,36,0xffd9a0,0); }
        return;
      }
      falling = null;
      for (const old of pyres.removeChildren()) old.destroy();
      this.lay(next);
      next?.gone?.done();
    },
    lay(next: Sheet | null) {
      const before = sheet?.hearths ?? [];
      sheet = next;
      unpaint();
      grower.plant(canopy,next?.parts().trees ?? []);
      firelight.removeParticles(0,firelight.particleChildren.length);
      glowing = [];
      if (next) {
        const {glows, smoulder:_, ...sheets} = next.parts();
        ([[ground,sheets.ground],[over,sheets.over],[wash,sheets.wash]] as const).forEach(([layer,canvas]) => {
          layer.texture = Texture.from(canvas);
          layer.setSize(390,480); // The sheet is painted denser than the stage it lies on.
        });
        for (const [x,y,r,strength] of glows) {
          firelight.addParticle(grower.lay(grower.disc,x,y,r,[hue(HEARTH),strength]));
          glowing.push(strength);
        }
        for (const [x,y,r,strength] of next.parts().alarm) {
          firelight.addParticle(grower.lay(grower.disc,x,y,r,[hue(ALARM),strength]));
          glowing.push(strength);
        }
      }
      for (const old of [flares,glare,smoke,steam,quenched,curtains,hearths,dusk,loose].flatMap(layer => layer.removeChildren())) old.destroy();
      flickers = [];
      // Each aurora hangs in the sky: a thin bright hem with rays standing up from it, paler than any fire and
      // lighting nothing below. Firelight lies on the crowns; this lies over them.
      for (const {colour, spots} of auroras(next?.skies ?? [])) {
        const band = curtains.addChild(new Graphics()), ink = parseInt(colour.slice(1),16);
        const pale = (by: number) => ((ink >> 16)+(0xea-(ink >> 16))*by) << 16 | (((ink >> 8) & 255)+(0xf2-((ink >> 8) & 255))*by) << 8 | ((ink & 255)+(0xff-(ink & 255))*by);
        const hem: (readonly [number, number])[] = [];
        let from: readonly [number, number] = [0,0];
        curve(spots, (x,y) => { from = [x,y]; }, (cx,cy,x,y) => {
          for (let n = 0; n < 12; n++) { const u = n/12, v = 1-u; hem.push([v*v*from[0]+2*v*u*cx+u*u*x, v*v*from[1]+2*v*u*cy+u*u*y]); }
          from = [x,y];
        });
        hem.push(from);
        // The curtain: rays of the spell's own colour standing up from the hem, tall in the middle and thinning at the ends.
        hem.forEach(([x,y],n) => {
          const s = n/(hem.length-1), ends = Math.sin(Math.PI*s)**.6;
          for (let k = 0; k < 3; k++) {
            const tall = (7+15*chance(n*3.1+k*7))*ends, lean = (chance(n*1.7+k)-.5)*1.6, px = x+(k-1)*.8;
            band.moveTo(px,y).lineTo(px+lean*.5,y-tall*.55).stroke({width:1.5, color:ink, alpha:(.3+.4*chance(n*5.3+k*2))*ends, cap:"round"});
            band.moveTo(px+lean*.5,y-tall*.55).lineTo(px+lean,y-tall).stroke({width:1.2, color:ink, alpha:(.1+.2*chance(n*5.3+k*2))*ends, cap:"round"});
          }
        });
        for (const [width, alpha, by] of [[4.5,.5,0],[1.6,.95,.6]] as const) {
          hem.forEach(([x,y],n) => n ? band.lineTo(x,y) : band.moveTo(x,y));
          band.stroke({width, color:pale(by), alpha, cap:"round", join:"round"});
        }
        band.filters = [haze];
        band.cacheAsTexture(true);
        band.alpha = 0;
      }
      if (next && !seen) { seen = true; reach = 0; chart.mask = veil.clear().circle(...PITH_AT,.1).fill(0xffffff); }
      for (const ring of next?.rings.slice(0,-1) ?? []) {
        const flare = flares.addChild(new Graphics().poly(round(ring)).stroke({width:2.6, color:0xff8a3a}));
        flare.blendMode = "add"; flare.alpha = 0;
      }
      puffs = [];
      const puff = (from: readonly [number, number], count: number) => {
        for (let n = 0; n < count; n++) {
          shine(smoke,0,0,1,1,0xd8dee4,0).blendMode = "normal";
          puffs.push({from, turn:n/count});
        }
      };
      const lit = (node: Container, alpha: number, fast: number, deep: number) => { node.alpha = alpha; flickers.push([node,alpha,fast,flickers.length*2.3,deep]); return node; };
      // The lichen at the forest's heart breathes slowly, as the spirit does, and throws no warmth.
      if (next) lit(shine(dusk,...next.heart,17,17,0xb9f09a),.3,.7,.35);
      (next?.hearths ?? []).forEach(({at:[x,y], stage, urgency, room}, i) => {
        const from = [x+WIND[0]*3,y+WIND[1]*3] as const;
        if (stage === "unknown") {
          // How it burns was not said: a fire as fires were always shown, neither fed nor failing.
          lit(shine(hearths,x,y,51*room,51*room,0xff8f45),.4,7,.2);
          lit(shine(hearths,x,y,19,19,0xffa858),.5,9,.18);
          lit(addImage(hearths,point,x,y,3.3,3.3,0xfff0c4),1,9,.12).blendMode = "add";
          puff(from,4);
        } else if (stage === "kindling") {
          // Just caught: light gathered to one point, and one small flame standing up from it. No coals, no pool.
          lit(shine(hearths,x,y,11,11,0xffe9b8),.6,11,.3);
          const flame = hearths.addChild(new Graphics());
          flame.moveTo(x-1.5,y+.9).quadraticCurveTo(x-1.9,y-1.6,x,y-5.4).quadraticCurveTo(x+1.9,y-1.6,x+1.5,y+.9).quadraticCurveTo(x,y+1.9,x-1.5,y+.9).fill(0xfff4cf);
          flame.moveTo(x-.7,y+.6).quadraticCurveTo(x-.9,y-.8,x,y-3).quadraticCurveTo(x+.9,y-.8,x+.7,y+.6).fill(0xffffff);
          lit(flame,1,15,.22);
          puff(from,2);
        } else if (stage === "blazing" || stage === "burning") {
          const full = stage === "blazing" ? 1 : .62;
          lit(shine(hearths,x,y,(34+34*full)*room,(34+34*full)*room,0xff8f45),.3+.2*full,7,.2);
          lit(shine(hearths,x,y,(12+12*full)*Math.max(.6,room),(12+12*full)*Math.max(.6,room),0xffa858),.5,9,.18);
          lit(addImage(hearths,point,x,y,2.6+2*full,2.6+2*full,0xfff0c4),1,9,.12).blendMode = "add";
          puff(from,stage === "blazing" ? 7 : 4);
        } else {
          // Down to coals: nothing standing and no light on the trees. Low separate coals of uneven size, lying apart
          // among the stones with the dark between them.
          const coals = hearths.addChild(new Graphics());
          for (let n = 0; n < 5; n++) {
            const a = n*1.31+i*.9+chance(i+n)*.5, far = 1.1+chance(i*7+n)*2.5, long = .55+chance(i+n*3)*.6, turn = chance(n*5.1+i)*3;
            const cx = x+Math.cos(a)*far, cy = y+Math.sin(a)*far*.85;
            coals.ellipse(cx,cy,long,long*.62).fill(n%3 ? 0xc5300f : 0xf0601f);
            coals.ellipse(cx+Math.cos(turn)*.2,cy+Math.sin(turn)*.2,long*.4,long*.3).fill(0xffb074);
          }
          lit(coals,.95,2.6,.3);
          puff(from,2);
          if (urgency !== null) {
            // The ground smoulders in patches, just past the stones at first and then outward. It dims only as more
            // crowns catch and show the danger instead, so the warning never looks smaller than it did.
            const reach = frontOf(urgency), patches = 6+Math.round(urgency*14), ground = urgency < REACHING ? .8 : .8-.55*(urgency-REACHING)/(1-REACHING);
            for (let n = 0; n < patches; n++) {
              const a = n/patches*Math.PI*2+chance(i*3+n)*.7, far = reach*(.85+.3*chance(i*11+n)), wide = 4.5+chance(n*7+i)*3+urgency*3;
              lit(shine(loose,x+Math.cos(a)*far,y+Math.sin(a)*far*.9,wide,wide,0xff4a12),ground,3+n%3,.35);
            }
            // Sparks drift past the stones from the start, then out over the trees, more of them as the escape nears.
            for (let n = 0; n < 6+Math.round(urgency*13); n++) {
              const a = chance(i*31+n*1.3)*Math.PI*2, far = reach*((urgency < REACHING ? .8 : .35)+.75*chance(i*17+n*2.7)), big = .9+chance(n*4.1+i)*.8;
              lit(shine(loose,x+Math.cos(a)*far,y+Math.sin(a)*far,big*3.4,big*3.4,0xff7a2a),.5,6+n%5,.6);
              lit(addImage(loose,point,x+Math.cos(a)*far,y+Math.sin(a)*far,big,big,0xffd08a),1,6+n%5,.6).blendMode = "add";
            }
          }
        }
      });
      // Anything else on the map can change while a fire is going out. It goes on going out from where it had got to.
      const going = new Map(wisps.map(({from,out}) => [String(from),out]));
      wisps = []; outs = [];
      for (const [x,y] of next?.hushed ?? []) {
        // Seen burning a moment ago: the glow goes out where it was, and the steam waits for it.
        const seenOut = going.get(String([x,y])), live = seenOut || before.some(({at:[fx,fy]}) => Math.hypot(fx-x,fy-y) < .5), out = seenOut ?? {at:NaN};
        if (live) outs.push({glow:shine(quenched,x,y,20,20,0xffa858,.5), core:addImage(quenched,point,x,y,3.3,3.3,0xfff0c4), out});
        // Steam belongs to the moment a fire is seen going out. What lasts is the dark, and the fireflies in it.
        if (live) wisps.push({from:[x,y], thread:steam.addChild(new Graphics()), out});
        // The dark is back over the opening, and fireflies have come into it: a loose gathering, more to one side
        // than the other, of different sizes. They are there in a still picture too.
        dusk.addChild(new Graphics().circle(x,y,6.4).fill({color:0x04080d, alpha:.5}));
        const lean = chance(x*1.7+y)*Math.PI*2;
        for (let n = 0; n < 8; n++) {
          const a = lean+(chance(x*3+n*2.1)-.5)*2.6, far = 1.6+chance(y+n*5.7)**.7*10.5, big = .8+chance(n*3.3+x)*1.1;
          const fx = x+Math.cos(a)*far, fy = y+Math.sin(a)*far*.9;
          lit(shine(dusk,fx,fy,big*4.6,big*4.6,0xd7ff7c),.55,1.1+n*.23,.7);
          lit(addImage(dusk,point,fx,fy,big,big,0xf6ffd6),1,1.1+n*.23,.7).blendMode = "add";
        }
      }
      // Burnt ground goes on smoking, and is still alight in places.
      for (const [x,y] of next?.parts().smoulder ?? []) { shine(glare,x,y,8,8,0xff5a20,0); puff([x,y],3); }
      mark.visible = !!next?.here;
    },
    release() { unpaint(); grower.release(); },
    // Contained and centred in whatever the canvas shows of the stage.
    fit(visibleHeight: number) {
      fitted = Math.min(1, visibleHeight/480);
      middle = 480-visibleHeight/2;
    },
    // The forest is what a visitor sees until they are in a campsite. It clears as they go down and returns as they
    // come up, always where it lies, so whatever is drawn over it stays true to it.
    animate(t: number, dt: number, cues: Cues) {
      const aim = sheet && (cues.first || !cues.near) ? 1 : 0;
      lift = cues.reduced ? aim : lift < aim ? Math.min(aim, lift+dt*1.3) : Math.max(aim, lift-dt*1.3);
      chart.visible = lift > 0;
      still = cues.reduced;
      if (falling) {
        // Unseen, or for a visitor who asked for stillness, the forest is simply burnt.
        blaze = chart.visible && !still ? blaze+dt/3.2 : 1;
        // It catches place by place round the standing forest. Once all of it is alight the burnt forest lies under
        // the flames, and they die down on it.
        if (blaze >= .62 && sheet !== falling) this.lay(falling);
        const dying = Math.max(0,1-Math.max(0,blaze-.62)/.38);
        pyres.children.forEach((flame,i) => {
          const place = i >> 1, caught = Math.max(0,Math.min(1,(blaze-place/16*.5)/.1));
          flame.alpha = caught*dying*(i%2 ? .8 : 1)*(.82+.18*Math.sin(t*13+place*2.1));
        });
        if (blaze >= 1) { falling.gone!.done(); falling = null; for (const old of pyres.removeChildren()) old.destroy(); }
      }
      if (!chart.visible) return;
      chart.alpha = lift;
      // Framed as the sheet's own conversions say, so every mark drawn over it stays on its place.
      const {zoom, centre} = framing();
      chart.pivot.set(...centre);
      chart.position.set(195,middle);
      chart.scale.set(fitted*zoom);
      if (reach < Infinity) {
        const rim = sheet!.rings.at(-1)!;
        // Nothing grows for a visitor who asked for stillness, or who is already past the opening.
        reach = cues.reduced || !cues.first || reach > 330 ? Infinity : reach+dt*(reach < rim ? 46 : 200);
        const growing = reach < Infinity, line = growing ? round(reach) : [];
        chart.mask = growing ? veil.clear().poly(line).fill(0xffffff) : null;
        edge.clear(); veil.visible = growing;
        if (growing) edge.poly(line).stroke({width:2.2, color:0xd4f2de, alpha:.4*Math.max(0,Math.min(1,(rim+12-reach)/12))});
        flares.children.forEach((flare,i) => {
          const past = reach-sheet!.rings[i]!;
          flare.alpha = !growing || past < -4 ? 0 : past < 0 ? 1+past/4 : Math.max(0,1-past/30);
        });
      }
      glare.children.forEach((pool,i) => pool.alpha = .3*(.7+.2*Math.sin(t*5+i*2.1)+.1*Math.sin(t*13+i)));
      // Firelight on the trees wavers with the fire that throws it.
      firelight.particleChildren.forEach((glow,i) => {
        const fire = Math.round(glow.x/26)*3.1+Math.round(glow.y/26)*1.7;
        glow.alpha = glowing[i]!*(.74+.18*Math.sin(t*7+fire)+.08*Math.sin(t*19+fire*2.3));
      });
      for (const {glow,core,out} of outs) {
        if (Number.isNaN(out.at)) out.at = t;
        const left = cues.reduced ? 0 : Math.max(0,1-(t-out.at)/.9);
        glow.setSize(20*left,20*left); glow.alpha = .5*left;
        core.setSize(3.3*left,3.3*left); core.alpha = left;
      }
      // A thin thread of steam: straight up at first, then bending away down the wind. Under reduced motion it is still.
      wisps.forEach(({from,thread,out},i) => {
        if (Number.isNaN(out.at)) out.at = t;
        const ready = cues.reduced ? 0 : Math.max(0,Math.min(1,(t-out.at-.9)/1.2))*Math.max(0,Math.min(1,(out.at+9-t)/3));
        thread.clear();
        if (!ready) return;
        // Along the thread: up from the ashes, then away down the wind, a ripple climbing it and thinning out.
        const at = (s: number) => {
          const far = s*30, bend = Math.min(1,s*1.5), sway = cues.reduced ? 0 : Math.sin(s*7-t*1.3+i)*1.6*s;
          return [from[0]+WIND[0]*bend*far+sway, from[1]+(WIND[1]*bend-(1-bend))*far] as const;
        };
        for (let n = 0; n < 14; n++) {
          const s0 = n/14, s1 = (n+1)/14, [x0,y0] = at(s0), [x1,y1] = at(s1);
          const ripple = cues.reduced ? .7 : .55+.45*Math.sin(t*2.2-s0*9);
          thread.moveTo(x0,y0).lineTo(x1,y1).stroke({width:1.5-s0*.7, color:0xeef3f6, alpha:.6*Math.sin(Math.PI*Math.min(1,s0*1.15+.04))*ripple*ready, cap:"round"});
        }
      });
      // The aurora breathes and sways slowly. Under reduced motion it hangs still and steady.
      curtains.children.forEach((band,i) => {
        band.alpha = cues.reduced ? .85 : .65+.35*Math.sin(t*.6+i*2.1);
        band.y = cues.reduced ? 0 : Math.sin(t*.4+i)*1.5;
      });
      // Each fire at its own pace: quick when it has just caught, slow when it is down to coals. Still where asked.
      for (const [node,alpha,fast,beat,deep] of flickers) node.alpha = cues.reduced ? alpha : alpha*(1-deep*(.5+.5*Math.sin(t*fast+beat)));
      // Smoke leans away down the wind, widening and thinning. Under reduced motion it hangs where it is.
      smoke.children.forEach((child,i) => {
        const {from,turn} = puffs[i]!, u = cues.reduced ? turn : (t*.09+turn)%1;
        const far = u*34, sway = Math.sin(u*5+i)*3*u, wide = 4+u*10;
        child.position.set(from[0]+WIND[0]*far-WIND[1]*sway, from[1]+WIND[1]*far+WIND[0]*sway);
        (child as PixiImage).setSize(wide,wide);
        child.alpha = .3*Math.min(1,u*8)*(1-u)**1.2;
      });
      const burning = sheet!.hearths;
      motes.forEach(({halo,spark},k) => {
        const turn = t/7+k*.5, trip = Math.floor(turn), u = turn-trip;
        const pick = (n: number) => burning[Math.floor(chance(n)*burning.length)]?.at ?? sheet!.heart, from = pick(trip*2+k), to = pick(trip*2+k+.5);
        // Under reduced motion nothing travels.
        const bright = cues.reduced || from === to ? 0 : Math.sin(Math.PI*u);
        const ease = u*u*(3-2*u), bow = Math.sin(Math.PI*u)*14, dx = to[0]-from[0], dy = to[1]-from[1], long = Math.hypot(dx,dy) || 1;
        spark.position.set(from[0]+dx*ease-dy/long*bow, from[1]+dy*ease+dx/long*bow);
        halo.position.copyFrom(spark.position);
        spark.alpha = bright*.9; halo.alpha = bright*.4;
      });
      if (sheet!.here) {
        const beat = t*.42%1;
        mark.position.set(...sheet!.here);
        mark.scale.set(1+beat*.9);
        mark.alpha = 1-beat;
      }
    }
  };
}

function campEffects(effects: Container, addImage: Kit["addImage"], shine: Kit["shine"], point: Texture) {
  const smoke = Array.from({length:7}, () => shine(effects,0,0,40,32,0xa89687));
  const dust = Array.from({length:30},()=>addImage(effects,point,0,0,4,4,0xd6ffae));
  // One blossom per new thing, as many as the dust allows. Its petals share a
  // context that is redrawn only when a spell lands; opening is transform only.
  const blossoms = Array.from({length:3}, () => {
    const context = new GraphicsContext(), bloom = effects.addChild(new Container());
    const petals = Array.from({length:9}, () => bloom.addChild(new Graphics(context)));
    bloom.addChild(new Graphics().circle(0,0,4.6).fill(0x633e34).stroke({width:1,color:0xfff1b8})
      .circle(0,0,2).fill(0xffd278));
    bloom.visible = false;
    return {context, bloom, petals};
  });

  // A doused fire lets the dark back in, and the fireflies rise out of the grass to use it.
  const fireflies = Array.from({length:28}, (_, i) => {
    const halo = shine(effects,0,0,26,26,0xd7ff7c), core = addImage(effects,point,0,0,4,4,0xf6ffd6);
    const home = [40+rand(i*7+1)*310, 330+rand(i*7+2)*130] as const;
    return {halo, core, home, phase:rand(i*7+3)*Math.PI*2, speed:.25+rand(i*7+4)*.35, rise:rand(i*7+5)*1.6};
  });
  let glints: Glints, arrival: number, spots: readonly Point[] = [], doused = -1;
  return {
    select(points: Glints, time: number, opening: readonly Point[], spell: Sprig | undefined) {
      glints = points;
      arrival = time;
      spots = opening;
      glints.forEach(([,,,,color=0xd6ffae],i) => { if (dust[i]) dust[i].tint = color!; });
      if (!spots.length) return;
      const {petal, petals:count, radius, turn} = blossom(spell!), shape = new GraphicsPath(petalPath(radius));
      blossoms.slice(0, spots.length).forEach(({context, bloom, petals}) => {
        context.clear().path(shape).fill({color:petal, alpha:.76}).stroke({width:.65, color:petal})
          .moveTo(0,-2).lineTo(0,2-radius).stroke({width:.65, color:0xfff6ce});
        bloom.rotation = turn*Math.PI/180;
        bloom.scale.set(.75);
        petals.forEach((g,j) => { g.visible = j < count; g.rotation = 2*Math.PI*j/count; });
      });
    },
    release() { for (const {context} of blossoms) context.destroy(); },
    animate(t: number,smoky: boolean,thick: boolean,heavy: boolean,reduced: boolean,dark: boolean) {
      if (dark && doused < 0) doused = t; else if (!dark) doused = -1;
      fireflies.forEach(({halo,core,home,phase,speed,rise},i)=>{
        halo.visible = core.visible = dark;
        if (!dark) return;
        // Up out of the grass over a few seconds, then slow loops; each blinks on its own beat.
        const up = reduced ? 1 : Math.min(1, Math.max(0, (t-doused-rise)/3.2)), w = t*speed+phase;
        const x = home[0] + (reduced ? 0 : Math.sin(w)*26 + Math.sin(w*.37+i)*14);
        const y = home[1] + 40*(1-up)**2 - (reduced ? 0 : 60*up + Math.cos(w*.8)*16);
        const blink = reduced ? .7 : Math.max(0, Math.sin(t*(1.1+speed)+phase*3))**2;
        halo.position.set(x,y); core.position.set(x,y);
        halo.alpha = up*blink*.9; core.alpha = up*(.4+blink*.6);
      });
      smoke.forEach((s,i)=>{
        // A fire about to get loose smokes twice as much, in a taller column that spreads as it climbs.
        const plumes=heavy?7:3, u=(t/(heavy?3.6:thick?2.6:3.4)+i/plumes)%1, spread=heavy ? 1+1.3*u : 1;
        s.visible=smoky && i<plumes;
        s.position.set((heavy ? 195+(i%3-1)*11 : 182+i*13)+Math.sin(5*u)*6*spread,409-(heavy?150:thick?80:55)*u);
        s.setSize(40*spread,32*spread);
        s.alpha=(heavy?.5:thick?.42:.28)*Math.sin(Math.PI*u);
      });
      // The plate's unfurl: petals overshoot, then settle as the blossom drifts up and fades.
      const age=t-arrival, u=age/1.8;
      blossoms.forEach(({bloom,petals},i)=>{
        bloom.visible=!reduced && i<spots.length && u<1;
        if(!bloom.visible) return;
        bloom.position.set(spots[i]![0],spots[i]![1]-12*(1-(1-u)**2));
        bloom.alpha=.95*Math.max(0,Math.min(1,u/.08,(1-u)/.38));
        petals.forEach((g,j)=>{
          const p=Math.max(0,Math.min(1,(age-.03*j)/.52));
          g.scale.set(p<.7 ? .1+1.02*(1-(1-p/.7)**2) : 1.12-.12*(p-.7)/.3);
        });
      });
      dust.forEach((s,i)=>{
        const u=(t-arrival-i%10*.07)/1.1;
        s.visible=!reduced && i<glints.length && u>0 && u<1;
        if(s.visible) {
          const [x,y]=glints[i]!;
          s.position.set(x,y-20*u); s.alpha=Math.sin(Math.PI*u);
        }
      });
    }
  };
}

function memoryPulse(roots: Container, effects: Container, shine: Kit["shine"]) {
  const paths: readonly (readonly [delay: number, points: readonly Point[]])[]=[
    [0, [[0,391],[32,400],[59,423],[104,431],[139,452],[183,455],[215,450],[243,432],[262,412]]],
    [2, [[59,423],[83,452],[102,458],[118,475]]],
    [3, [[104,431],[127,420],[132,400]]],
    [5, [[183,455],[207,469],[231,465]]],
    [7, [[243,432],[273,440],[293,460],[325,455]]]
  ];
  const threads=roots.addChild(new Graphics());
  const tips=paths.map(()=>shine(roots,0,0,32,22,0xffbf53));
  const signal=shine(effects,0,0,27,27,0xffce64);
  const arrival=shine(effects,0,0,126,116,0xffb84f);
  return (spirit: Container,start: number | null | undefined,reduced: boolean)=>{
    const age=(performance.now()-Number(start))/1000;
    roots.visible=start!=null && !reduced && age<2.9;
    arrival.visible=signal.visible=roots.visible;
    if(!roots.visible)return;

    // Filaments grow together at forks, then recede into the forest floor.
    const fade=Math.min(1,(2.9-age)/1.1);
    threads.clear();
    paths.forEach(([delay,points],i)=>{
      const progress=age*5-delay, tip=tips[i]!;
      tip.visible=progress>=0 && progress<points.length;
      if(progress<0)return;
      let [x,y]=points[0]!;
      threads.moveTo(x,y);
      for(let j=1;j<points.length && progress>j-1;j++){
        const u=Math.min(1,progress-j+1);
        x+=(points[j]![0]-x)*u;
        y+=(points[j]![1]-y)*u;
        threads.lineTo(x,y);
      }
      threads.stroke({color:0xffda83,width:i ? .95 : 1.6,alpha:fade*(i ? .65 : .94),cap:"round"});
      tip.position.set(x,y);
      tip.alpha=fade*Math.min(1,points.length-progress);
    });
    const u=Math.max(0,Math.min(1,(age-1.6)/.58));
    signal.position.set(262+(spirit.x-262)*u+Math.sin(Math.PI*u)*13,412+(spirit.y-412)*u);
    signal.alpha=Math.sin(Math.PI*u);
    arrival.position.copyFrom(spirit.position);
    arrival.alpha=Math.max(0,1-Math.abs(age-2.18)/.7)*.82;
  };
}
