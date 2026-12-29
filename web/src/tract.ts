// The woods beyond the map, planted by the graphics card on a canvas the size of the page. Nothing here moves, so
// it is drawn once each time the page changes shape and never again.
import { Application, Sprite, Texture, isWebGLSupported } from "./pixi.min.mjs";
import { nursery } from "./canopy.ts";
import type { Standing } from "./woods.ts";

// Null where there is no graphics card to ask. `lost` is called if the card is taken away afterward.
export async function tract(canvas: HTMLCanvasElement, lost: () => void) {
  if (!isWebGLSupported()) return null;
  const app = new Application();
  await app.init({canvas, backgroundAlpha:0, antialias:false, autoStart:false, preference:"webgl"});
  const grower = nursery(), ground = app.stage.addChild(new Sprite()), washes = new Sprite();
  let bed = app.stage.addChild(grower.bed(1,1,false));
  app.stage.addChild(washes);
  canvas.addEventListener("webglcontextlost", lost, {once:true});
  const repaint = (layer: Sprite, picture: HTMLCanvasElement, wide: number, tall: number) => {
    const old = layer.texture;
    layer.texture = Texture.from(picture);
    layer.setSize(wide,tall);
    if (old !== Texture.EMPTY) old.destroy(true);
  };
  return {
    // The page, `wide` by `tall`: the ground painted, these trees standing on it, and the washes painted over them.
    show(wide: number, tall: number, under: HTMLCanvasElement, trees: readonly Standing[], over: HTMLCanvasElement) {
      app.renderer.resize(wide,tall,Math.min(2,devicePixelRatio));
      repaint(ground,under,wide,tall); repaint(washes,over,wide,tall);
      // A bed is only as large as it was made.
      const old = bed;
      bed = app.stage.addChildAt(grower.bed(wide,tall,false),1);
      old.destroy();
      grower.plant(bed,trees);
      app.render();
    },
    destroy() {
      canvas.removeEventListener("webglcontextlost", lost);
      for (const layer of [ground,washes]) if (layer.texture !== Texture.EMPTY) layer.texture.destroy(true);
      grower.release();
      app.destroy(false, {children:true});
    },
  };
}
