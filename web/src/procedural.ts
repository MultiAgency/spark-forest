import { Filter, GlProgram, type Texture } from "./pixi.min.mjs";
import { lichenShadow, lichens, moonlit, rosette, sheerInks } from "./campsite-model.ts";
import type { Model, Stand } from "./campsite-model.ts";
import { MID, REACH } from "./camera.ts";
export { campsiteSeed, paperFilter, campsiteWash, campTextures, ribbonWash, raysWash, bloomWash };

type Brush = CanvasRenderingContext2D;
export type Paint = (w: number, h: number, fn: (g: Brush) => void) => Texture;
type Ink = [fill?: string | null, stroke?: string, width?: number];

// One seed per named place. A new visit, build or renderer switch uses the
// same valley without persisting extra world state.
function campsiteSeed(name: string) {
  let value=2166136261;
  for(const char of name) value=Math.imul(value^char.codePointAt(0)!,16777619);
  return value>>>0;
}

function washRandom(seed: number) {
  return () => {
    seed=(Math.imul(1664525,seed)+1013904223)>>>0;
    return seed/4294967296;
  };
}

// A single paper pass over the entire campsite, including the moving layers.
// A stationary paper tooth displaces edges. Let dark pigment pool where the
// neighbouring washes differ, keeping the centers of highlights luminous.
function paperFilter() {
  const vertex=`
    in vec2 aPosition;
    out vec2 vTextureCoord;
    uniform vec4 uInputSize, uOutputFrame, uOutputTexture;
    void main() {
      vec2 p=aPosition*uOutputFrame.zw+uOutputFrame.xy;
      gl_Position=vec4(p.x*2.0/uOutputTexture.x-1.0,
        (p.y*2.0/uOutputTexture.y-1.0)*uOutputTexture.z,0.,1.);
      vTextureCoord=aPosition*uOutputFrame.zw*uInputSize.zw;
    }`;
  const fragment=`
    in vec2 vTextureCoord;
    uniform sampler2D uTexture;
    uniform vec4 uInputClamp, uInputPixel;
    out vec4 finalColor;
    float grain(vec2 p) {
      vec3 q=fract(p.xyx*vec3(.1031,.1030,.0973));
      q+=dot(q,q.yzx+33.33);
      return fract((q.x+q.y)*q.z)-.5;
    }
    vec4 wash(vec2 uv) {
      return texture(uTexture,clamp(uv,uInputClamp.xy,uInputClamp.zw));
    }
    void main() {
      vec2 px=uInputPixel.zw, p=floor(vTextureCoord*uInputPixel.xy);
      float dry=grain(p), tooth=grain(floor(p*.49));
      vec2 uv=vTextureCoord+px*vec2(dry+tooth,tooth-dry)*.56;
      vec4 here=wash(uv);
      vec3 c=here.rgb;
      vec3 wet=(wash(uv+px*vec2(1.,1.4)).rgb+wash(uv-px*vec2(1.,1.4)).rgb)*.5;
      vec3 pigment=mix(c,wet,.105)-.105*abs(c-wet);
      // Washes arrive premultiplied, so bare paper stays clear.
      finalColor=vec4(pigment+(dry*.061+tooth*.035)*(.3*here.a+pigment),here.a);
    }`;
  // Grain is hashed from pixel coordinates in the hundreds, which half floats on phone GPUs cannot hold apart.
  // Pixi falls back to mediump where a fragment shader has no highp.
  return new Filter({glProgram:GlProgram.from({vertex,fragment,preferredFragmentPrecision:"highp"}), resolution:"inherit"});
}

