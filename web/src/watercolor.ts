import { Texture, Graphics, Container, Mesh, MeshGeometry, type Sprite } from "./pixi.min.mjs";
import { SIDE, campTextures, campsiteSeed, campsiteWash, lichenPatches, lichenTexture, bloomWash, nearStones, NEAR_STONES, raysWash, ribbonWash, riverSheen, soakTexture, surroundings, warmth } from "./procedural.ts";
import { RAYS, RIBBONS, aglow, filament, hue, lichens, sheerInks, spiritHome, surge, unfurled, unfurling } from "./campsite-model.ts";
import type { Paint } from "./procedural.ts";
import type { Model, Sky } from "./campsite-model.ts";
import type { Cues } from "./campsite.ts";
import { MID, REACH } from "./camera.ts";
import type { Stand } from "./campsite-model.ts";

// The spirit is the one a visitor talks with, so it is painted larger than the camp around it.
const SPIRIT=1.45;
// How far to either side the land is painted: for a phone, a small window or a wide page.
const BREADTHS=[240,360,REACH];

// What the stage lends its painters.
export type Kit = {
  readonly addImage: (layer: Container, texture: Texture, x: number, y: number, w: number, h: number, tint?: number) => Sprite;
  readonly shine: (layer: Container, x: number, y: number, w: number, h: number, color: number, alpha?: number) => Sprite;
  readonly point: Texture; readonly paint: Paint;
};
type Easel = Kit & Readonly<Record<"mountains" | "rear" | "front" | "cargo" | "spirit", Container>>;

