import { $ } from "./dom.ts";

// How the campsite is framed. The painting fills the page behind everything, and #view is the part of it left clear of
// words: the fire stands at the foot of that window, and the ground runs on beneath whatever is written below.
// The scene, its touch targets and its effects all take their places from here.
export const MID = 195, FOOT = 456;
// How far the painted land reaches either side of the fire, and the most of it any page may ask for.
export const REACH = 500;

export function camera() {
  const {left, top, width, height} = $("view").getBoundingClientRect(), page = document.documentElement;
  const x = left+width/2, foot = top+height, far = Math.max(x, page.clientWidth-x, 1);
  const scale = Math.max(far/REACH, Math.min(width/300, height/428), Math.min(width/390, .95), .1);
  // `half` is how much land shows to the farther side. The framing trees stand at the page's edges, `tuck` out from
  // where a 390-wide page would have them, and what a place is known by moves part of the way with them.
  const half = far/scale, tuck = half-MID;
  return {scale, x, foot, left, top, width, height, half, tuck, lean:Math.max(-20, Math.min(110, tuck)),
    tall:foot/scale, wide:page.clientWidth, high:window.innerHeight};
}
// Where a point of the painting falls in #view.
export function placed(px: number, py: number) {
  const {scale, width, height} = camera();
  return [width/2+(px-MID)*scale, height-(FOOT-py)*scale] as const;
}