// The sky, and the land that stands before it on clear paper, so an aurora can hang between the two.
// The moon is painted with the land: it shines through whatever the sky is doing.
// High enough to clear the ridges, low enough to clear the controls above it.
const MOON_Y=118;
// The land is the same wherever it is seen: a wider page only shows more of it to either side. The trees that frame it
// are painted apart, to stand at the page's own edges.
const EAST=MID+REACH, WEST=MID-REACH, SPAN=2*REACH, BROAD=SPAN/390, DEEP=740;
export const SIDE=[230,800,60] as const;
const across=(half: number,g: Brush)=>g.translate(half-MID,0);
function campsiteWash(paint: Paint,seed: number,terrain: Model["terrain"],half: number) {
  const r=washRandom(seed), {sin,PI}=Math;
  let g: Brush;
  const wash=(fn: () => void)=>paint(2*half,DEEP,brush=>{ g=brush; across(half,g); fn(); });
  function gradient(y: number,h: number,colors: readonly string[]) {
    const wash=g.createLinearGradient(0,y,0,y+h);
    colors.forEach((color,i)=>wash.addColorStop(i/(colors.length-1),color));
    return wash;
  }
  function pool(x: number,y: number,w: number,h: number,color: string) {
    g.save();g.translate(x,y);g.scale(w,h);
    const shade=g.createRadialGradient(0,0,0,0,0,1);
    shade.addColorStop(0,color);shade.addColorStop(1,"transparent");
    g.fillStyle=shade;g.fillRect(-1,-1,2,2);g.restore();
  }
  function line(x: number,y: number,u: number,v: number,color: string,width: number) {
    g.strokeStyle=color;g.lineWidth=width;g.beginPath();g.moveTo(x,y);g.lineTo(u,v);g.stroke();
  }
  function dot(x: number,y: number,radius: number,color: string) {
    g.beginPath();g.arc(x,y,radius,0,2*PI);g.fillStyle=color;g.fill();
  }
  function pine(x: number,y: number,h: number,color: string) {
    const lean=(r()-.5)*h*.08;
    line(x,y,x+lean,y-h,color,h*.018);
    g.fillStyle=color;
    for(let i=0;i<18;i++) {
      const a=.02+i*.048, base=y-h*(1-a), cx=x+lean*(1-a);
      for(const side of [-1,1]) {
        const len=h*(.018+a*.22)*(.56+r()*.57)*side;
        g.beginPath();g.moveTo(cx,base-h*.046);
        g.quadraticCurveTo(cx+len*.52,base+h*.052,cx+len,base+h*.061);
        for(let j=8;j>=0;j--)g.lineTo(cx+len*j/9,base+h*(.06+r()*.061));
        g.closePath();g.fill();
        if(h>100) for(let j=0;j<13;j++){
          const u=j/13;
          const x=cx+len*u, y=base+h*(.028+.04*u);
          line(x,y,x+len*(.12+r()*.26),y+h*(.018+r()*.066),color,h*.005);
        }
      }
    }
  }
  const sky=wash(()=>{
    // Night, not dusk: deep blue overhead down to the cool haze of moonlight on the far ridges.
    g.fillStyle=gradient(0,194,["#060d26","#16255a","#2c3f7e","#55669e","#7d8bb6"]);
    g.fillRect(WEST,0,SPAN,480);
    for(let i=0;i<120*BROAD;i++)pool(WEST+r()*SPAN,r()*202,12+r()*92,4+r()*39,i%2?"#c3cfff23":"#11133524");
    for(let i=0;i<160*BROAD;i++)dot(WEST+r()*SPAN,r()*150,r()*.66+.12,"#f9ead0ac");
  });
  const land=wash(()=>{
    const moon=129+81*r();
    pool(moon,MOON_Y,75,75,"#b9ccffa0");pool(moon,MOON_Y,27,27,"#dbe6ffc5");
    dot(moon,MOON_Y,11,"#f3f6ff");
    for(let i=0;i<19;i++)dot(moon+r()*13-6,MOON_Y+r()*13-6,r()*1.65,"#a9b6da40");
    // Recursive broken ridgelines, followed by a wash of valley mist.
    function ridge(x: number,y: number,u: number,v: number,roughness: number) {
      if(u-x<1.5){g.lineTo(u,v);return;}
      const mid=(u+x)/2, z=(y+v)/2+(r()-.5)*roughness;
      ridge(x,y,mid,z,roughness*.63);ridge(mid,z,u,v,roughness*.63);
    }
    ["#7776ac","#505d98","#30467c","#233967"].forEach((color,i)=>{
      let y=174+i*29;
      const peak=i%2 ? 73+r()*80 : 224+r()*72;
      g.beginPath();g.moveTo(WEST,y);
      ridge(WEST,y+7,peak,y-26,74);ridge(peak,y-26,EAST,y+8,80);
      g.lineTo(EAST,360);g.lineTo(WEST,360);
      g.fillStyle=gradient(y-24,74,[color,"#a4a8d1",color]);g.fill();
      g.save();g.clip();
      for(let j=0;j<58*BROAD;j++){
        const x=WEST+r()*SPAN;
        g.beginPath();g.moveTo(x,y-42);
        ridge(x,y-42,x+24+r()*62,y+23,24);
        g.lineTo(x+22,y+13);
        g.fillStyle=j%2?"#c9d4f019":"#1a286c1d";g.fill();
      }
      g.restore();
      for(let j=0;j<15*BROAD;j++)pool(WEST+r()*SPAN,y+18+r()*31,40+r()*80,9+r()*13,"#dfe7ff33");
    });
    ["#294677","#18375d","#102845"].forEach((color,i)=>{
      const count=Math.round((100-i*33)*BROAD);
      for(let j=0;j<count;j++){
        const x=WEST+j*SPAN/count+r()*5, h=(18+i*18+r()*26)*(1+Math.min(1.1,Math.abs(x-MID)/330));
        pine(x,294+i*19+sin(x*.021)*11,h,color);
      }
      if(i<2) for(let j=0;j<10*BROAD;j++)pool(WEST+r()*SPAN,279+i*16,94,28,"#a0c8e556");
    });
    g.fillStyle=gradient(305,175,["#193855","#274352","#172937","#09192a"]);
    g.beginPath();g.moveTo(WEST,306);g.quadraticCurveTo(MID,331,EAST,307);
    g.lineTo(EAST,DEEP);g.lineTo(WEST,DEEP);g.fill();
    for(let i=0;i<330*BROAD;i++)pool(WEST+r()*SPAN,319+r()*(DEEP-319),16+r()*71,r()*13+3,i%2?"#081b3080":"#58948930");
    for(let i=0;i<4000*BROAD;i++){
      const x=WEST+r()*SPAN,y=319+r()*(DEEP-319);
      line(x,y,x+r()*9,y-r()*1.4,i%3?"#040f2038":"#a2b49a42",r()+.2);
    }
    for(let i=0;i<200*BROAD;i++){
      const x=WEST+r()*SPAN,y=319+r()*24;
      line(x,y,x-2+r()*6,y-r()*8,"#66969a40",1);
    }
  });
  // Framing boughs and delicate understory leave the hearth open. Each side is painted as the left, and turned about.
  const sides=[-1,1].map(side=>paint(SIDE[0],SIDE[1],brush=>{
    g=brush;
    if(side===1){g.translate(SIDE[0],0);g.scale(-1,1);}
    g.translate(0,SIDE[2]);
    if(!["meadow","ridge"].includes(terrain)) {
      pine(56,332,180+r()*72,"#0c223a");
      // Dense at its heart, so the bright ridges do not show through as chips of light.
      g.fillStyle="#081933";g.beginPath();g.moveTo(8,-10);g.lineTo(94,340);g.lineTo(-10,350);g.fill();
      pine(12,359,383+r()*60,"#081933");
      for(let j=0;j<80;j++) {
        const x=22+r()*68;
        line(x,303+r()*54,x+12,319+r()*43,"#15375352",1);
      }
      for(let j=0;j<5;j++) {
        const y=j*32-20,end=75+r()*89-j*10;
        line(-4,y,end,y+42,"#081931",5);
        for(let i=0;i<56;i++) {
          const x=r()*end, base=y+42*x/end;
          const depth=(1-x/end)*24+6;
          line(x,base,x+r()*19,base+depth*r(),"#0a1d34d8",.7+2*r());
        }
      }
    }
    for(let i=0;i<72;i++) {
      const x=r()*64,y=380+r()*350,h=13+r()*41;
      const angle=r()*2-1;
      g.save();g.translate(x,y);g.rotate(angle);
      line(0,0,0,-h,"#477065",.7);
      for(let j=1;j<10;j++)for(const d of [-1,1]){
        const w=sin(j*PI/10)*h*.16;
        line(0,-h*j/10,d*w,-h*j/10-w*.73,i%3?"#346166":"#186064",1.5);
      }
      if(i%4===0)dot(0,-h,1+r(),"#dfc28c");
      g.restore();
    }
    if(terrain==="birch") birches(g,washRandom(seed+3+side),side);
  }));
  return {sky,land,sides};
}

