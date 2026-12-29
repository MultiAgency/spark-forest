# Testing a choice in Spark Forest

| Kind of check | Where to start |
| --- | --- |
| Fast automated smoke checks | `npm test` and `python3 -B test.py` |
| Deep boundary checks | Run `python -B test.py --kernel` in the kernel environment or choose a disposable browser journey below. |
| Human observation | See **Hand the choice to a player** for `--play-guest` and `--play-return`. |

Start from the repository root. For an observed problem, reproduce the first mismatch. For a design question, name one competing explanation and change a condition that would distinguish them. Use a disposable forest. A loopback URL can still point at a real save.

Before testing a running build, verify the browser can load it. With PixiJS prepared, run `python3 -B scripts/check_startup.py http://127.0.0.1:8791 --mode regular` for the regular local game. It verifies the served assets, worker and public forest without entering a campsite. A stale process can serve the current HTML while returning 404 for its scripts. Keep scripted turns in the disposable journeys below.

## Choose the nearest check

| Player experience | Run first | Follow the decision |
| --- | --- | --- |
| First entry, a tap lands elsewhere or a question unexpectedly casts | `node test/arrival.ts` | See **Entry, map and first question** below. Compare the painting, the active control and the saved campsite. |
| Following a fire without knowing its name | `node test/follow.ts` | Check what is visible before following, entry by touch and keyboard, and a light going out between seeing it and choosing it. |
| A draft disappears, an answer arrives late or a review changes | `node --test test/conversation.test.ts` | [Conversation](../../../../web/src/conversation.ts) owns the prompt and turn. [Dialogue](../../../../web/src/dialogue.ts) sends requests. [Controls](../../../../web/src/controls.ts) display the result. |
| A player wants to name several recent steps | [share-or-cast](../../../../test/replay/scenarios/share-or-cast.json) and [teach-revise](../../../../test/replay/scenarios/teach-revise.json) replays | After six turns, say “Call that emberveil”. Decline, share and revise in separate attempts. Check that approval never repeats the steps. |
| Learning and casting sound alike or a sound setting is lost | `node test/sound.ts` | Compare the last note of the same spell. Reload with sound on and off, then try a first gesture. |
| The greeting recalls a change that no longer shows | `python -B test.py --kernel -k test_arrival`, then the [undo](../../../../test/replay/scenarios/undo.json) and [return-visit](../../../../test/replay/scenarios/return-visit.json) replays | Compare `arrival_memory` with a map lookup after undo, replacement or a fire going cold. The greeting needs a surviving trace and leaves the spell unnamed. |
| The spirit misreads the hearth or interrupts typing | `dialogue` below | Compare `game.Dialogue.listen` with the visible stage. Check that listening leaves available actions in place, then type a new request. Check the [cost](../../../../actions.py) and the saved turn. |
| A borrowed look changes too much or feels identical everywhere | **One phrase, two campsites** below | Compare the approved steps, the saved change and its appearance in each place. |
| Can someone predict which spell will follow a correction? | **Two ways to keep a look** below | Record a prediction before approval. Then compare fresh previews, casts and the earlier record. |
| A visitor knows only a campsite’s name | **Hand the choice to a player** below, then `transfer` | Compare `game.place_memory` with the [map](../../../../web/src/map.ts). Verify that the reported effect occurred there and that a partial name clears it. |
| A teacher returns after someone adapts their words | `transfer` alone, then all scenarios | Follow the [notice](../../../../web/src/news.ts), a deliberate lookup by name, the preview and the [book](../../../../web/src/book.ts). |
| A fire stage, cost, undo or recorded effect feels wrong | `python3 -B .agents/skills/spark-forest/scripts/check_hearth.py` | Compare [actions.resolve](../../../../actions.py), [world.tend and Change.recorded](../../../../world.py) and [chronicle.passage](../../../../chronicle.py). Five minutes after the spark, expect cold ash with kindling alone and a blaze with a log. Count from the last log for steady burning at 30 minutes, embers at 45 and loss at 60. Try adding a log or dousing just before the hour. |
| A place, teacher or correction seems to have changed history | `python3 -B test.py` and the relevant kernel test below | Check [place names and aliases](../../../../world.py), [lesson revisions](../../../../chronicle.py) and the exact saved use before changing the prose. |

