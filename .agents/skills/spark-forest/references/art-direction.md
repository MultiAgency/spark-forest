# Art direction in play

Start with a moment that makes the player's question visible. Can a returning
visitor see that someone turned the lichen silver? Can they tell how many
logs are left? Does the spirit come out of its tree when a fire is lit?

## A handmade watercolor forest

Let darker trunks and the ground show through translucent washes. Use soft
pigment edges, fine paper tooth and slight offsets between layers. Keep enough
hard edges to describe the ring of stones, the ends of logs and the
spirit's face. Avoid pure black contours, neon gradients and grain that crawls
as the view changes size. Carry the palette into the reply area while keeping
letterforms clean.

Compare PixiJS and the SVG fallback at play size. SVG can suggest the same wash
with a few overlapping shapes and gradients. Preserve the landmarks, their
relative brightness and the balance of warm and cool light even when WebGL
disappears mid-turn.

## A magical campsite with a clear center

Give each light a job. If several compete, quiet the background first.

1. **Hearth fire** anchors the campsite. Kindling alone fades to cold ash
   after five minutes. With a log, follow the blaze through steady burning
   to embers. Pull the warm pool in as the flame shrinks. Keep the last
   embers distinct from cold ash. Fireflies appear briefly after dousing.
2. **Fire pit, fallen wood and local spells** show what happened here. The
   stone ring, the logs lying on their sides and a change to silver or copper
   lichen should each have a recognizable shape or surface without needing
   another halo. When a spell creates a fire pit, its Chronicle blossom opens
   on the ground in front of the pit. When it changes the lichen, the blossom
   opens on the spirit. Keep the spell’s petal color and its family’s leaf
   color. Plain requests keep the green glints. In a private lesson preview,
   show the proposed color on the spirit’s threads while its body keeps the
   current color. The fire and sky always show the live campsite.
3. **Spirit and spores** draw the eye with delicate, cool movement. Let the
   spirit become more prominent when listening, learning or casting. Reserve
   golden threads for memory.
4. **Aurora** is the spirit unfurled into the sky: tall folded curtains in the
   spell's colour that rise from above the spirit, behind the ridge and trees.
   Keep the moon cool and clear, and a fire near escape unmistakable under
   gold, orange and red.

View the same frame in grayscale. Find the hearth, the spirit and each surviving
spell trace by value and silhouette. Compare with the sky clear. If a fallen log
blends into a trunk, check the value of the wood against its background.

## Calm presence

At rest, leave space around the spirit. Give drifting spores varied lifetimes,
soft fades and a strict particle cap. Keep ambient fireflies and hearth sparks
visually distinct from the spirit's short burst of recall spores.

## Three bands of depth

- **Foreground** framing trunks and low foliage overlap the edge of the view.
  Keep their silhouettes clear of the player's work.
- **Midground** ground the fire pit and fallen wood at
  compatible scales. Keep their contact shadows and pools of light on the ground.
- **Distance** soften the trees and ridges with atmospheric wash. Leave room
  for the aurora above the canopy.

Compare a clear sky with the aurora. Look for a pale veil over
the spirit, fire or fallen wood. Check the tallest tree and longest arrival
greeting against the UI bar before scrolling. Measure reply text against the
brightest background directly behind it with the sky lit and clear. Aim for at
least 4.5:1 contrast throughout.

## Crisp and smooth on a phone

Inspect `320×568`, `375×812` and `1440×900` in CSS pixels. Record the device
pixel ratio (DPR), CSS bounds and canvas backing size. Vary DPR from 1 to 2 to
3 and back to 1, including a change with the same CSS size. PixiJS caps
resolution at 2×. Check the SVG crop, fine threads, stone edges and text at
each size. Look for clipped objects and shimmer during resizing.

Compare frame pacing in the same campsite with the heaviest effect on and off.
Budget about 16.7 ms per frame for 60 fps on desktop and aim for a steady 30+
fps on constrained phones. If a wash is costly, cache paper grain or gradients,
bound the spore count or narrow the redraw area. Recheck the silhouette and
lighting after each tradeoff.

Desktop emulation can verify framing and DPR. Physical phone GPU load and
thermal slowdown require a sustained run on the device. Keep those results and
human impressions separate from scripted observations.