// One ribbon of the unfurled spirit laid out flat: fine rays standing on a hem ruffled like its lichen.
export const RIBBON=[360,120] as const;
function ribbonWash(paint: Paint,color: string,seed: number) {
  const r=washRandom(seed), [w,h]=RIBBON, {tip,body,fold,hem}=sheerInks(color);
  // The hem's lobes, uneven as a rosette's. Rays stand on them.
  const lobes: number[]=[0];
  while(lobes.at(-1)!<w) lobes.push(lobes.at(-1)!+7+r()*13);
  const floor=(x: number)=>{
    const i=lobes.findIndex(at=>at>x), a=lobes[i-1] ?? 0, b=lobes[i] ?? w;
    return h-9+7*Math.sin(Math.PI*(x-a)/(b-a))**.6;
  };
  return paint(w,h,g=>{
    const stroke=(x: number,width: number,top: number,alpha: number)=>{
      const base=floor(Math.min(w-1,x)), wash=g.createLinearGradient(0,top,0,base);
      for(const [at,ink,a] of [[0,tip,0],[.3,tip,.3],[.62,body,.62],[.9,fold,.95],[1,hem,1]] as const)
        wash.addColorStop(at,ink+Math.round(a*alpha*255).toString(16).padStart(2,"0"));
      g.fillStyle=wash;g.fillRect(x,top,width,base-top);
    };
    // A sheer wash, then rays gathered in bundles, tall and short, with the night showing between them.
    for(let x=0;x<w;x+=1.5) stroke(x,1.6,h*.22,.42+.14*Math.sin(x*.09+seed));
    for(let x=0;x<w;) {
      const bundle=5+r()*15, bright=.35+r()*.65, tall=r();
      for(let i=0;i<bundle;i+=1.2+r()*1.6)
        stroke(x+i,.7+r()*1.5,h*(.05+.5*(1-tall)*(.5+r()*.5)+.16*Math.abs(i/bundle-.5)),bright*(.45+r()*.55));
      x+=bundle+r()*7;
    }
    // The bright edge of the ruffle.
    g.lineJoin="round";
    for(const [width,alpha] of [[12,"1c"],[6,"38"],[2.4,"6a"]] as const) {
      g.beginPath();
      for(let x=0;x<=w;x+=1) g.lineTo(x,floor(Math.min(w-1,x))-1);
      g.strokeStyle=hem+alpha;g.lineWidth=width;g.stroke();
    }
  });
}

// Loose bright rays that slide along a ribbon so that it shimmers. White, for each ribbon to tint.
function raysWash(paint: Paint) {
  const r=washRandom(97), [w,h]=RIBBON;
  return paint(w,h,g=>{
    for(let i=0;i<70;i++) {
      const x=r()*w, width=1+r()*7, top=h*r()*.6, bright=.12+r()*.5, wash=g.createLinearGradient(0,top,0,h-6);
      wash.addColorStop(0,"#ffffff00");wash.addColorStop(.75,`rgba(255,255,255,${bright})`);wash.addColorStop(1,"#ffffff00");
      g.fillStyle=wash;
      for(let j=0;j<3;j++) g.fillRect(x+width*j/6,top,width*(1-j/3),h-top);
    }
  });
}
// The air alight around a ribbon.
function bloomWash(paint: Paint) {
  return paint(16,64,g=>{
    const wash=g.createLinearGradient(0,0,0,64);
    for(const [at,a] of [[0,0],[.45,.16],[.74,.5],[.84,.42],[1,0]] as const) wash.addColorStop(at,`rgba(255,255,255,${a})`);
    g.fillStyle=wash;g.fillRect(0,0,16,64);
  });
}

function campTextures(paint: Paint) {
  const r=washRandom(813), {PI,sin}=Math;
  // A heavy limb that fell from a tree, on its side. It is painted in its own colours and tinted by the moon or the
  // fire where it lies. It is drawn tall, since every place that shows it is wider than this paper.
  const log=paint(110,74,g=>{
    g.lineCap=g.lineJoin="round";
    // Crooked and thinner toward one end, uneven along both edges, and snapped rather than cut.
    const mid=(x: number)=>39+5*sin(x*.034+.5)+1.6*sin(x*.13), half=(x: number)=>28-.08*x+1.7*sin(x*.19)+1.1*sin(x*.47+1);
    const limb=new Path2D(), snap=(x: number,way: number,teeth: readonly (readonly [number,number])[])=>teeth.forEach(([out,at])=>limb.lineTo(x+way*out,mid(x)+at*half(x)));
    limb.moveTo(11,mid(11)-half(11));
    for(let x=14;x<=98;x+=3) limb.lineTo(x,mid(x)-half(x));
    snap(98,1,[[4,-.72],[1,-.5],[9,-.22],[3,.02],[7,.3],[2,.5],[4,.8]]);
    for(let x=98;x>=11;x-=3) limb.lineTo(x,mid(x)+half(x));
    snap(11,-1,[[3,.8],[1,.52],[8,.3],[3,.06],[9,-.24],[2,-.46],[5,-.76]]);
    limb.closePath();
    // The stub of a side branch, broken off short.
    const stub=new Path2D("M58 24Q63 12 70 3L74 7 77 2 81 8Q76 16 76 28Z");
    const bark=g.createLinearGradient(0,8,0,70);
    ["#ecd2b0","#b48a68","#6d4742","#2b1c2a"].forEach((c,i)=>bark.addColorStop([0,.34,.72,1][i]!,c));
    for(const part of [stub,limb]) {
      g.fillStyle=bark; g.fill(part);
      g.save(); g.clip(part);
      // Furrows and ridges follow the bend of it, broken and never quite straight.
      for(let i=0;i<72;i++){
        const x=r()*100, at=(r()-.5)*1.9, long=8+r()*20, y=(u: number)=>mid(u)+at*half(u);
        g.beginPath(); g.moveTo(x,y(x)); g.quadraticCurveTo(x+long/2,y(x+long/2)+(r()-.5)*5,x+long,y(x+long));
        g.strokeStyle=at<-.35&&i%2?"#f3dcb85e":i%3?"#2a162670":"#b98a6240"; g.lineWidth=.8+r()*2.4; g.stroke();
      }
      // Pale splintered wood where it broke.
      if(part===limb) for(const [x,way] of [[11,-1],[98,1]] as const) for(let i=0;i<20;i++){
        const y=mid(x)+(r()-.5)*1.7*half(x);
        g.beginPath(); g.moveTo(x-way*(1+r()*6),y); g.lineTo(x+way*10,y+(r()-.5)*4);
        g.strokeStyle=i%3?"#f6dfb6e8":"#b98457c0"; g.lineWidth=1.8+r()*2.2; g.stroke();
      }
      g.restore();
      g.strokeStyle="#1c1220b0"; g.lineWidth=1.4; g.stroke(part);
    }
    // A knot, and where bark has come away.
    g.fillStyle="#2a182499"; g.beginPath(); g.ellipse(34,43,3.4,5.4,.2,0,2*PI); g.fill();
    g.strokeStyle="#c9a27a66"; g.lineWidth=1; g.beginPath(); g.ellipse(34,43,5.6,8.6,.2,0,2*PI); g.stroke();
  });
  // Kindling: an armful of thin dry sticks and a few stems of grass, laid loosely across one another.
  const kindling=paint(110,74,g=>{
    g.lineCap="round";
    for(let i=0;i<9;i++){
      const y=14+i*5.6+r()*5, x=6+r()*16, u=74+r()*30, v=y+(r()-.5)*26, bow=(r()-.5)*12, thick=4.5+r()*5;
      const stick=()=>{ g.beginPath(); g.moveTo(x,y); g.quadraticCurveTo((x+u)/2,(y+v)/2+bow,u,v); g.stroke(); };
      g.strokeStyle="#2b1a22c8"; g.lineWidth=thick+2.4; stick();
      g.strokeStyle=i%3?"#b99672":"#d8bf98"; g.lineWidth=thick; stick();
      g.strokeStyle="#f4e4c480"; g.lineWidth=thick*.3; g.save(); g.translate(0,-thick*.22); stick(); g.restore();
      if(i%2) {
        const fx=x+(u-x)*(.35+r()*.3), fy=y+(v-y)*.5+bow*.5;
        g.strokeStyle="#a98562"; g.lineWidth=2.6; g.beginPath(); g.moveTo(fx,fy); g.lineTo(fx+10+r()*8,fy-9-r()*8); g.stroke();
      }
    }
    for(let i=0;i<14;i++){
      const x=10+r()*70, y=12+r()*50;
      g.strokeStyle="#e3d2a66e"; g.lineWidth=1.1; g.beginPath(); g.moveTo(x,y); g.quadraticCurveTo(x+12,y+(r()-.5)*14,x+20+r()*14,y+(r()-.5)*18); g.stroke();
    }
  });
  return {log,kindling};
}