## Entry, map and first question

For an unassisted visit, start with a fresh browser. Record the first choice before giving examples. Does the visitor expect to describe a route, give a visitor name, create a place, join one or follow a light? Entering a new campsite name creates it. Looking up a name from the map leaves the forest alone.

After the first attempt, run the [arrival journey](../../../../test/arrival.ts) with the setup in **Browser journeys**. Pass an absolute path to a new directory under your temporary directory to keep screenshots. The [firelight journey](../../../../test/follow.ts) takes the same optional argument.

1. Look up a second campsite with a witnessed change. At 390 × 844, 320 × 568, desktop and after resizing, compare the home circle with its button and read both labels. Tap the painted circle using screen coordinates. Verify the original campsite opens, no “Make camp” prompt appears and no POST is sent. A locator click alone bypasses the question.
2. Ask “Can you start a fire?” before and after a different browser teaches “start a fire” with kindling, a spark and a log. Repeat with “I’m cold.” before the question. Advice or preview leaves the fire and three logs alone. Cancel, ask again, cast once and undo. Compare with direct speech and “How do I start a fire?” in `Spirit.test_question_about_a_shared_spell_waits_for_a_cast`.
3. Have another visitor place a campsite close enough that its fire’s touch area covers the home circle. Light that fire and reload the original map. Tap the home circle, reopen the map and tap the fire. Check the campsite name after each choice.

## One phrase, two campsites

For a first attempt, give the second speaker a goal without naming a command. “You like the silver in Fern’s woods. Bring it home.” Watch what they try before opening the book or offering help. Making a place feel right can be a complete success even if they never teach a phrase.

For a controlled replay, use two browsers in separate campsites in a disposable forest. Start Moss with copper lichen and no fire.

1. Fern teaches “moonlichen” as “add kindling, then spark, then turn silver”. Have Moss preview it at home. Can they predict what would change? Cancel and verify both campsites and any draft are intact.
2. Compare “add kindling”, “spark” and “turn silver” with “moonlichen”. Between attempts, say “turn copper, then put out the fire” while the fire is still lit. Both routes give Moss the same look and use no logs. Which one did they reach for first?
3. From green lichen and no fire, have Moss teach “copper hush” as “add kindling, then spark, then turn copper” and reply “Yes, try it”. Let Fern preview both names. Open a second tab on Moss and verify that Undo is absent. Use Undo in the original tab, then reload. Check that green returns, the fire is gone and Fern’s campsite stays intact. Fern can still use the phrase or weave a variation. Check the Chronicle for the difference between teaching a meaning and keeping its effect.

Trace the first difference to its source.

- **Meaning and history.** In the kernel environment, run `python -B test.py --kernel Spirit.test_invent_borrow_and_weave`. This covers a linked variation, a correction, undo and an unchanged use. A phrase built from another phrase follows its later corrections. A definition written with independent actions can diverge.
- **Saved effects.** Run `python3 -B test.py ActionSelection.test_lichen_is_a_reversible_effect Forest.test_the_spirits_colour_does_not_change_the_fire`. Trace [the actions](../../../../actions.py) through [world.tend and Change.recorded](../../../../world.py). Check the fire stage, the lichen and the wood lying around at a fixed time.
- **Appearance.** Run `node --test test/campsite.test.ts`. Follow [the campsite model](../../../../web/src/campsite-model.ts) into [the drawing](../../../../web/src/campsite.ts). Use **Visual study** below to compare PixiJS and SVG on phone and desktop. Check that the same choices remain legible with reduced motion. The study uses fixtures and cannot prove a lesson was shared.

## Two ways to keep a look

