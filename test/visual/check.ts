// Run against the local study. No players, public lessons or saved turns.
import assert from "node:assert/strict";
import { chromium, type Browser, type ElementHandle } from "playwright";
import type { Forest } from "../../web/src/contract.ts";

// A fixture writes only the parts of a forest that the drawing reads. It is
// given its type once, in the page, where it reaches the drawing.
type Loose = Readonly<Record<string, unknown>>;

const url = process.argv[2] || `http://127.0.0.1:${process.env.PREVIEW_PORT || 8797}/study`;

async function check(browser: Browser) {
  const page = await browser.newPage({viewport:{width:390,height:844},reducedMotion:"reduce"});
  page.setDefaultTimeout(10000);
  const failures: string[]=[];
  page.on("pageerror",e=>failures.push(e.message));
  page.on("console",m=>{if(m.type()==="error")failures.push(m.text())});
  page.on("request",req=>{
    const path=new URL(req.url()).pathname;
    if(path==="/app.mjs" || path.startsWith("/art/") || path.startsWith("/api/")) failures.push(path);
  });
  const canvas=page.locator("#view.pixi #grove");
  // The painting lies behind the whole page. Compare it alone, without the controls over it.
  const shot=()=>canvas.screenshot({style:"#compare, header, #news, #keeper, #keeper *, #folio, #placard, #listen { visibility:hidden !important; }"});
  const toggle=async (name: string)=>{
    await page.click("#compare");
    await page.waitForFunction(n=>document.querySelector("#compare")!.textContent.startsWith(n),name);
  };
  await page.goto(url);
  await page.waitForSelector("body.study #compare");
  assert.equal(await page.locator("#picks").evaluate(n=>getComputedStyle(n).display),"grid",
    "The study stylesheet did not load");
  const first=await shot();
  assert.equal(await page.locator("#scene svg").count(),0);
  await page.reload();
  assert(first.equals(await shot()),"A fresh reload changed the procedural study");
  for(const [width,height] of [[375,415],[844,390],[390,844],[1440,900]] as const) {
    await page.setViewportSize({width,height});
    await canvas.waitFor();
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth &&
      document.querySelector("#form")!.getBoundingClientRect().bottom<=innerHeight+1));
    if(width===390 || width===1440) {
      const quiet=await shot();
      await page.fill("#text","tend the fire");
      assert(!quiet.equals(await shot()),"Recognition did not reach the painted spirit");
      await toggle("SVG");
      assert.equal(await page.locator("#spirit .rhizines").evaluate(n=>getComputedStyle(n).stroke),"rgb(255, 205, 101)");
      await toggle("PixiJS");
      assert.equal(await page.inputValue("#text"),"tend the fire");
      await page.fill("#text","");
      assert(quiet.equals(await shot()),"Recognition permanently changed the campsite");
    } else {
      await toggle("SVG");
      await toggle("PixiJS");
    }
  }
  // Chromium refreshes resolution media queries on a viewport change, so vary the width by a pixel.
  await page.setViewportSize({width:1100,height:540});
  const session=await page.context().newCDPSession(page);
  const original=await canvas.elementHandle() as ElementHandle<HTMLCanvasElement>;
  for (const deviceScaleFactor of [1,2,3,1]) {
    await session.send("Emulation.setDeviceMetricsOverride",{
      width:1100+deviceScaleFactor,height:540,mobile:false,deviceScaleFactor
    });
    await page.waitForFunction(({el,dpr})=>{
      const scale=Math.min(2,dpr);
      return devicePixelRatio===dpr && el.isConnected && el.clientWidth>0 && el.clientHeight>0 &&
        el.width===Math.round(el.clientWidth*scale) && el.height===Math.round(el.clientHeight*scale);
    },{el:original,dpr:deviceScaleFactor});
    assert.deepEqual(await canvas.evaluate(n=>[n.clientWidth,n.clientHeight]),[1100+deviceScaleFactor,540]);
  }
  await session.detach();
  await page.setViewportSize({width:390,height:844});
  assert(first.equals(await shot()),"Returning to 1× changed the campsite");
  const stages=new Set();
  for(const stage of ["Cold","Embers","Kindling","Blazing","Burning"]) {
    await page.getByText(stage,{exact:true}).click();
    const result=await shot();
    stages.add(result.toString("base64"));
    assert.equal(result.equals(first),stage==="Burning",stage);
  }
  assert.equal(stages.size,5);

  // Change exactly one input. Exercise the production snapshot boundary.
  const fixture=(change: Loose={},memory: Loose={})=>page.evaluate(async ([change,memory])=>{
    const {renderCampsite}=await import("/campsite.mjs");
    const c={name:"pine campsite",terrain:"pines",mark:"study",title:"Rowan",fire:"burning",lit:true,logs:3,
      things:["fire pit"],...change};
    renderCampsite({you:c.name,campsites:[c],...memory} as Loose as Forest,true);
  },[change,memory]);
  for(const terrain of ["river","meadow","birch","barn","ridge","pines"]) {
    await fixture({terrain});
    assert.equal(first.equals(await shot()),terrain==="pines",terrain+" terrain did not change the scene");
  }
  // A new colour crosses the old one even where motion is reduced. Let it finish crossing.
  for(const lichen of ["silver","copper","green"]) {
    await fixture({lichen});
    await page.waitForTimeout(500);
    assert.equal(first.equals(await shot()),lichen==="green",lichen+" lichen");
  }
  const wood=new Set([first.toString("base64")]);
  for(const logs of [2,1,0]) {
    await fixture({logs});
    wood.add((await shot()).toString("base64"));
  }
  assert.equal(wood.size,1,"Dry wood stays among the trees, however much is left");
  await fixture({tended:10});
  assert(!first.equals(await shot()),"Tending left no trace");
  // A fire left to its embers is painted differently at every step from its first warning to its escape.
  const warned=new Set<string>();
  for(const urgency of [null,0,.35,.55,.9]) {
    await fixture({fire:"embers",...(urgency===null ? {} : {sparks:true,urgency})});
    warned.add((await shot()).toString("base64"));
  }
  assert.equal(warned.size,5,"Each step of the danger should look different");
  await fixture({}, {phrases:["welcome home"]});
  const learned=await shot();
  assert(!first.equals(learned),"A lesson did not grow a filament");
  await fixture({}, {phrases:["welcome home"],last:{status:"merged",composed:true}});
  assert(!learned.equals(await shot()),"A woven meaning left no trace");
  // The spirit unfurls into the sky in the spell's colour, whole at once where motion is reduced, and is gone when
  // the answer ends. Both drawings show it.
  await fixture();
  const clear=await shot();
  const sky=()=>page.locator("#scene").getAttribute("data-sky");
  assert.equal(await sky(),"");
  await fixture({aurora:"gold"});
  assert.equal(await sky(),"gold");
  const gold=await shot();
  assert(!gold.equals(clear),"The painted sky did not answer");
  assert(gold.equals(await shot()),"Where motion is reduced the unfurled spirit hangs still");
  await fixture({aurora:"violet"});
  assert(!gold.equals(await shot()),"The aurora should take the spell's colour");
  await toggle("SVG");
  const hung=()=>page.evaluate(()=>[document.querySelectorAll('#scene [data-layer="sky"] path').length,
    document.querySelectorAll("#spirit .rising .spore").length,
    document.querySelector("#sheer stop")?.getAttribute("stop-color") ?? ""] as const);
  const violet=await hung();
  assert(violet[0]>150 && violet[1]===18,"The vector sky did not answer");
  await fixture({aurora:"gold"});
  assert.notEqual((await hung())[2],violet[2],"The vector aurora should take the spell's colour");
  await fixture();
  assert.deepEqual(await hung(),[0,0,""],"Clearing the aurora should restore the vector sky");
  await toggle("PixiJS");
  assert.equal(await sky(),"");
  assert(clear.equals(await shot()),"Clearing the aurora should restore the sky");

  // Each place answers the fire by what it is made of. Paint the firelight alone and measure where it lands:
  // nowhere beyond the hearth among pines or birches, and on a landmark only lightly, most on the side of the fire.
  const firelight=(terrain: string)=>page.evaluate(async terrain=>{
    const {warmth}=await import("/procedural.mjs");
    type Paint=Parameters<typeof warmth>[0];
    const paint=((w: number,h: number,fn: (g: OffscreenCanvasRenderingContext2D)=>void)=>{
      const g=new OffscreenCanvas(w,h).getContext("2d")!;
      fn(g);
      return g;
    }) as unknown as Paint;
    const c={terrain,things:["fire pit"],distant:0} as Loose as Parameters<typeof warmth>[1];
    const g=warmth(paint,c,7,{half:195,tuck:0,lean:0}) as unknown as OffscreenCanvasRenderingContext2D;
    // The landmarks all stand above the hearth. Light is counted by its opacity, as a share of full cover,
    // within reach of the fire and beyond it.
    const d=g.getImageData(0,200,390,170).data, sum=[0,0], area=[0,0];
    for(let y=0;y<170;y++) for(let x=0;x<390;x++) {
      const far=Math.hypot(x-195,y+200-404)>150 ? 1 : 0;
      sum[far]!+=d[(y*390+x)*4+3]!/255; area[far]!++;
    }
    return {all:(sum[0]!+sum[1]!)/(area[0]!+area[1]!), near:sum[0]!/area[0]!, far:sum[1]!/area[1]!};
  },terrain);
  for(const terrain of ["pines","birch"]) assert.equal((await firelight(terrain)).all,0,terrain+" took firelight beyond the hearth");
  for(const terrain of ["river","ridge","meadow","barn"]) {
    const {all,near,far}=await firelight(terrain);
    assert(all>.002,"Firelight did not reach the "+terrain);
    assert(all<.12,"Firelight floods the "+terrain);
    assert(near>far*1.5,"Firelight on the "+terrain+" should gather toward the fire");
  }
  // Kindling is an armful of pale sticks, and a log is a log.
  const [sticks,log]=await page.evaluate(async ()=>{
    const {campTextures}=await import("/procedural.mjs");
    type Paint=Parameters<typeof campTextures>[0];
    const paint=((w: number,h: number,fn: (g: OffscreenCanvasRenderingContext2D)=>void)=>{
      const g=new OffscreenCanvas(w,h).getContext("2d")!;
      fn(g);
      const d=g.getImageData(0,0,w,h).data;
      let cover=0, pale=0;
      for(let i=0;i<d.length;i+=4) if(d[i+3]!>200) { cover++; pale+=d[i]!+d[i+1]!+d[i+2]!; }
      return {cover:cover/(w*h), pale:pale/cover/765};
    }) as unknown as Paint;
    const {kindling,log}=campTextures(paint) as unknown as Record<string,{cover: number; pale: number}>;
    return [kindling!,log!];
  });
  assert(sticks.pale>log.pale*1.2 && sticks.cover<log.cover,"Kindling should be paler and slighter than a log");
  // And in the scene: a laid fire shows its sticks, pale against the bare pit and against burnt wood.
  const hearth=async (change: Loose)=>{
    await fixture(change);
    return page.evaluate(async data=>{
      const image=await createImageBitmap(await (await fetch("data:image/png;base64,"+data)).blob());
      const {camera,placed}=await import("/camera.mjs"), {left,top,scale}=camera(), [x,y]=placed(168,404), k=image.width/innerWidth;
      const g=new OffscreenCanvas(image.width,image.height).getContext("2d")!;
      g.drawImage(image,0,0);
      const d=g.getImageData(Math.round((left+x)*k),Math.round((top+y)*k),Math.round(54*scale*k),Math.round(20*scale*k)).data;
      let sum=0;
      for(let i=0;i<d.length;i+=4) sum+=d[i]!+d[i+1]!+d[i+2]!;
      return sum/(d.length/4)/3;
    },(await shot()).toString("base64"));
  };
  const bare=await hearth({fire:"",lit:false}), laid=await hearth({fire:"",lit:false,laid:true}),
    burnt=await hearth({fire:"cold",lit:false});
  assert(laid>bare*1.5 && laid>burnt*1.5,"Laid kindling should show pale in the pit");
  // For its first minutes a sparked fire is still catching. A log put on it then is seen on it.
  const catching=async (change: Loose)=>{
    await fixture({fire:"kindling",...change});
    await page.waitForTimeout(1500);
    return shot();
  };
  const alight=await catching({});
  assert(alight.equals(await catching({})),"Catching kindling should hold still where motion is reduced");
  assert(!alight.equals(await catching({fed:8})),"A log on catching kindling should show");
  await fixture();
  await page.fill("#text","unfinished words");

  // Interrupt an animated trip with a lesson, then lose the WebGL context.
  await page.emulateMedia({reducedMotion:"no-preference"});
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  const fed={logs:2,fed:8,fire:"blazing",lichen:"silver"};
  await fixture(fed);
  await fixture(fed,{phrases:["learned elsewhere"]});
  await page.waitForSelector("#scene.carrying #grove");
  await canvas.evaluate(n=>n.dispatchEvent(new Event("webglcontextlost")));
  await page.waitForSelector('#scene:not(.carrying) svg[data-heat="blazing"][data-logs="2"]');
  assert.equal(await page.inputValue("#text"),"unfinished words");
  assert.equal(await page.locator("#scene").getAttribute("data-lichen"),"silver");
  await fixture({fire:"cold",lit:false});
  await page.waitForSelector('#scene svg[data-heat="cold"]');
  assert.deepEqual(failures,[]);
  console.log("Study passed on mobile and desktop. Both renderers, five stages, six terrains, landmark firelight, kindling, dry wood, aurora, language and fallback.");
}

const browser = await chromium.launch({args:["--enable-unsafe-swiftshader"]});
try { await check(browser); } finally { await browser.close(); }