// These washes become local Pixi textures. All curves and lettering are drawn
// from place data, with no DOM measurements or image loads.
function brushes(g: Brush) {
  g.lineCap="round";
  g.lineJoin="round";
  function ink(path: Path2D,fill?: string | null,stroke?: string,width=1) {
    if (fill) { g.fillStyle=fill; g.fill(path); }
    if (stroke) { g.strokeStyle=stroke; g.lineWidth=width; g.stroke(path); }
  }
  function shape(d: string,...colors: Ink) { ink(new Path2D(d),...colors); }
  function oval(x: number,y: number,w: number,h: number,...colors: Ink) {
    const p=new Path2D();
    p.ellipse(x,y,w,h,0,0,Math.PI*2);
    ink(p,...colors);
  }
  function line(x: number,y: number,u: number,v: number,color: string,width=1) {
    g.strokeStyle=color; g.lineWidth=width;
    g.beginPath(); g.moveTo(x,y); g.lineTo(u,v); g.stroke();
  }
  return {shape,oval,line};
}

// The lichen the spirit is before a fire is lit, in moonlight: pale crusts with dark fruiting specks, small ruffled
// rosettes, and old man's beard hanging in fine strands. All in the spirit's colour at this campsite, and none of it glows.
export function lichenPatches(paint: Paint,c: Model,at: Stand) {
  const r=washRandom(campsiteSeed(c.name)+11), ink=moonlit(c.lichen), dark=lichenShadow(c.lichen), {PI}=Math;
  return paint(2*at.half,480,g=>{
    across(at.half,g);
    for(const [x,y,kind,size] of lichens(c.terrain,false,at).patches) {
      g.save(); g.translate(x,y); g.scale(size,size);
      if(kind==="crust") {
        // A flat, mottled skin stretched along the bark, greyer at its heart.
        for(let i=0;i<16;i++) {
          const far=i/16;
          g.globalAlpha=.25+r()*.3; g.fillStyle=far<.3 ? dark : ink; g.beginPath();
          g.ellipse((r()-.5)*9*far+(r()-.5)*3,(r()-.5)*18*far,2+r()*2.6,2.8+r()*3.4,(r()-.5)*.6,0,2*PI); g.fill();
        }
      } else if(kind==="rosette") {
        // Uneven, overlapping lobes reaching outward, their crinkled tips catching the moon.
        for(let i=0;i<13;i++) {
          const a=i/13*2*PI+(r()-.5)*.5, reach=3+r()*3.5;
          g.save(); g.rotate(a);
          g.globalAlpha=.5+r()*.3; g.fillStyle=i%3 ? ink : dark; g.beginPath();
          g.moveTo(0,0); g.quadraticCurveTo(reach*.5,-2.6,reach,-1.6); g.quadraticCurveTo(reach+1.6,0,reach,1.6);
          g.quadraticCurveTo(reach*.5,2.6,0,0); g.fill();
          g.restore();
        }
        g.globalAlpha=.4; g.fillStyle=dark; g.beginPath(); g.ellipse(0,0,2.4,2,r(),0,2*PI); g.fill();
      } else {
        g.lineCap="round"; g.strokeStyle=ink;
        for(let i=0;i<13;i++) {
          const from=(r()-.5)*12, long=14+r()*18;
          g.globalAlpha=.35+r()*.35; g.lineWidth=.45+r()*.5; g.beginPath(); g.moveTo(from,0);
          g.bezierCurveTo(from+2,long*.4,from-2,long*.7,from+(r()-.5)*3,long); g.stroke();
        }
      }
      g.restore();
    }
  });
}

// A wet blot with a ragged, soft rim: solid out to about three fifths of its width, then gone.
// A new colour soaks through the lichen inside it as it spreads.
export function soakTexture(paint: Paint) {
  return paint(64,64,g=>{
    for(let n=0;n<9;n++) {
      const a=n/9*Math.PI*2, out=n ? 9+(n*37)%7 : 0, x=32+Math.cos(a)*out, y=32+Math.sin(a)*out, r=n ? 17+(n*53)%6 : 24;
      const wash=g.createRadialGradient(x,y,0,x,y,r);
      wash.addColorStop(0,"#fff"); wash.addColorStop(.62,"#fff"); wash.addColorStop(1,"rgba(255,255,255,0)");
      g.fillStyle=wash; g.beginPath(); g.arc(x,y,r,0,Math.PI*2); g.fill();
    }
  });
}