**For human observation**, use the goals under “Trust in a shared language” in the [roadmap](../../../../docs/roadmap.md). Give each person one first encounter. Record their first choice before help. Keep the scripted comparison and its answers out of sight.

**For a scripted replay**, start with `python -B test.py --kernel Spirit.test_invent_borrow_and_weave` in the kernel environment. It covers the woven case. To compare both paths, use a fresh disposable forest with a fixed clock.

1. At Fern, teach “moonlichen” as “add kindling, then spark, then turn silver” and try it. At Moss, submit “Silver dusk means moonlichen, then add log”. At Ash, submit “Still evening means add kindling, then spark, then turn silver, then add log”.
2. Capture both [first views](game-ui-ux.md) before approval. Only Silver dusk should say it follows changes to “moonlichen”. To repeat the [prototype comparison](../../../../docs/research.md), reset the scene in a disposable copy and add only “I’ll keep these steps if other spells change.” to the plain review. Exercise “Just remember it” and **Yes** in separate runs. Only the latter tries the new lesson.
3. At Reed, preview and cast each phrase from green lichen and no fire. Both should light a fire, turn the lichen silver and add a log, burning one log. Restore with “turn green, then put out the fire” between casts and wait for wood to fall. Undo would remove the witnessed use from the Chronicle.
4. As in `Spirit.repair` in [kernel.py](../../../../test/kernel.py), seed only the failed standing needed to invite a correction. At Fern, say “moonlichen”, teach “add kindling, then spark, then turn copper” and confirm it. Repeat both previews and casts at Reed. Silver dusk should give copper and a fed fire. Still evening should keep silver.
5. Check that the Chronicle keeps the earlier silver use and credits “moonlichen” only in Silver dusk. In a separate check, hold two fresh proposals across the correction. Only the woven one should require another review.

## Visual study

