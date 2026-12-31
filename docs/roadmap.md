# Spark Forest · Playtest and development plan

[Product strategy](strategy.md) · [Playtest guide](../.agents/skills/spark-forest/references/playtest.md) · [Research notes](research.md)

## Still to do

Follow the [strategic plan](strategy.md#investment-order). Keep the current build as the comparison for each design change.

- [ ] Finish the outstanding acceptance checks for [Milestone 3](#milestone-3-a-place-by-firelight) and [Milestone 4](#milestone-4-the-forest-at-a-glance).
- [ ] Capture an [uncoached first visit and a return](../research/baseline/README.md#first-visit-and-return). Record the first attempted spell, what the visitor expected to persist and any help offered. Include visits without teaching.
- [ ] Compare [verbal and visual review](../research/baseline/README.md#private-visual-review) with fresh visitors. Keep the default verbal until visitors can tell what the forest will remember and what others can see.
- [ ] Run the gift comparison below with fresh participants. Record their own descriptions before asking about the spell.
- [ ] Review the evidence together. Pick one change to keep or revert, document the reason and identify the next unanswered question.

Two tools are ready for these: a [repeatable kernel benchmark and deterministic lesson replay](../research/baseline/README.md), and a check of the [opt-in private demonstration](../test/replay/scenarios/share-or-cast.json) across two browsers.

For a comparison across communities, [record the founding history of each repository fork](research.md#independent-forests), its population and what each successor could discover. Test that teaching in one forest leaves the others unchanged unless the study explicitly introduces those words.

In [Experiment 13](../research/thirteen/README.md) one resident named a routine spontaneously. [Experiment 14](../research/fourteen/README.md) reduced accidental teaching, and [Experiment 15](../research/fifteen/README.md) gave a caretaker repeated opportunities to name a routine. Neither follow-up established why someone would want to invent a spell. Start with the uncoached visit above before demonstrating any magic.

## The next decision

**When does another visitor’s change feel like a gift?**

Compare two versions of a return. In both, someone has learned a phrase that
lights the fire and turns the lichen gold. In one forest the visitor has used it
in the familiar campsite. In the other they used it elsewhere and left the
familiar campsite as it was. Put out both fires before the return. Match wood supplies,
the available words, clock and starting landscape across conditions.

[Experiment 10](../research/ten/README.md) asks a related question about
newcomers. It varies what a model resident sees before choosing an action.
Here the player already knows the place. Watch whether they keep, extend or
reverse the visitor’s change, then ask what they wanted to preserve.

### Try it without giving away the words

In a disposable forest, let someone choose a name and make a place they like.
Ask them what they want to keep. Record the place and their words, then prepare
the comparison outside their view. Use a different first encounter for each
condition. Describe any scripted visitor as part of the setup in the debrief.

- To a returning player, say “You have another evening here. What would you like to do?”
- To a visitor with only the place name, say “Someone told you about this place. See what you can learn about it. Leave it as you like.”

Observe the first choice before offering a cue. Does the player inspect the
Chronicle, try a variation, restore something, make another campsite or simply stay?
Ask what they noticed, what they would keep and what they would miss if nobody else
could visit. Choosing to leave a place alone is a valid outcome.

For a shorter check, use the [Cinder Vale scene](../.agents/skills/spark-forest/references/playtest.md#hand-the-choice-to-a-player).
Ask what happened at the last fire, then what could help now. Compare restoring
warmth alone with leaving the lichen a new color. Someone with only the name can now enter
and act. Take separate notes on looking, entering and actually changing the place.

On a physical phone, check keyboard dismissal, rotation and backgrounding. On
desktop, check focus after search and keyboard access to the details.

### What the current build establishes

| Scripted scene | Observed result | Still unknown |
| --- | --- | --- |
| [Opening and map lookup](../test/arrival.ts) | After a lookup, a tap at the home circle returns to the current campsite across four viewport sizes. The names stay separate. | Now that the two names are asked for on separate screens, will a new visitor tell them apart? |
| [Asking about a shared spell](../test/arrival.ts) | The same fire question gets advice before teaching and a preview afterwards. Cancel keeps three logs, Cast uses one and Undo restores it. | Do visitors asking “Can you …?” want an explanation or immediate action? |
| [Return by name](../.agents/skills/spark-forest/scripts/check_return.ts), combined journey | A guest saw “wake the coals” and its recorded effect at Cinder Vale across three screen sizes. Looking made no move. | Will someone seek out the words behind a change? |
| Returning to cold ash | The local Chronicle held the original. Looking up Moss revealed the variation. Relighting with kindling and a spark cost no wood. Only the variation turned the lichen yellow. | Would someone look for the variation and keep the yellow? |
| [Two browsers at one fire](../test/replay/scenarios/last-log.json) | Only the tab that made the change could undo it. A newer change expired that choice. Two requests for one remaining log resulted in one log added and one refusal. | Can players explain which change they can undo? |

These checks use Chromium and disposable forests. They establish available choices.
They cannot establish what people would enjoy.

### Decide from what happened

- If players misread what changed, check the [Chronicle](../chronicle.py) and the map against a recorded turn before adding more text.
- If they want to restore one detail, try a named phrase that touches only that detail. Check whether the rest survives.
- If unwanted changes undo a reason to return, compare a reversible change with a suggestion a visitor can leave for later. Decide separately for tending, redecorating and renaming.
- If shared care works, follow the idea into [another campsite](../.agents/skills/spark-forest/references/playtest.md#one-phrase-two-campsites) and see whether the variation travels back.

## Other scenes worth protecting

Choose a scene when the change touches it. The [playtest guide](../.agents/skills/spark-forest/references/playtest.md) maps each to code and repeatable checks.

### Arrival and first return

- In empty woods, ask someone to make a campsite they would like to revisit. Observe the first choice after lighting. Repeat with a rich vocabulary and watch for room to invent.
- At embers with a last log, preview a taught way to tend. Spend exactly one log on use. With no wood, a blocked request leaves the campsite and the phrase's standing intact. At a pit that was put out, kindling and a spark relight it at no cost and leave the lichen as it was.
- Interrupt a lesson. Reload the same tab and review the restored draft. In another tab, correct a spell woven into a pending lesson. The woven review should ask again. A review with the same steps written out should still accept approval. A delayed reply must leave newer typing alone.

### A name worth remembering

- Propose “Mosslight”. Looking up a missing name leaves the forest alone. Entering a new name makes a campsite. A second visit by name reaches the same campsite. A conflicting rename stays editable. Check the greeting and the Chronicle after a rename. Old passages keep the name in use at the time.
- Start in a fresh browser. A partial name reveals no new place. An exact name reveals its fire. Anyone can read a witnessed use. A player in another campsite can preview it there. Preserve unfinished input. Enter explicitly before acting at the place you found.
- Give a name on the way in, then come back in a fresh browser without one. The Chronicle should name the first visit and call the second someone. A name that passes for the spirit is refused before anything happens.
- Revisit after undo, a correction, renaming and regrowth. Retire misleading examples and stale markers. One new discovery merits one response.

### Trust in a shared language

Any visitor can change a phrase that others use. Watch whether people meet a changed word with delight or annoyance, and whether the book’s account of who changed it is enough.

**Can someone predict the next cast before sharing?** The [scripted comparison](research.md#two-ways-to-keep-a-look) verified both outcomes. The woven cue is live. Keep the extra sentence for plain steps in a disposable prototype until we observe people using it.

Start with a lit fire so the spirit can change color. Give each person one goal without suggesting a command.

- “You like how Fern changes the look. You’d like the fire kept going with it.”
- “You’d like tonight’s silver for another evening.”

Record the first unassisted choice, including a decision to leave things alone. Use separate first encounters for the current plain review, the proposed wording and the unchanged woven review. Balance the two goals across groups. If you supply a review, keep the spell name and starting scene fixed and record it separately from a player’s own invention.

Before approval, ask what they expect. Then ask “Tomorrow ‘moonlichen’ means just ‘turn copper’. With a lit fire, green lichen and a clear sky, what would your spell do next time? What told you?” Record color, sky, fire and reasoning before showing the result. Ask who could use the spell and what could still change it. Leave room to revise or decline.

Look for more correct predictions for plain steps with the woven prediction intact. Rethink the sentence if people infer that a shared spell is private or permanent, or find it harder to edit or decline. Record preference separately.

- Compare two uses while a teacher is away. Return with the conversation busy or the news hidden. Check that notices wait and that the next unread one survives reload. Exclude refused, unchanged, reversed and forest-ending actions from positive credit.
- Replay the [correction comparison](research.md#when-a-correction-travels). Check a longer phrase before and after a nested correction. A color alone can look like success while the fire fades.
- Separate regrowth from a process restart. Check that confirmed language survives both. Try the old name and bookmark again. A new place must not inherit the old chapter’s activity.

### Feeling at home

- Compare fresh and well-tended campsites at the same fire stage, then vary only the fire. Can a player distinguish the worn path and charcoal from the current warmth?
- Try “moonlichen” in two differently named places. Check what traveled, what stayed local and whether someone can change one part without losing the other. Test restoring the original color after a reload.
- Use the [visual study](../.agents/skills/spark-forest/references/playtest.md#visual-study) to compare PixiJS and SVG from the same [place data](../web/src/campsite-model.ts). Verify the fire, wood, lichen and spirit on a physical phone and desktop. Measure time to first interaction, memory and responsiveness with motion on and off. Try losing graphics support with a draft open.
- **Open performance issue: the game's files are never cached.** The [server](../server.py) sends the page, styles and modules without `Cache-Control`, `ETag` or `Last-Modified`, so every visit downloads all 30 files again: 413 KB compressed, 251 KB of it PixiJS. Measured on 27 December 2026 in Chrome with an emulated slow 4G connection (1.6 Mbps, 150 ms) and a CPU slowed four times: a returning visitor sees the SVG campsite at about 1.5 s and the painted one at about 3.7 s, and PixiJS takes until about 3.0 s to arrive. A first visit and a later one take the same time. Not yet measured on a real phone. Caching is its own piece of work.
- **Unresolved test-environment issue: the sound journey sometimes hears nothing.** [`test/sound.ts`](../test/sound.ts) failed “Silent master” once in a full run on 28 December 2026 and once on 24 December, at its first check, straight after sound is switched on, and passed on every run since. The game's audio was correct in about 24 instrumented runs. A saturated processor, a page stalled for 1.5 s and the journey before it were each tried and did not reproduce it. The cause is not proven. The failure message now carries the audio clock, the context states and the eight sample peaks, so the next occurrence shows whether the browser's audio clock ran while the meter listened. It happened a third time on 29 December 2026, in a full run while other containers held the machine at a load average near 68. That message read “Audio clock 0.000 s to 0.000 s over 330 ms, running to running”, with every peak 0: the context called itself running and its clock had not moved. The journey passed twice on its own straight afterwards, still under load. One observation fits a starved audio thread and does not establish it. It has not been reproduced on demand, and no run has yet been made on a quiet machine since.

## Painted campsite milestones

The painted campsite follows one direction: moonlit watercolour, lit by meaning. The moon stays cool, firelight means safety, orange at the treeline means danger, and lichen colour means memory. Each milestone was reviewed from screenshots before it closed.

- **Milestone 1, firelight and danger.** Closed 26 December 2026.
- **Milestone 2, the spirit unfurls into the sky.** Closed 28 December 2026. The SVG fallback shows a still aurora and is simpler by decision.
- **Milestone 3, a place by firelight.** Approved 29 December 2026, with one acceptance item outstanding.
- **Milestone 4, the forest at a glance.** Approved 29 December 2026, with one acceptance item outstanding.

### Milestone 3: a place by firelight

**Scope completed.** The painted campsite's barn, pit stones, logs, river, ridge rocks, meadow and kindling are repainted in [`procedural.ts`](../web/src/procedural.ts) and placed by [`watercolor.ts`](../web/src/watercolor.ts). Each takes firelight by what it is made of, on a layer of its own that rises and falls with the fire: water gives back a broken path, stone warms on the faces turned to the hearth, boards take it nearest the fire, grass catches an edge. Under an aurora the river carries a little of its colour. Kindling is an armful of pale sticks, and a log shows as a log from the moment it is on the fire, including during the five minutes a sparked fire is still catching.

**Left alone by decision.** The SVG fallback is unchanged. Birch trunks stay cool at an ordinary fire and warm only as a fire nears escape. The barn door is closed; the old lit doorway repeated that a fire was lit. Fireflies, steam and a reward for putting a fire out wait for a later milestone. No game rule changed.

**Evidence, 29 December 2026.** Run on an image built from the final source, which matched it in all 47 shipped files before and after.

- Typecheck, 106 unit tests, property tests, 109 Python tests, the campfire rules, research tests and invariants passed. The real-kernel suite passed. All 42 replays matched with two workers. The contract samples passed fresh and saved, with no new reply shapes. Accessibility passed on phone and desktop sizes.
- Eight of nine browser journeys passed in the full run. The sound journey failed once and is recorded under [Feeling at home](#feeling-at-home). The kernel's generated-lesson tests could not start in that run because the scratch copy of Hypothesis was damaged; they passed, 2 of 2, once it was reinstalled.
- The [visual study](../test/visual/check.ts) gained checks that firelight reaches each landmark lightly and gathers toward the hearth, that none lands beyond the hearth among pines or birches, that kindling is paler and slighter than a log, that laid kindling shows in the pit, and that a log on catching kindling shows.
- Pines and birch are identical, pixel for pixel, to the captures taken before the milestone outside the pit and logs, at phone and desktop sizes, unlit, laid, burning, near escape and under an aurora. The sky, moon, mountains and aurora are identical on every terrain. The fallback's source and styles are byte-identical.
- In the real game all six terrains were played from arrival through laid kindling, a spark, one log, three logs and late danger at phone and desktop sizes, and once more with reduced motion, with no page errors.
- A desktop GPU held 61 frames a second, with a worst frame of 17 ms, on pines, river, ridge, meadow and barn at both sizes, burning, near escape and under an aurora. Painting a campsite for the first time took 21 to 31 ms.

**Outstanding.**

- **Physical-device verification has not been done.** Every phone result above is a desktop browser at a phone's size. Frame rate, sharpness and how the darker river reads on a real phone are unverified, and this is the one open acceptance item.
- The new lighting and kindling checks run against the study page, not the real game.
- Birch frame rate was not measured.
- The full run shared the machine with other containers. It has not been repeated on a quiet machine.
- Late danger in the real game was captured at an urgency of 0.73, where the study sheets use 0.9.
- One log and three logs look alike in the pit. They differ by the dry wood left beside it, as before this milestone.

### Milestone 4: the forest at a glance

**Scope completed.** The map shows how every fire burns, to anyone, and a lit fire can be followed to its campsite without knowing its name. A light shows the way there; a name shows the way back. The mechanism and what the reply discloses are in [the architecture](architecture.md#following-a-light).

- A fire just caught, a fed fire, embers and a fire put out differ by shape, not only colour. Danger begins at minute 45 on the map as it does at the campsite: sparks and smouldering ground past the stones, then crowns catching in a widening broken ring.
- Lichen marks the forest's heart, where an ember used to be taken for a fire. Names move off a neighbouring fire's danger. Fires that stand close keep smaller pools of light, so fourteen read as fourteen.
- A young forest is framed up to twice as close, by its age, the fires that show and where the visitor is.
- Each distant fire is a 44-pixel control that says how it burns. Fires on one spot are offered one by one, and so is one on the very spot where the visitor is. The spoken description says what can be seen, most urgent first, and never what may come of it.

**Left alone by decision.** Fire rules and timing, the ten minutes of fireflies, the spirit's dialogue and memory, and how a campsite with a fire lately put out is entered.

**Known limits.**

- **Not verified on a physical phone.** The opening map was seen in mobile Safari in Apple's iPhone Simulator. Every other phone result is a desktop browser at a phone's size.
- The painted ground is softer at the closest framing on a dense screen, and a new campsite can only be placed inside the frame.
- Following a light replaces the one campsite the browser remembers. The way back is its name; the browser's Back button does not return there.
- The place chosen for every campsite, found or not, is still in the public reply, as it was before.

## Open play

Access is open by design. Keep these operational questions separate from proof that a particular story works.

- Check arrival from the public link on a phone and desktop. Keep scripted visits, public lessons, loss and recovery exercises in disposable forests.
- Verify that people understand that names, lessons and outcomes are shared before confirming. Establish a reporting route and rehearse responding to a harmful expression without damaging unrelated lessons.
- Rehearse recovery against an isolated copy of persistent state. Check confirmed lessons, interrupted actions, aliases and bookmarks after restarting the service.
- Measure simultaneous arrivals and time from a spoken request to a visible result. The [server](../server.py) handles HTTP requests serially. The [browser](../web/src/app.ts) can supersede a slow poll. Test under load before drawing conclusions about capacity.

## Playtest record

Keep observations anonymous. Use a fresh record for each comparison.

| Record | Include |
| --- | --- |
| Source | Scripted / agent / human. Who chose the words and actions? |
| Scene | Build, browser, device, clock, starting campsite, vocabulary and notice history |
| Intention | Goal given, alternatives available and what would count as success |
| First choice | What fit on screen, first hesitation, action and any assistance |
| Consequence | Expected and actual effect, cost, next choice and what was remembered |
| Decision | Keep, change or investigate, with evidence that could reverse the decision |