export function lichenTexture(paint: Paint,c: Model) {
  const {lobes}=rosette(c.name,c.lichen);
  return paint(72,60,g=>{
    const {shape,oval}=brushes(g);
    g.translate(36,30);
    g.save();
    g.scale(1,.77); g.rotate(-Math.PI/10);
    for (const {angle,width,length,color} of lobes) {
      g.save();
      g.rotate(angle*Math.PI/180); g.scale(width,length);
      shape("M-2-4C-9-13-3-13-8-18Q-12-23-6-24Q-6-29-1-26L1-22Q0-28 5-26Q10-27 9-22Q13-20 8-17C3-15 8-9 2-4Z",
        color,"#def7cba6",.65);
      shape("M-2-4Q-8-13-5-16L-8-21Q-1-19-2-13L1-18L5-20Q0-14 2-7Z","#204b4957");
      shape("M0-8Q-3-13 2-18L4-23M0-16L-4-20",null,"#ebffcfa6",.85);
      oval(-4,-23,.95,.95,"#edf5bf");
      g.restore();
    }
    g.restore();
    shape("M-13 0Q-11-10-3-7Q4-12 12-4Q16 6 5 9Q-7 13-13 0Z","#244e47");
    shape("M-11 1Q-6-7 0-5Q9-8 11 1Q7 8 0 7Q-9 9-11 1Z","#112f35");
    for(const [x,y,r] of [[-12,-12,3.3],[-6,-15,2],[15,6,2.4],[19,3,1.5]] as const) {
      oval(x,y,r,r*.82,"#fff2c2");
      oval(x,y,r*.71,r*.56,"#b65536");
    }
  });
}

function birches(g: Brush,r: () => number,side: number) {
  const {oval,line}=brushes(g);
  for(const [x,w] of side<0 ? [[19,24],[59,11]] as const : [[16,22],[56,14]] as const) {
    const bark=g.createLinearGradient(x-w/2,0,x+w/2,0);
    bark.addColorStop(0,"#344667"); bark.addColorStop(.6,"#a7b6c8"); bark.addColorStop(1,"#657388");
    g.fillStyle=bark; g.fillRect(x-w/2,-SIDE[2],w,338+SIDE[2]);
    for(let i=0;i<70;i++){
      const y=r()*(336+SIDE[2])-SIDE[2];
      line(x-w/2+r()*w*.45,y,x+r()*w*.47,y-r()*3,"#152741aa",.4+r()*2);
    }
    oval(x,338,w*.85,4,"#102338");
  }
}

// An old board barn by moonlight. Its red is nearly gone in the dark: violet boards, each weathered differently, the roof's
// edge and the wall nearest the moon a little paler, the door shut. Firelight is not painted here. See warmth.
const BARN={wall:"M8 344V203L92 139 176 206V344Z", roof:"M-5 213L92 135 189 213", door:[58,233,68,111], loft:[80,176,24,19]} as const;
const eave=(x: number)=>139+Math.abs(92-x)*.78;
// The wall's boards, no two the same width: where each one starts and how wide it is.
function boards(seed: number) {
  const r=washRandom(seed+31), all: (readonly [x: number,w: number])[]=[];
  for(let x=8;x<177;) { const w=4.2+r()*4.6; all.push([x,w]); x+=w; }
  return all;
}
function barn(g: Brush,seed: number) {
  const r=washRandom(seed+3);
  const {shape,line}=brushes(g), wall=new Path2D(BARN.wall), [dx,dy,dw,dh]=BARN.door, [lx,ly,lw,lh]=BARN.loft;
  // The wall goes down as several loose washes, so its edge is soft where they disagree.
  for(let i=0;i<5;i++) {
    g.save(); g.translate((r()-.5)*2.6,(r()-.5)*2); g.globalAlpha=.36; g.fillStyle="#30253f"; g.fill(wall); g.restore();
  }
  g.save(); g.clip(wall);
  const moon=g.createLinearGradient(20,340,170,170);
  moon.addColorStop(0,"#0d0c1fb0"); moon.addColorStop(.55,"#2c244000"); moon.addColorStop(1,"#6f6a9a70");
  g.fillStyle=moon; g.fillRect(0,130,190,220);
  for(const [x,w] of boards(seed)) {
    const tone=r();
    g.globalAlpha=.22+r()*.4; g.fillStyle=tone<.3?"#16122a":tone<.78?"#4a3350":"#6d5a7c";
    g.fillRect(x,eave(x)-4,w-.7,350-eave(x));
    g.globalAlpha=1; line(x+w,eave(x+w)-2,x+w,346,"#0c0a1cb8",.5+r()*.7);
  }
  // Dry brush down the grain, a few boards catching the moon.
  for(let i=0;i<150;i++) {
    const x=9+r()*166, y=eave(x)+r()*(336-eave(x)), long=5+r()*30;
    line(x,y,x+(r()-.5)*1.2,Math.min(344,y+long),i%5?"#120e2250":"#a9a6d438",.5+r()*1.3);
  }
  // The roof's shadow under the eaves, and damp rising from the ground.
  shape("M-5 222L92 144 189 222",null,"#0806185e",15);
  const damp=g.createLinearGradient(0,300,0,346);
  damp.addColorStop(0,"#07091a00"); damp.addColorStop(1,"#07091aa6");
  g.fillStyle=damp; g.fillRect(0,300,190,48);
  // The door: planks set back in their frame, braced corner to corner.
  g.fillStyle="#110f24c4"; g.fillRect(dx,dy,dw,dh);
  for(let x=dx+7;x<dx+dw;x+=7.5+r()*3) line(x,dy+2,x+(r()-.5),dy+dh,"#05061499",.8);
  shape(`M${dx+2} ${dy+3}L${dx+dw-2} ${dy+dh-4}M${dx+2} ${dy+dh-40}H${dx+dw-2}M${dx+2} ${dy+14}H${dx+dw-2}`,null,"#4c3d5e8a",3.2);
  shape(`M${dx} ${dy+dh}V${dy}H${dx+dw}V${dy+dh}`,null,"#080716d0",2.4);
  shape(`M${dx+dw+1.5} ${dy+dh}V${dy-1.5}H${dx+1}`,null,"#8f8dbb50",1);
  g.fillStyle="#080818"; g.fillRect(lx,ly,lw,lh);
  shape(`M${lx} ${ly+lh}V${ly}H${lx+lw}V${ly+lh}ZM${lx+lw/2} ${ly}V${ly+lh}`,null,"#5d557c9c",1.4);
  g.restore();
  // The roof, a dark slab with its upper edge ragged and moonlit.
  shape(BARN.roof,null,"#0d1226",11);
  for(let i=0;i<70;i++) {
    const u=r(), side=r()<.5?-1:1, x=92+side*u*97, y=135+u*78;
    line(x,y-4+r()*3,x+side*(2+r()*5),y-2+r()*5,side>0?"#aeb6ea70":"#5f668f50",.6+r()*1.2);
  }
  shape("M92 131L190 209",null,"#b9c1f066",1.3);
  // Grass grown up against the sill.
  for(let i=0;i<110;i++) {
    const x=2+r()*180, y=339+r()*9;
    line(x,y,x-2+r()*5,y-5-r()*11,i%3?"#12303fd0":"#5b8a8c80",.8+r()*.6);
  }
}