export function watercolor({mountains, rear, front, cargo, spirit, addImage, shine, point, paint}: Easel) {
  const {sin,cos,PI}=Math;
  const {log:wood,kindling:sticks}=campTextures(paint);
  let seed: number;
  const sky=addImage(mountains,Texture.WHITE,195,240,390,480), spirits=overhead(mountains,paint,shine);
  const land=addImage(mountains,Texture.WHITE,195,240,390,480), landscape=[sky,land] as const;
  const sides=[-1,1].map(()=>addImage(mountains,Texture.WHITE,MID,SIDE[1]/2-SIDE[2],SIDE[0],SIDE[1])) as [Sprite,Sprite];
  for (const part of [...landscape,...sides]) part.tint=0xe2e7ff;
  // Repaint only the affected texture. Never destroy Pixi's shared white texture. A layer that hands
  // its old texture on, to keep showing it for a while, leaves destroying it to whoever took it.
  function layer(parent: Container,x: number,y: number,w: number,h: number) {
    const image = addImage(parent,Texture.WHITE,x,y,w,h);
    let key: string;
    return Object.assign((next: string, generate: () => Texture, keep?: (old: Texture) => void) => {
      if (key === next) return;
      const old = image.texture;
      image.texture = generate();
      // What crosses the whole painting is as wide as the page asks. Two pixels are painted for each of its units.
      image.width=w===390 ? image.texture.width/2 : w; image.height=h;
      if (old !== Texture.WHITE) { if (keep) keep(old); else old.destroy(true); }
      key = next;
    }, {image});
  }
  // What stands at the campsite, then the firelight on it, then the lichen growing on it.
  const furnishings = layer(rear,195,240,390,480), warmed = layer(rear,195,240,390,480), sheen = layer(rear,195,240,390,480);
  const patches = layer(rear,195,240,390,480);
  let emerging = false;
  const base=rear.addChild(new Container());
  const ring = layer(front,...NEAR_STONES), ringWarmed = layer(front,...NEAR_STONES), props=front.addChild(new Container());
  addImage(cargo,wood,0,23,43,24);
  const kindling=[-1,1].map(side=>{
    const s=addImage(base,sticks,195,416,76,20);
    s.scale.x*=side;
    s.rotation=side*.19;
    return s;
  });

  const fungus=spirit.addChild(new Container());
  const halo=shine(fungus,0,1,99,62,0xb0baff);
  const rising=fungus.addChild(new Container()), beam=shine(rising,0,-58,64,190,0xffffff);
  const spores=Array.from({length:18},(_,i)=>shine(rising,0,0,5+i%4*2.4,5+i%4*2.4,0xffffff));
  const lines=fungus.addChild(new Graphics());
  const tips=Array.from({length:9},()=>({
    light:shine(fungus,0,0,8,8,0xffbf60),
    bead:addImage(fungus,point,0,0,1.8,1.8,0xffefb5)
  }));
  const body=fungus.addChild(new Container());
  // A spell's colour soaks outward from the rosette's heart over the colour it had, behind a ragged wet rim,
  // and the halo swells in the new colour while it does. Under reduced motion the colours simply cross.
  const before=addImage(body,Texture.WHITE,0,0,72,60);
  before.visible=false;
  const lichen = layer(body,0,0,72,60);
  const blot=addImage(body,soakTexture(paint),0,0,1,1);
  blot.visible=false;
  let soak: number | undefined, still=false, wearer: string | undefined;
  function steep(old: Texture) {
    settle();
    before.texture=old; before.width=72; before.height=60; before.visible=true;
    blot.visible=!still;
    lichen.image.mask=still ? null : blot;
    lichen.image.alpha=still ? 0 : 1;
    soak=performance.now();
  }
  // A soak that is finished, or overtaken by the next change, lets the old colour go.
  function settle() {
    if (soak === undefined) return;
    before.texture.destroy(true);
    before.texture=Texture.WHITE; before.visible=false;
    lichen.image.mask=null; lichen.image.alpha=1; blot.visible=false;
    soak=undefined;
  }
  // The face is redrawn only when its expression or its count of rings changes, never every frame.
  const face=fungus.addChild(new Graphics());
  let expression="";
  const knot=shine(fungus,0,22,22,22,0xffb43a);
  const ash=base.addChild(new Graphics());
  for(let i=0;i<38;i++){
    const x=195+Math.sin(i*34)*43, y=419+Math.cos(i*29)*9;
    ash.ellipse(x,y,2+i%5,.8+i%3).fill({color:i%3?0x151522:0xb7a298,alpha:.55});
  }
  // Three bright fissures among the charred logs survive a grayscale view.
  const coals=Array.from({length:11},(_,i)=>{
    const core=i===3 || i===5 || i===7;
    return shine(base,160+i*7,416+sin(i*4)*6,core?19:13,core?11:7,core?0xffb856:0xff530b);
  });
  let lessonStart: number | undefined, top=0, height=480, stand: Stand={half:MID,tuck:0,lean:0}, broad=0, terrain: Model["terrain"];
  return {
    // A change still settling keeps the canvas drawing, even where motion is reduced.
    busy: () => soak !== undefined || emerging,
    resize(visibleHeight: number,at: Stand) {
      height=visibleHeight; stand=at;
      top=480-height;
      // Preserve some sky at phone heights while keeping the hearth anchored.
      const tall=Math.max(385,Math.min(480,height*1.08));
      for (const part of landscape) { part.scale.y=tall/480/2; part.y=480-tall+part.height/2; }
      sides.forEach((part,i)=>{ part.x=i ? MID+at.half-SIDE[0]/2 : MID-at.half+SIDE[0]/2; });
      spirits.fit(tall);
    },
    select(c: Model) {
      const place = campsiteSeed(c.name);
      // Painted again only for another place, or a page that shows much more or less of the land.
      const breadth=BREADTHS.find(b=>b>=stand.half) ?? REACH;
      if (place !== seed || terrain !== c.terrain || breadth !== broad) {
        broad=breadth;
        const painted=campsiteWash(paint,place,c.terrain,broad);
        for (const [part,texture] of [[sky,painted.sky],[land,painted.land],[sides[0],painted.sides[0]!],[sides[1],painted.sides[1]!]] as const) {
          const old=part.texture;
          part.texture=texture;
          part.scale.set(.5);
          if (old !== Texture.WHITE) old.destroy(true);
        }
        this.resize(height,stand);
        seed=place;
        terrain=c.terrain;
      }
      // Only a change of colour soaks in. Arriving at another campsite paints its lichen at once.
      if (wearer !== c.name) settle();
      lichen(c.name+"/"+c.lichen, () => lichenTexture(paint,c), wearer === c.name ? steep : undefined);
      wearer=c.name;
      const at={...stand,half:broad}, lean=Math.round(stand.lean), tuck=Math.round(stand.tuck);
      const key = JSON.stringify([seed,broad,lean,c.terrain,c.things,c.title,c.mark,c.tended,c.distant]);
      furnishings(key, () => surroundings(paint,c,seed,at));
      warmed(key, () => warmth(paint,c,seed,at));
      sheen.image.visible = c.terrain === "river";
      if (sheen.image.visible) sheen(seed+"/"+broad, () => riverSheen(paint,seed,broad));
      const pit = c.things.includes("fire pit");
      ring.image.visible = ringWarmed.image.visible = pit;
      if (pit) { ring(""+seed, () => nearStones(paint,seed,false)); ringWarmed(""+seed, () => nearStones(paint,seed,true)); }
      patches(JSON.stringify([c.terrain,c.lichen,c.name,broad,lean,tuck]), () => lichenPatches(paint,c,at));
    },
    animate(t: number,c: Model,cues: Cues,pulse: number) {
      const {reduced,learning,familiar,carry}=cues, level=c.fire;
      const heat=Math.min(1,pulse);
      warmed.image.alpha=ringWarmed.image.alpha=Math.min(1,pulse*1.3);
      cargo.visible=!!carry?.held;
      const low=level==="embers" || level==="cold";
      ash.visible=!!level;
      // Kindling laid and waiting is fresh, pale wood in the moonlight; once lit it chars.
      for(const log of kindling) {
        log.visible=!!level || c.laid;
        // Sticks until a log is on the fire. A sparked fire is still catching for a while after its first log.
        const twigs=!level || level==="kindling" && !c.fed;
        log.texture=twigs ? sticks : wood;
        // Limbs lean across each other, one end up on the stones. Twigs lie flatter.
        log.rotation=Math.sign(log.scale.x)*(twigs ? .19 : -.33);
        log.tint=!level?0xb7a08e:low?0x474354:0xbe8066;
      }
      coals.forEach((s,i)=>{
        s.visible=level==="embers";
        s.alpha=.85+sin(t*2+i)*.13;
      });

      if(!learning) lessonStart=undefined;
      else if(lessonStart===undefined) lessonStart=t;
      const u=learning?(reduced ? .5 : Math.min(1,(t-lessonStart!)/1.4)):0;
      const remembered=familiar || learning;
      const intertwined=cues.composed;
      const attentive=remembered || cues.mood==="unsure";
      const cold=level==="cold" && !attentive;
      const rise=sin(PI*u);
      const [x,y]=spiritHome(c,attentive);
      // Hidden, the spirit is only the lichen on the trees. At the spark the patches drain into one rosette where it was
      // hiding, and it comes down to the fire along one easing curve. Under reduced motion it simply fades in at its place.
      const out=cues.emerge ? Math.max(0,1-(performance.now()-cues.emerge)/(reduced ? 600 : 1600)) : 0;
      const away=cues.shy ? 1 : reduced ? out : out*out, [hx,hy]=lichens(c.terrain,false,stand).gather;
      emerging=out>0;
      const drain=cues.shy ? 1 : reduced ? out : Math.max(0,away*2-1), image=patches.image;
      image.visible=drain>0;
      if (drain>0) {
        // Every patch glimmers at once while the visitor speaks: the first hint that they are more than scenery.
        const heard=cues.shy && cues.heard ? Math.max(0,1-(performance.now()-cues.heard)/1100) : 0;
        const glimmer=reduced ? (heard ? 1 : 0) : heard*(.65+.35*sin(t*10)), grey=Math.round(196+59*glimmer);
        image.tint=grey<<16|grey<<8|grey;
        image.alpha=cues.shy ? .85+.15*glimmer : drain;
        const s=cues.shy || reduced ? 1 : .7+.3*drain;
        image.position.set(hx+(195-hx)*s,hy+(240-hy)*s);
        image.setSize(2*broad*s,480*s);
      }
      if (carry) {
        spirit.position.set(...carry.spirit);
        cargo.position.set(...carry.log);
        cargo.rotation=carry.tilt;
        spirit.rotation=0;
        spirit.scale.set(SPIRIT);
      } else {
        const wake=cues.wake && !reduced ? Math.max(0,1-(performance.now()-cues.wake)/1150) : 0;
        const bob=sin(t*1.24)*(cold?1:3.5)-rise*14;
        spirit.position.set(x+(258-x)*wake+sin(t*.65)*2,Math.max(top+30,y+(411-y)*wake*wake+bob-16*sin(PI*wake)));
        spirit.rotation=((cold ? .2 : attentive ? -.34 : -.12)+sin(t*.84)*.065)+rise*.41+wake;
        spirit.scale.set((cold ? .74 : attentive ? 1.17 : 1)*SPIRIT);
        if (away && !reduced) {
          spirit.position.set(spirit.x+(hx-spirit.x)*away,spirit.y+(hy-spirit.y)*away);
          spirit.rotation*=1-away;
          spirit.scale.set(spirit.scale.x*(1-.42*away));
        }
        spirit.alpha=1-away;
      }
      // By the light of embers the spirit is dimmer than the coals, unless it is listening or learning.
      const dim=level==="embers" && !attentive;
      body.alpha=cold ? .68 : 1;
      body.tint=dim ? 0x8794a8 : 0xffffff;
      face.alpha=dim ? .8 : 1;
      halo.alpha=cold ? .05 : dim ? .07 : .25+rise*.27;
      still=reduced;
      if (soak !== undefined) {
        // The rosette's heart lies under the face, so the wet rim sets out from the face's edge and reaches the outer lobes as it ends.
        const k=Math.min(1,(performance.now()-soak)/(reduced ? 400 : 1300)), spread=k*k*(3-2*k);
        if (reduced) lichen.image.alpha=k;
        else { blot.setSize(34+spread*58,34+spread*58); blot.rotation=spread*.5; }
        halo.alpha+=.5*Math.sin(Math.PI*k);
        halo.tint=hue(c.lichen);
        if (k >= 1) settle();
      }
      // Reset in the frame the soak ends: where motion is reduced that frame is the last one drawn.
      if (soak === undefined) halo.tint=0xb0baff;
      // While it is unfurled overhead the spirit wears the same light, and streams up toward it.
      const {ink,open,surge}=spirits.animate(t,cues.sky,reduced);
      sheen.image.tint=ink; sheen.image.alpha=.5*open;
      rising.visible=open>0 && !cues.shy;
      if (rising.visible) {
        const lift=open*(dim ? .4 : cold ? .25 : 1);
        halo.tint=beam.tint=ink;
        for(const s of spores) s.tint=ink;
        halo.alpha+=.16*lift+.5*surge;
        beam.alpha=.34*lift+.5*surge;
        rising.rotation=-spirit.rotation;
        // Spores lift off its crown and drift up after the light.
        spores.forEach((s,i)=>{
          const u=((reduced ? 0 : t*(.09+i%4*.022))+i*.382)%1, wide=(i%7-3)*3.2;
          s.position.set(wide*(1+u*1.6)+(reduced ? 0 : sin(t*.7+i*2)*5*u)+6*sin(u*4+i),-16-u*(118+i%3*22));
          s.alpha=Math.min(1,(.8+.5*surge)*lift)*sin(PI*u)**.7;
        });
      }
      const eyes=learning && u>.26 && u<.78 ? "glad" : cold || (!reduced && t%5.6>5.45) ? "shut" : attentive ? "wide" : "open";
      const rings=Math.min(5,cues.rings!);
      if(eyes+rings!==expression) {
        expression=eyes+rings;
        face.clear();
        for(const x of [-4.4,4.4]) {
          if(eyes==="glad") face.moveTo(x-2.6,2).quadraticCurveTo(x,-2,x+2.6,2).stroke({color:0xfff5be,width:1.45});
          else if(eyes==="shut") face.moveTo(x-2.5,1).quadraticCurveTo(x,4,x+2.5,1).stroke({color:0xcfefbb,width:1.3});
          else face.ellipse(x,1,1.55,eyes==="wide"?3.1:2.7).fill(0xebffd0);
        }
        for(let i=0;i<rings;i++)
          face.circle(-6+i*3,-8-Math.sin(i*.8)*2,.85).fill(0xfff5be);
      }
      lines.clear();
      const strands=5+Math.min(4,cues.lessons!);
      const color=remembered ? 0xffcb68 : filament(c.threads);
      tips.forEach(({light,bead},i)=>{
        light.visible=bead.visible=i<strands;
        if(i>=strands)return;
        const side=i*4/(strands-1)-2, sway=sin(t*1.46+i*.65+seed%13);
        const x=side*(cold?3:8)+sway*3;
        const y=(cold?22:37)-Math.abs(side)*4+cos(t*1.25+i)*2;
        const mid=intertwined && !cold ? -x+side*2 : x*.6+sway*3;
        const forkX=.125*side*2-.75+.375*mid+.125*x;
        const forkY=.375+.375*13+.375*y*.53+.125*y;
        lines.moveTo(side*2,3).bezierCurveTo(-2,13,mid,y*.53,x,y)
          .moveTo(forkX,forkY).quadraticCurveTo(mid+2,y*.65,x+4,y-4)
          .stroke({width:remembered?1:.64,color,alpha:cold ? .26 : dim ? .5 : .86,cap:"round"});
        light.position.set(x,y);
        bead.position.set(x,y);
        light.alpha=remembered ? .88 : .12;
        bead.tint=remembered?0xffefb5:color;
        bead.alpha=cold ? .18 : dim ? .5 : .86;
      });
      knot.alpha=rise;
      if(learning) {
        // The strands close around an amber seed as the new meaning settles.
        for(const side of [-1,1]) lines.moveTo(0,4)
          .bezierCurveTo(side*34,12,side*11,39,0,27)
          .quadraticCurveTo(-side*4,22,0,21)
          .stroke({width:1.25,color:0xffdf83,alpha:rise});
      }
    }
  };
}

