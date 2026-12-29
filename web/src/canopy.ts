// Trees laid down by the graphics card instead of the brush: every crown is a stamp from one sheet cut by woods.ts,
// coloured and placed as that tree stands. The map and the woods beyond it are planted the same way, so they meet
// without a join.
import { CanvasSource, Particle, ParticleContainer, Rectangle, Texture } from "./pixi.min.mjs";
import { CELL, CROWN, MOON, SORTS, stamp, stamps, type Standing } from "./woods.ts";

export function nursery() {
  const sheet = new CanvasSource({resource:stamps(), autoGenerateMipmaps:true});
  const cut = (column: number, row: number) => new Texture({source:sheet, frame:new Rectangle(column*CELL,row*CELL,CELL,CELL)});
  const crowns = [0,1,2,3].map(row => Array.from({length:SORTS}, (_,column) => cut(column,row))), disc = cut(0,4);
  // One stamp, `r` across at its crown, in a colour and at a strength.
  const lay = (texture: Texture, x: number, y: number, r: number, [tint,alpha]: readonly [number, number]) =>
    new Particle({texture, x, y, anchorX:.5, anchorY:.5, scaleX:r/CROWN, scaleY:r/CROWN, tint, alpha});
  return {
    // A soft round stamp, for shadow and for light.
    disc, lay,
    // Somewhere to lay stamps, `wide` by `tall`. `moving` if their colour will change once they are down.
    bed: (wide: number, tall: number, moving: boolean) => new ParticleContainer<Particle>({texture:disc, boundsArea:new Rectangle(0,0,wide,tall),
      dynamicProperties:{position:false, color:moving}}),
    // Replaces whatever stands in a bed with these trees. Every shadow lies under every crown, and the trees come
    // small to tall, so the tall stand over the small.
    plant(bed: ParticleContainer<Particle>, trees: readonly Standing[]) {
      bed.removeParticles(0,bed.particleChildren.length);
      const stand = trees.map(tree => ({...tree, ...stamp(tree.at,tree.tone,tree.lift,tree.alpha)}));
      for (const {x,y,r,shadow} of stand) bed.addParticle(lay(disc,x-MOON[0]*r*1.1,y-MOON[1]*r*1.1,r*1.15,shadow));
      for (const {x,y,r,row,column,body,lit} of stand) bed.addParticle(lay(crowns[row]![column]!,x,y,r,body), lay(crowns[row+1]![column]!,x,y,r,lit));
    },
    release() { sheet.destroy(); },
  };
}