// What the fire's light falls on, painted as light alone so that it can rise and sink with the fire. The boards nearest
// the fire take the most, and it is their own red that comes back.
function barnWarmth(g: Brush,seed: number,lean: number) {
  const r=washRandom(seed+37), {shape,line}=brushes(g), wall=new Path2D(BARN.wall), [dx,dy,dw,dh]=BARN.door;
  g.save(); g.clip(wall);
  const light=g.createRadialGradient(205+lean,402,30,205+lean,402,250);
  light.addColorStop(0,"#ff9a52e0"); light.addColorStop(.35,"#e8603aa8"); light.addColorStop(.7,"#b8382e4a"); light.addColorStop(1,"#b8382e00");
  g.fillStyle=light; g.fillRect(0,130,190,220);
  // Each board throws a thin shadow on the next, and the eaves keep the top of the wall dark.
  g.globalCompositeOperation="destination-out";
  for(const [x,w] of boards(seed)) {
    g.globalAlpha=r()*.34; g.fillStyle="#000"; g.fillRect(x,130,w-.7,220);
    g.globalAlpha=1; line(x+w,eave(x+w)-2,x+w,346,"#000000a0",.9);
  }
  shape("M-5 222L92 144 189 222",null,"#00000070",17);
  g.fillStyle="#00000066"; g.fillRect(dx,dy,dw,dh);
  g.restore();
}

// A fire pit is a ring of uneven stones, lumpy and all different, the far ones behind the flames and the near ones before them.
type Stone={readonly x: number; readonly y: number; readonly w: number; readonly h: number; readonly a: number; readonly path: Path2D; readonly near: boolean};
function hearthStones(seed: number): readonly Stone[] {
  const r=washRandom(seed+23);
  return Array.from({length:11},(_,i)=>{
    const a=i*2*Math.PI/11+r()*.12, near=Math.sin(a)>.2, w=(near?11:9.5)+r()*6.5, h=(near?7:5.8)+r()*3;
    const x=195+(58+r()*5)*Math.cos(a), y=419+(22+r()*3)*Math.sin(a);
    // A lumpy outline: seven points round an ellipse, each pushed in or out, joined by soft curves.
    const rim=Array.from({length:7},(_,k)=>{ const b=k*2*Math.PI/7, j=.82+r()*.3; return [x+Math.cos(b)*w*j,y+Math.sin(b)*h*j] as const; });
    const mid=(k: number)=>{ const [p,q]=[rim[k%7]!,rim[(k+1)%7]!]; return `${(p[0]+q[0])/2} ${(p[1]+q[1])/2}`; };
    return {x,y,w,h,a,near,path:new Path2D("M"+mid(6)+rim.map((p,k)=>`Q${p[0]} ${p[1]} ${mid(k)}`).join("")+"Z")};
  }).sort((p,q)=>p.y-q.y);
}
function stones(g: Brush,seed: number,near: boolean,warm: boolean) {
  const r=washRandom(seed+29), {oval}=brushes(g);
  for(const s of hearthStones(seed)) {
    // Every stone draws from the same run of chance, whichever row or light is being painted.
    const dabs=Array.from({length:7},()=>[r(),r(),r(),r()] as const);
    if(s.near!==near) continue;
    const {x,y,w,h,a,path}=s;
    if(warm) {
      // Only the side that faces the fire is lit.
      g.save(); g.clip(path);
      const fx=x-Math.cos(a)*w*1.05, fy=y-Math.sin(a)*h*1.05-h*.15, light=g.createRadialGradient(fx,fy,0,fx,fy,w*1.25);
      light.addColorStop(0,"#ffd9a4"); light.addColorStop(.35,"#ff9a4ed0"); light.addColorStop(.7,"#d94e2a4a"); light.addColorStop(1,"#c23a2200");
      g.fillStyle=light; g.fillRect(x-w*1.4,y-h*1.4,w*2.8,h*2.8);
      g.restore();
      continue;
    }
    oval(x,y+h*.55,w*1.08,h*.5,"#0a0914a8");
    const wash=g.createLinearGradient(0,y-h,0,y+h);
    wash.addColorStop(0,"#6d6984"); wash.addColorStop(.42,"#433d52"); wash.addColorStop(1,"#1a1624");
    g.fillStyle=wash; g.fill(path);
    g.save(); g.clip(path);
    for(const [u,v,size,tone] of dabs) oval(x+(u-.5)*w*1.7,y+(v-.5)*h*1.5,w*(.12+size*.26),h*(.14+size*.24),tone<.55?"#15111f55":"#aaa8c930");
    oval(x-w*.08,y-h*.64,w*.46,h*.22,"#c3c8ee5c");
    g.restore();
    g.strokeStyle="#120e1cc0"; g.lineWidth=.9; g.stroke(path);
  }
}
// The near stones and their light are small paintings of their own, laid in front of the flames.
export const NEAR_STONES=[195,428,170,64] as const;
export function nearStones(paint: Paint,seed: number,warm: boolean) {
  const [x,y,w,h]=NEAR_STONES;
  return paint(w,h,g=>{ g.translate(w/2-x,h/2-y); stones(g,seed,true,warm); });
}