// The spirit's light in the sky, between the night and the land. It unfurls over a few seconds for whoever is there when
// it happens, folds away when it ends, and is simply there, or not, for anyone who arrives.
function overhead(parent: Container,paint: Paint,shine: Kit["shine"]) {
  const sky=parent.addChild(new Container());
  sky.visible=false;
  // Light behind the ridge, where it leaves the land.
  const dawn=shine(sky,250,196,430,230,0xffffff);
  const indices=new Uint32Array((RAYS-1)*6), shimmer=raysWash(paint), lit=bloomWash(paint);
  for(let i=0;i<RAYS-1;i++) { const a=i*2; indices.set([a,a+1,a+2,a+1,a+3,a+2],i*6); }
  shimmer.source.style.addressModeU="repeat";
  // A ribbon is its bloom, its folds, and the rays that slide along it.
  const sheet=(texture: Texture)=>{
    const uvs=new Float32Array(RAYS*4);
    for(let i=0;i<RAYS;i++) uvs.set([i/(RAYS-1),1,i/(RAYS-1),0],i*4);
    return sky.addChild(new Mesh({geometry:new MeshGeometry({positions:new Float32Array(RAYS*4),uvs,indices}),texture}));
  };
  const ribbons=RIBBONS.map(()=>{
    const parts={bloom:sheet(lit),folds:sheet(Texture.EMPTY),rays:sheet(shimmer)};
    parts.bloom.blendMode=parts.rays.blendMode="add";
    return parts;
  });
  let wearing: string | undefined, ink=0xffffff, gleam=1;
  function wash(next: string | undefined) {
    if (wearing===next) return;
    ribbons.forEach(({folds},i)=>{
      const old=folds.texture;
      folds.texture=next ? ribbonWash(paint,next,41+i*17) : Texture.EMPTY;
      if (old !== Texture.EMPTY) old.destroy(true);
    });
    if (next) {
      const inks=sheerInks(next);
      ink=parseInt(inks.stream.slice(1),16); gleam=inks.gleam;
      dawn.tint=ink;
      for(const {bloom,rays} of ribbons) bloom.tint=rays.tint=ink;
    }
    wearing=next;
  }
  return {
    fit(tall: number) { sky.scale.y=tall/480; sky.y=480-tall; },
    animate(t: number,cue: Sky | null | undefined,reduced: boolean) {
      const open=unfurling(cue,performance.now(),reduced);
      sky.visible=open>0;
      wash(sky.visible ? cue!.color : undefined);
      if (!sky.visible) return {ink,open,surge:0};
      dawn.alpha=.42*open;
      unfurled(t,open).forEach((line,n)=>{
        const {bloom,folds,rays}=ribbons[n]!, strength=RIBBONS[n]!.glow*Math.min(1,open*4);
        const air=aglow(line), at=folds.geometry.positions, around=bloom.geometry.positions, along=rays.geometry.positions, slide=rays.geometry.uvs;
        line.forEach(([x,y,tipX,tipY],i)=>{
          const u=i/(RAYS-1)*.8+t*(n%2 ? -.012 : .015)+n*.3;
          at.set([x,y,tipX,tipY],i*4);
          along.set([x,y,tipX,tipY],i*4);
          around.set(air[i]!,i*4);
          slide.set([u,1,u,0],i*4);
        });
        for(const part of [bloom,folds,rays]) part.geometry.getBuffer("aPosition").update();
        rays.geometry.getBuffer("aUV").update();
        folds.alpha=.86*strength;
        bloom.alpha=.62*strength*Math.sqrt(gleam);
        rays.alpha=.58*gleam*strength*(.85+.15*Math.sin(t*.5+n*2));
      });
      return {ink,open,surge:surge(cue,open)};
    }
  };
}
