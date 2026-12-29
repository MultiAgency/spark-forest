---
name: spark-forest-visuals
description: >-
  Review or refine Spark Forest's watercolor campsite across PixiJS and the SVG
  fallback. Use for requests like "make it cozier", "the campsite looks flat",
  "make the fire feel like it's dying", "the aurora hides the text" or "make it
  crisp on Retina". Covers lighting, atmosphere,
  particles, framing and rendering performance. Route layout and focus to the
  game UI guide, grammar to spark.py and Chronicle memory to chronicle.py.
---

# Spark Forest Visuals

Start with what a visitor should notice or feel. Inspect that moment in a
disposable forest before editing. For an audit, leave the build and saves
untouched. Use [Art direction in play](../spark-forest/references/art-direction.md)
for the medium, light hierarchy and examples.

## Match the words to the effect

| What the player says | What to try | How to judge it |
| --- | --- | --- |
| “It looks flat.” | Offset translucent washes, soften distant pines and keep a crisp foreground edge over the paper grain. | Can you pick out three depth bands in both renderers? |
| “Make the fire feel like it's dying.” | Tie ember size, brightness and the radius of the ground light to the hearth stage. | Can you tell burning, embers and cold apart in grayscale? |
| “Make it cozier.” | Quiet the background, keep the warm pool of light close to the hearth. Leave cool space around the spirit. | Can you still identify the fire pit and the fallen wood? |
| “The aurora washes out the text.” | Separate ground light from the air. Check the sky layer and reply backdrop before changing text color. | Do surviving traces stay visible and replies retain at least 4.5:1 contrast with mist and aurora together? |
| “It looks blurry on Retina.” | Check dynamic `devicePixelRatio`, cached texture resolution and the SVG viewBox crop on resize. | Inspect the thread tips, stones and text at actual play size. |
| “It drags on my phone.” | Compare the busiest moment with the heavy effect off. Cache soft gradients, cap spores or reduce overdraw if the measurement warrants it. | Report frame pacing and which device ran the scene. |

## Follow the drawing

Trace the [shared model](../../../web/src/campsite-model.ts) through
[campsite state and renderer switching](../../../web/src/campsite.ts). Keep one
meaning for fire, fallen wood, sky and posture across both paths.

- **PixiJS** uses [grove](../../../web/src/grove.ts) for light, motion and canvas
  resolution, [watercolor](../../../web/src/watercolor.ts) for layers and spirit
  pose, and [procedural textures](../../../web/src/procedural.ts) for painted assets.
- **SVG** uses [vector art](../../../web/src/art.ts) and [game styles](../../../web/game.css).
  It is the simpler drawing on purpose: give an effect a still equivalent that preserves state, silhouette and value.
- **Shared cues** include the unfurled sky's shapes, colours and timing in the shared model and recall spores in
  [effects](../../../web/src/effects.ts). Check both before adding particles.
  For layout or focus, see [Game UI and interaction](../spark-forest/references/game-ui-ux.md).
- **Forest map.** [Rings](../../../web/src/rings.ts) positions the painted campsites. The [map](../../../web/src/map.ts) overlays their controls. After search and resize, verify alignment by tapping the visible marker in the [arrival journey](../../../test/arrival.ts). Check the plain drawing as well as PixiJS.

## Write PixiJS

Read the official `pixijs` skill's reference router before changing Pixi code:
the installed `pixijs` skill, or
[skills/pixijs](https://github.com/pixijs/pixijs-skills/tree/main/skills/pixijs).
The pinned archive in the [asset script](../../../scripts/prepare_pixi.py) is the
version authority. Check upstream docs against it before using a newer API.

Project conventions the official skill can't know:

- Paint textures once with canvas 2D through `paint()` in the grove and destroy
  what you replace. The campsite loads no image assets.
- Draw only from the shared model. Game meaning (a spell's sprig, the fire stage)
  arrives as data and both renderers read it the same way.
- Keep input, focus and labels in the DOM. The canvas stays `aria-hidden`.
- Under reduced motion the grove renders on demand with the ticker stopped.

## Verify in play

1. From the repository root, follow “Browser journeys” in the
   [playtest guide](../spark-forest/references/playtest.md). Use
   [withForest](../../../test/browser.ts) for a fresh disposable game. It runs
   `python3 -B scripts/check_startup.py <url> --mode regular` before the browser
   callback. Keep captures outside the checkout, at absolute paths.
2. Open `/?review=visual` at that URL. This enables private lesson previews.
   Compare the proposed color on the spirit’s threads with the saved lichen
   color, then decline or edit it as in the [rendering check](../../../test/rendering.ts).
3. Hold the clock, terrain, hearth, fallen wood and sky fixed for each pair.
   Wait for `#view.pixi #grove`, then switch with
   `await (await import("/campsite.mjs")).useWatercolor(false)` in the page
   and verify `#scene > svg`. Pass `true` to return. Capture the first view
   before scrolling at `320×568`, `375×812` and `1440×900`. Repeat after any
   change. Include grayscale, a clear-sky comparison and reply contrast.
4. For renderer, DPR and WebGL loss checks, run `./run.sh study` and
   `node test/visual/check.ts` in separate terminals. The
   [study](../../../test/visual/check.ts) uses fixtures at `/study`. Verify
   live review behavior in the regular game.
5. For short Pixi effects such as arrival glints, call `page.clock.install()`
   before loading the study, then step with `page.clock.runFor(ms)`. The ticker
   follows the fake clock, so spell and plain frames compare exactly. CSS
   animations in the SVG path keep real time, so check their attributes instead.

Report **Observed** screenshots, states, measurements and test outcomes,
**Inferred** causes or improvements, and **Unknown** physical phone GPU and
thermal behavior or subjective feel unless tested directly.