// A slow river by moonlight: dark water, the far bank's shadow lying on it, the sky's pale streaks, and the moon's
// path broken across the ripples below the moon.
const RIVER="M-320 316Q-150 330 -10 313Q100 293 201 312T400 308Q560 290 710 314V352Q560 334 400 345Q310 329 200 346T-10 353Q-150 340 -320 354Z", MOON_X=204;
function river(g: Brush,seed: number) {
  const r=washRandom(seed+3), {line}=brushes(g), bed=new Path2D(RIVER);
  for(let i=0;i<4;i++) {
    g.save(); g.translate((r()-.5)*2.4,(r()-.5)*1.6); g.globalAlpha=.42; g.fillStyle="#1c3556"; g.fill(bed); g.restore();
  }
  g.save(); g.clip(bed);
  const depth=g.createLinearGradient(0,296,0,352);
  depth.addColorStop(0,"#0a1730d0"); depth.addColorStop(.3,"#2f4f7c30"); depth.addColorStop(.75,"#3f659040"); depth.addColorStop(1,"#0b1a33b0");
  g.fillStyle=depth; g.fillRect(WEST-20,290,SPAN+40,66);
  // The trees on the far bank stand upside down in it, smeared by the current.
  for(let i=0;i<34*BROAD;i++) {
    const x=WEST+r()*SPAN, top=302+r()*5, long=7+r()*13, sway=(r()-.5)*5;
    g.beginPath(); g.moveTo(x,top); g.quadraticCurveTo(x+sway,top+long*.5,x-sway*.6,top+long);
    g.strokeStyle="#07122a34"; g.lineWidth=3+r()*7; g.stroke();
  }
  const skylight=g.createLinearGradient(0,312,0,344);
  skylight.addColorStop(0,"#8c9fd800"); skylight.addColorStop(.5,"#8c9fd866"); skylight.addColorStop(1,"#8c9fd800");
  g.fillStyle=skylight; g.fillRect(WEST-20,310,SPAN+40,36);
  // Long level ripples, a dark trough under each pale crest: the mark that says water at a glance.
  for(let i=0;i<90*BROAD;i++) {
    const x=WEST+r()*SPAN, y=311+r()*35, long=10+r()*38, tilt=r()*1.4, wide=.6+r()*1;
    line(x,y+1.5,x+long,y+1.5-tilt,"#060f2440",wide+.4);
    line(x,y,x+long,y-tilt,i%3?"#8fb0dc5c":"#ccd6fa78",wide);
  }
  for(let i=0;i<46;i++) {
    const y=306+r()*40, spread=(8+(y-300)*.9)*(r()-.5)*2, x=MOON_X+spread, long=3+r()*11;
    line(x-long/2,y,x+long/2,y-r()*.8,"#e6ebff"+Math.round(70+150*(1-Math.abs(spread)/50)*r()).toString(16).padStart(2,"0"),.7+r()*.9);
  }
  g.restore();
  // Both banks: a dark wet edge, and grass leaning over the near one.
  for(let i=0;i<130*BROAD;i++) {
    const x=WEST+r()*SPAN, far=i%3===0, y=far ? 304+8*Math.sin(x*.017+1.2)+r()*5 : 345+5*Math.sin(x*.02+.4)+r()*8;
    line(x,y,x-2+r()*5,y-(far?3:6)-r()*(far?4:10),i%4?"#0f2a3ad8":"#4f8086a0",.8+r()*.6);
  }
}
// Water gives the fire back: a broken warm path on the ripples, straight across from the hearth.
function riverWarmth(g: Brush,seed: number) {
  const r=washRandom(seed+41), {line}=brushes(g);
  g.save(); g.clip(new Path2D(RIVER));
  for(let i=0;i<70;i++) {
    const near=r(), y=348-near*near*38, spread=(10+(348-y)*1.1)*(r()-.5)*2, x=195+spread, long=4+r()*13;
    line(x-long/2,y,x+long/2,y-r()*.8,(i%4?"#ff9a52":"#ffd39a")+Math.round(40+190*(1-near)*(1-Math.abs(spread)/60)).toString(16).padStart(2,"0"),.8+r()*1.1);
  }
  g.restore();
}
// And the sky: pale streaks all across it, for an unfurled spirit to colour.
export function riverSheen(paint: Paint,seed: number,half: number) {
  const r=washRandom(seed+43);
  return paint(2*half,480,g=>{
    const {line}=brushes(g);
    across(half,g);
    g.save(); g.clip(new Path2D(RIVER));
    for(let i=0;i<120*BROAD;i++) {
      const x=WEST+r()*SPAN, y=306+r()*40, long=8+r()*36;
      line(x,y,x+long,y-r()*1.2,"#ffffff"+Math.round(30+110*r()*(1-(y-306)/60)).toString(16).padStart(2,"0"),.6+r()*1.2);
    }
    g.restore();
  });
}

// Outcrops of bare rock, split along a few fractures. The face on the open side of each fracture catches what light
// there is, and the face behind it stays in shadow.
type Outcrop={readonly rim: readonly (readonly [number,number])[]; readonly open: 1 | -1};
const OUTCROPS: readonly Outcrop[]=[
  {open:1, rim:[[-160,336],[-160,280],[-118,252],[-84,262],[-46,238],[-12,268],[4,250],[22,244],[36,216],[52,214],[62,240],[80,250],[92,232],[108,236],[118,262],[134,290],[150,336]]},
  {open:-1, rim:[[272,336],[290,300],[304,286],[316,250],[330,246],[342,270],[356,280],[370,254],[388,238],[402,236],[436,262],[470,240],[512,256],[550,284],[550,336]]}];