Run `./run.sh study` and open [the local campsite](http://127.0.0.1:8797/study). This mode needs Python 3. The [asset script](../../../../scripts/prepare_pixi.py) verifies the pinned PixiJS archive and caches it under `state/pixi`. Only the first download needs access to the npm registry. No Docker image, player or save is needed.

The [study](../../../../test/visual/study.ts) feeds local examples into [the game's campsite](../../../../web/src/campsite.ts). Choose **Cold**, type “tend the fire” and switch between PixiJS and SVG. Check the draft, the spirit's response and the fire stage. **Learn** and **Echo** demonstrate memory gestures without teaching the forest.

With Playwright and Chromium available, run `node test/visual/check.ts` in a second terminal. The [browser check](../../../../test/visual/check.ts) exercises phone and desktop layouts, six terrains, every fire stage, fallen wood, recognition, reload and WebGL loss while tending. It changes the device pixel ratio (DPR) from 1 to 2 to 3 and back to 1. The same canvas should keep its CSS size and render at up to 2×. For a different port, set `PREVIEW_PORT` in both terminals.

For real lessons, stop the study with Ctrl+C and run `./run.sh preview`. The preview uses the standalone Docker image described under “Run locally” in the [README](../../../../README.md). [The playable game](http://127.0.0.1:8797/) saves separately in `state/pixi/save/local`. The fixture at `/study` stays isolated. Ctrl+C stops the preview and preserves its save. Use a fresh disposable forest for scripted teaching.

## Browser journeys

Use Node 26, `npm ci --ignore-scripts`, `npm run build`, Playwright with Chromium, Docker and a local image built from the same tree. The last journey also needs Playwright’s Firefox and WebKit. `npm run test:browser` runs every journey below in order. See “Run locally” in the [README](../../../../README.md). Run `node --input-type=module -e 'import { chromium } from "playwright"'` to check module resolution. [CI](../../../../.github/workflows/tests.yml) pins the tested version. Interactive scenes also need the full Chromium browser, which `playwright install chromium` provides. If `web/pixi.min.mjs` is missing, run `python3 scripts/prepare_pixi.py` first.

Save every capture outside the checkout, at an absolute path under your session's temporary directory. A bare filename lands in the repository root. The [wishes](../../../../test/wishes.ts) journey takes a new screenshot directory as their last argument and refuse a relative one.

The [return check](../scripts/check_return.ts), [discovery study](../../../../test/discovery-study.ts) and [sound check](../../../../test/sound.ts) each start a [disposable forest](../../../../test/browser.ts). The setup copies the game code and web assets, binds to loopback, verifies startup and keeps game time independent of the browser. The save disappears with the container.

~~~sh
node .agents/skills/spark-forest/scripts/check_return.ts dialogue
node .agents/skills/spark-forest/scripts/check_return.ts transfer
node .agents/skills/spark-forest/scripts/check_return.ts
~~~

The last command runs both in one forest. Earlier lessons and existing campsites change the vocabulary and terrain. In `transfer` alone Fern starts in the pines. In the combined run Fern starts in the meadow. Use the same setup when comparing one variable. The [standalone build](../../../../Dockerfile) uses Bonfires Memory Kernel 2.4.0. Run `./run.sh` once to build it or use the build command in the [README](../../../../README.md). The default image is `spark-forest:2.4.0`. Set `SPARK_TEST_IMAGE` to test a specific tag of that build. Exit 1 reports gameplay findings. Exit 2 means the exercise stopped early.

**Read the first view before the click.** Playwright can scroll a control into view. The report labels returning players’ buttons and map details `full`, `partial` or `outside` by overlap with their scrolling area and the viewport. Inspect the screen for masking, wrapping and the keyboard. A clipped line can still be reachable. A visible one can go unnoticed.

**Check the guest record.** The scripted guest starts at Birch and finds Cinder Vale by name at three sizes. The map shows one witnessed change. The variation happened at Moss. Check that searching a partial name clears the record. Looking and scrolling should produce zero POSTs. The [no-storage replay](../../../../test/replay/scenarios/no-storage.json) checks storage denial separately.

**Follow the return.** Fern taught a way to light a fire. Moss added yellow lichen. Check that the notice names the variation without adding it to the local spell list. After reload, find the original in the Chronicle and the variation by looking up Moss. Compare a preview with a cast. Verify no log is burned, the lichen turns yellow, one new turn lands and both places appear in the history.

For two fresh visitors who each start without the inherited spell, run `node test/discovery-study.ts`. One repeats a witnessed use and one builds on it. The scripted route supplies the place name. Human discovery needs separate observation.

For the private lesson check, run `node test/replay/replay.ts share-or-cast teach-revise`. For what is painted while a lesson is imagined, run `node test/rendering.ts`. By hand, compare `/?review=visual` with the default verbal review at the same place. Only the reviewing tab should show the proposed lichen or sky. **No thanks** should reveal any changes the other visitor made meanwhile. See “Private visual review” in the [baseline](../../../../research/baseline/README.md).

For first arrival, held Enter, draft recovery, two visitors at the last log, delayed requests, renames and map borrowing, run the [replay scenarios](../../../../test/replay/scenarios) with `node test/replay/replay.ts`. Each runs in its own disposable forest. [CI](../../../../.github/workflows/tests.yml) shows the isolated setup.

## Hand the choice to a player

Fern taught the spirit “wake the coals” at Cinder Vale. Moss added yellow lichen and called the result “welcome home”. Tonight Fern returns to a doused pit, a little wood and green lichen. Both phrases could help. Only one is a memory here.

Use the setup in **Browser journeys** above and a graphical desktop. Run one command per attempt. Setup stays off screen. Keep the terminal out of sight and give just one goal from “Try it without giving away the words” in the [roadmap](../../../../docs/roadmap.md).

~~~sh
node .agents/skills/spark-forest/scripts/check_return.ts transfer --play-guest
node .agents/skills/spark-forest/scripts/check_return.ts transfer --play-return
~~~

- **Fresh visit.** A 375 × 812 browser opens without a saved campsite. Tell the player only the name and their goal. Observe whether they look, enter the campsite, act or leave. The scripted guest has already entered a campsite before searching.
- **Return.** A 390 × 844 browser opens at Cinder Vale after the notice about Moss. Both browsers can make the same changes. The player can ask, open the book, type, look up Moss or leave the campsite as it is. Observe what they expect before they spend anything. Genuine recall requires someone who taught their own phrase earlier.

Game time stays fixed. Close the tab to discard the forest. Rerun to reset it. Reloading preserves world changes. Omitting `transfer` includes the earlier dialogue scene. An interactive run checks setup and leaves the choice to the player. Run without a play flag to verify scripted outcomes. A physical phone needs a separately reachable, disposable forest.

## When the story and the state disagree

In the configured kernel environment, run `python -B test.py --kernel Spirit.test_correction_travels` or substitute a test below. Run the full `python -B test.py --kernel` suite for shared grammar changes. Report any untested layer explicitly.

- **Which return?** A reload can recover a pending definition from this tab. An independent browser at the same campsite must never inherit it. Restarting the server reloads confirmed grammar. Regrowth keeps shared words, starts new campsites and opens a new chapter. Test the right boundary in a disposable forest. For changes to [Spark](../../../../spark.py), compare the taught phrases, place of teaching, standing and a nested preview across restart.
- **What was approved?** `test_edit_and_cancel_are_bound_to_one_question` and `test_changed_dependency_needs_a_new_confirmation`. Check the [move contract](../../../../web/play.md). Unsent text lives in the tab.
- **Did the action land?** `test_poll_cannot_mix_a_new_reply_with_the_old_campsite`. Compare the issue, the matching world snapshot and the displayed campsite. A newer poll can supersede an older one. A lost response leaves the outcome uncertain.
- **Did a correction help?** `test_correction_travels`. Hold supplies and clock fixed. Compare the original goal, the outer phrase and the changed inner revision. Use the test’s seeded failure to exercise a revision. Undo alone must leave the lesson and its standing intact.
- **Who deserves credit?** `test_namesake_does_not_inherit_credit_across_regrowth` and `test_book_through_regrowth`. Inspect the recorded place, chapter, revision and effective change. A second campsite cannot establish a second person. A reused name proves little.
- **What can a visitor infer?** `test_map_only_quotes_live_exact_and_effective_uses`. Compare [map discovery](../../../../web/src/map.ts) and `game.place_memory` with what actually happened under the place name at the time.

[Kernel cases](../../../../test/kernel.py) · [Research limits](../../../../docs/research.md) · [Visual checks](../../../../test/visual/check.ts)

## Design references

The [GameDev collection](https://github.com/gamedev-skills/awesome-gamedev-agent-skills) informed these checks. [Game Loop](https://github.com/gamedev-skills/awesome-gamedev-agent-skills/tree/main/skills/workflows/game-loop) and [task routing](https://github.com/gamedev-skills/awesome-gamedev-agent-skills/tree/main/router) informed the development workflow. [Browser playtesting](https://github.com/gamedev-skills/awesome-gamedev-agent-skills/tree/main/skills/web-engines/web-game-playtest) and [input](https://github.com/gamedev-skills/awesome-gamedev-agent-skills/tree/main/skills/disciplines/input-systems) inform replay and repeat presses. [Dialogue](https://github.com/gamedev-skills/awesome-gamedev-agent-skills/tree/main/skills/disciplines/dialogue-systems) and [utility AI](https://github.com/gamedev-skills/awesome-gamedev-agent-skills/tree/main/skills/disciplines/ai-behavior-trees-utility-ai) inform choice, cost and eligibility. [Visual novel](https://github.com/gamedev-skills/awesome-gamedev-agent-skills/tree/main/skills/genres/visual-novel), [survival crafting](https://github.com/gamedev-skills/awesome-gamedev-agent-skills/tree/main/skills/genres/survival-crafting) and [save systems](https://github.com/gamedev-skills/awesome-gamedev-agent-skills/tree/main/skills/disciplines/save-systems) inform branching, resources and continuity.