function crag(rim: Outcrop["rim"],r: () => number) {
  const path=new Path2D();
  rim.forEach(([x,y],i)=>{
    if(!i) return path.moveTo(x,y);
    const [px,py]=rim[i-1]!, steps=Math.max(1,Math.round(Math.hypot(x-px,y-py)/9));
    for(let k=1;k<=steps;k++) {
      const u=k/steps, rough=k<steps && y<334 && py<334 ? 4.5 : 0;
      path.lineTo(px+(x-px)*u+(r()-.5)*rough,py+(y-py)*u+(r()-.5)*rough);
    }
  });
  path.closePath();
  return path;
}
function rocks(g: Brush,seed: number,warm: boolean,lean: number) {
  const r=washRandom(seed+3), s=washRandom(seed+47), {line}=brushes(g);
  const alpha=(a: number)=>Math.round(255*Math.max(0,Math.min(1,a))).toString(16).padStart(2,"0");
  for(const {rim,open} of OUTCROPS) {
    const body=crag(rim,r);
    g.save(); g.translate(-open*lean,0);
    if(!warm) for(let i=0;i<4;i++) {
      g.save(); g.translate((s()-.5)*2.2,(s()-.5)*1.8); g.globalAlpha=.45; g.fillStyle="#1b2640"; g.fill(body); g.restore();
    }
    g.clip(body);
    if(!warm) {
      const settle=g.createLinearGradient(0,210,0,336);
      settle.addColorStop(0,"#3a4a7060"); settle.addColorStop(1,"#080e2280");
      g.fillStyle=settle; g.fillRect(-180,200,750,140);
    }
    // A fracture wanders down from the skyline, and the rock steps back along it.
    for(const [vx,vy] of rim.filter(([,y],i)=>y<300 && i%2===1)) {
      let x=vx, y=vy+2;
      while(y<332) {
        const nx=x+(s()-.35)*open*9+(s()-.5)*6, ny=y+7+s()*12;
        for(let i=0;i<7;i++) {
          const u=s(), fx=x+(nx-x)*u, fy=y+(ny-y)*u, reach=open*(4+s()*15), drop=(s()-.2)*9, wide=1.5+s()*4.5;
          if(warm) {
            // Stone takes firelight only on the faces turned toward the hearth, and less with every step away.
            const near=1-Math.hypot(fx-open*lean-MID,fy-404)/215;
            if(fy>250 && near>0) line(fx,fy,fx+reach,fy+drop,"#ff9c5c"+alpha(.5*near*s()),wide);
          } else {
            line(fx,fy,fx+reach,fy+drop,"#8d98c8"+alpha(.07+.3*s()*(1-(fy-210)/190)),wide);
            line(fx,fy,fx-reach*.7,fy+drop,"#060b1c"+alpha(.2+.25*s()),wide);
          }
        }
        if(!warm) line(x,y,nx,ny,"#050917b0",.9+s()*.8);
        x=nx; y=ny;
      }
    }
    g.restore();
  }
  // Grass where the rock meets the ground.
  if(!warm) for(let i=0;i<120;i++) {
    const left=i%2===0, x=left ? -8-lean+s()*160 : 270+lean+s()*132, y=330+s()*8;
    line(x,y,x-2+s()*5,y-4-s()*9,i%3?"#10293ad0":"#4f7f86a0",.8+s()*.6);
  }
}

// Long meadow grass, in tufts, with seed heads that catch the moon. The same blades are drawn again as firelight.
function meadow(g: Brush,seed: number,warm: boolean) {
  const r=washRandom(seed+3), {oval}=brushes(g);
  g.lineCap="round";
  for(let i=0;i<120*BROAD;i++) {
    const depth=r(), x=WEST+r()*SPAN, y=324+depth*46, tall=9+depth*17, blades=4+Math.floor(r()*5);
    const glow=Math.max(0,1-Math.hypot(x-195,(y-404)*1.6)/190);
    for(let k=0;k<blades;k++) {
      const lean=(r()-.5)*(10+tall*.9), h=tall*(.55+r()*.6), bx=x+(r()-.5)*7, seedHead=r()<.17, shade=r();
      const blade=()=>{ g.beginPath(); g.moveTo(bx,y); g.quadraticCurveTo(bx+lean*.2,y-h*.6,bx+lean,y-h); g.stroke(); };
      if(warm) {
        // Only the grass that leans toward the hearth is touched, and only lightly.
        if(glow>.05 && shade>.45) { g.strokeStyle="#ffb070"+Math.round(150*glow*shade).toString(16).padStart(2,"0"); g.lineWidth=.9; blade(); }
        continue;
      }
      g.strokeStyle=shade<.35?"#0f2b3ad0":shade<.8?"#2f5f66c8":"#6f9aa0a0"; g.lineWidth=.8+depth*.7; blade();
      if(seedHead) oval(bx+lean,y-h,.9+depth*.6,1.5+depth*.9,"#c3c8e2"+(shade>.5?"94":"58"));
    }
  }
}

function landmark(g: Brush,c: Model,seed: number,lean: number) {
  const {oval}=brushes(g);
  if(c.terrain==="river") river(g,seed);
  else if(c.terrain==="barn") { g.save(); g.translate(-lean,0); barn(g,seed); g.restore(); }
  else if(c.terrain==="meadow") meadow(g,seed,false);
  else if(c.terrain==="ridge") {
    rocks(g,seed,false,lean);
    for(let i=0;i<c.distant;i++) {
      const x=130+i*17,y=306-i%3*5;
      oval(x,y,9,8,"#ffad5036"); oval(x,y,2.2,2.2,"#ffbb77");
    }
  }
}

export function surroundings(paint: Paint,c: Model,seed: number,{half,lean}: Stand) {
  return paint(2*half,480,g=>{
    across(half,g);
    landmark(g,c,seed,lean);
    furnish(g,c,seed);
  });
}
// The firelight on the surroundings: on the far stones, and on whatever stands at this campsite.
export function warmth(paint: Paint,c: Model,seed: number,{half,lean}: Stand) {
  return paint(2*half,480,g=>{
    across(half,g);
    if(c.terrain==="barn") { g.save(); g.translate(-lean,0); barnWarmth(g,seed,lean); g.restore(); }
    else if(c.terrain==="river") riverWarmth(g,seed);
    else if(c.terrain==="ridge") rocks(g,seed,true,lean);
    else if(c.terrain==="meadow") meadow(g,seed,true);
    if(c.things.includes("fire pit")) stones(g,seed,false,true);
  });
}

function furnish(g: Brush,c: Model,seed: number) {
  const has=(thing: string)=>c.things.includes(thing);
  const {shape,oval}=brushes(g);
  if(c.tended) {
    const wear=Math.min(16,c.tended), r=washRandom(seed+7);
    if(has("fire pit")) {
      oval(195,420,39+wear,13+wear*.6,"#170f19ad");
      for(let i=0;i<wear*3;i++) oval(195+Math.cos(i*2.4)*(40+r()*17),420+Math.sin(i*2.4)*(14+r()*8),1+r()*3,1.7,"#201321bd");
    }
  }
  if(has("fire pit")) stones(g,seed,false,false);
}
