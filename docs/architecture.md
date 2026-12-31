# Inside Spark Forest

[Run locally](../README.md#run-locally) · [Player guide](playing.md) · [Move reference](../web/play.md)

Run the commands below from the repository root.

## How a turn works

1. [The server](../server.py) receives a request. [The world](../world.py) resolves names and
   aliases to shared campsites. A map mark identifies one place in one forest for everyone.
2. [Language](../language.py) handles English phrasing, such as recognizing “add a log to the fire” as “add log”
   and supplying the current location. [Spark](../spark.py) reads and teaches expressions
   through Memory Kernel. The grammar gets the whole request before the game tries
   individual clauses.
3. [The game](../game.py) checks each lesson against its review, including any phrases
   it depends on. A changed meaning requires another review. One worker processes
   accepted actions in issue order.
4. [Actions](../actions.py) applies the same rules to previews and real turns.
   `World.build` tests an isolated copy of one campsite and checks that the starting
   state still holds. It saves an accepted change with its outcome. The [Chronicle](../chronicle.py)
   reads the resulting record.

The browser and agent runner keep a move whole. A request over 200 characters
needs editing before it can run. Fire is the only thing anyone makes; it burns the dry wood that falls among the trees.
Changing the sky or the spirit’s color requires firelight at that step of a spell.

A preview exposes ordered `steps` with just `tool` and `thing` for inspection.
The caller submits the words and the reviewed `reading`. The server reinterprets
the words and checks that reading before acting. Clients never submit executable steps.

`Dialogue.say` checks for questions before `whole()` removes polite phrasing.
An exact learned phrase in a “Can you …?” or “Could you …?” request goes
through `Dialogue.preview`. A compound request containing a lesson cannot
borrow approval for just one clause. “How do I start a fire?” gets advice
from the current hearth. Direct casts and basic actions retain their usual path.

## Reviewing a new lesson

[Dialogue.teach](../game.py) keeps the clauses to teach in `Lesson.body` and the
actions they resolve to today in `Lesson.steps`. It gets the learned phrases from
the reading’s `used` list, excluding the form being defined. When a definition
uses “moonlichen”, the review adds *This is woven from “moonlichen”.*
Writing out the same actions gives the same first effect without calling that
spell. The current plain review goes straight to “Shall I remember?” Both
definitions enter the shared grammar on approval.

Defining a phrase that already means something asks to change it. The review names every spell that would change with it,
found by `Spark.dependents`, and the kernel carries the new meaning into each. `chronicle.remember` keeps what each one meant
before in `carried`, so the book can say who changed what. A basic action can never be redefined.

A known phrase said with another color, such as “moonglow teal”, offers a pattern with a blank. `stretch` in `game.py` notices the
color. The kernel learns the form with `{C}` in it and reads every color from then on. Defining one color of a pattern makes
an exception and leaves the pattern alone.

`Dialogue.preview`, `Dialogue.teach` and direct requests share
`forecast()`. The spirit tries the whole request on a copy using `actions.resolve`.
A blocked step cancels the whole request, even a fire lit earlier in it. A
preview publishes its reading, and the next cast must match that reading.

There is no separate fire warning or confirmation. Kindling and a spark are
free. The kindling stage lasts five minutes from the spark. Without a log
the fire then goes out safely. Each “add log” takes one log from the campsite
and resets the clock for the later stages. After kindling, the fire blazes
until 30 minutes after the last log, burns steadily until 45 minutes and
leaves embers until 60 minutes. The first fire to reach that hour ends the
forest. The Chronicle records this as neglect. Dousing cancels the deadline
and leaves the pit and remaining logs.

`Question.review` puts any notice before the lesson prompt.
The server rebuilds the review on approval. The proposal covers the prompt,
steps, request context and relevant lesson revisions. A correction
to a woven phrase can require fresh approval even if its steps later change back.
An unrelated correction leaves the plain proposal valid.

## Who makes decisions?

- [Live residents](../residents.py) use the public HTTP API. They check the steps of a preview
  against the colour they want, so prose changes cannot change their decision. Each goes by a forest name, shown as an agent's. They add kindling and spark
  a fire for their magic and always put it out before leaving. The
  [field study](../research/live/README.md) describes their schedule and save directory.
- [Model residents](../agents.py) are optional clients. They choose moves through a
  [model provider](../provider.py) and can keep private notes outside the shared grammar.
- The [spirit](../spark.py) checks that newly taught words read back as reviewed.
  Only a standalone expression can earn success or failure for a turn. A compound
  request can mention a phrase without showing which step caused the outcome.

The game starts without any experiment files. [The research index](../research/README.md)
explains how studies replay turns in their own forests.

A taught form can fail to parse when the runtime appends a particular terrain name.
For an unread exact local form, the game retries with “the campsite” in the location slot.
The kernel must still return the matching construction and validate every tool at that
location. The game binds those steps to the current campsite. An explicit destination
elsewhere cannot take this path. Confirmation still checks the complete reading.

## When a routine feels familiar

On the third occasion in this forest, the spirit can notice an unnamed routine.
`_routine()` compares effective ordinary actions spoken together or in two
nearby turns at the same campsite. Different campsites count separately.
At one campsite, repetitions must be at least two minutes apart to count.
The observation replaces the usual hint on the receipt. It creates no draft
and supplies no name.

Players can name a demonstration on the first occasion. `recent_sequence()`
can span many uninterrupted turns here, each less than two minutes after
the previous one. It works backward from the latest change, keeping as many
whole, effective clauses as fit in 200 characters, then restores their order.
“Call that” can name a single change. An unfamiliar word alone needs a
sequence. Approval shares the reviewed steps without repeating them.
Learning words in a campsite closes the run before them, so named steps
are never offered again. Repetition detection still reads the whole history.

## What the Living Chronicle remembers

[World](../world.py) records the outcome. `Change.recorded` reconstructs the difference
between the saved states. [Chronicle](../chronicle.py) uses `witnessed_change` to select
merged changes for the book, map and phrase history. A refusal, an unchanged turn,
a reversal or a fallen forest cannot demonstrate a successful use. The story of a
fallen forest still belongs in its own chapter. `exact_use` checks whether the
outer expression accounts for the whole request before crediting the change to it.

“Do you remember …?” builds a separate view of direct casts for the kernel’s
`mentions` operation. A loss, refusal or unchanged campsite may be recalled here.
Undo, retirement and mixed requests are excluded. The spirit favors the current
expanded meaning and similar starting scenes, then looks for a contrasting effect
under the same meaning, preferring a different forest when possible. It can also
recall an earlier meaning. “What happened last time?” stays chronological.

For recent direct casts, `trace` also returns up to twelve `provenance.attempts`
in chronological order. Each names its revision and starting scene. A flag in
`step_changes` describes a change to the draft at that step. Later steps can undo it.
A refused draft records the first blocked step when known and installs nothing.
The attempts include unchanged casts and losses. They exclude withdrawn lessons,
reversals and mixed requests.
Only the net outcome contributes to the count of successful uses.

The book reads saved issues and a local `lessons.json` beside them. Back up the entire state directory.
The record follows places. Seeing a phrase in two campsites tells us where it traveled.
It cannot tell us how many people used it.
Historical meanings describe the steps at confirmation. Later changes to nested expressions can change
what those words do. Counts exclude reversals, refusals, unchanged campsites and ambiguous compound requests.

The Chronicle shows the latest dated use that changed a campsite. **Follow these words**
opens the history of one spell. Within each chapter's cutoff, the book keeps the first and
latest dated uses and up to four intervening uses, favoring new forests, new combinations
of lesson revisions and new places. The count includes all eligible places, once per forest.
Each passage pairs the steps understood at the time with the recorded net effect.
The API retains issue IDs for research.
Times come from the original request. A nested use establishes
that the construction participated, without assigning the whole outcome to that phrase.

The reader in `chronicle.py` gives Memory Kernel's `StoreMemory` a local, read-only view of eligible issues.
It implements the mentions, role and source queries used by the book. The kernel orders episodes
and counts distinct places. Reopening the book reflects undo and regrowth.
The dialogue runtime remains separate. No external graph service or additional save is required.

## Following a conversation

The browser modules are strict TypeScript in [web/src](../web/src). [The build](../scripts/build.ts)
writes each one to `web/` under the same name, so the page still loads `/app.mjs` and its
siblings as native modules. Docker and [run.sh](../run.sh) run the build and prepare
the pinned PixiJS module. For a manual Python launch or the standalone return fixture, run
`npm ci --ignore-scripts`, `npm run build` and `python3 scripts/prepare_pixi.py` first.
The generated modules stay out of Git.
The [HTML](../web/index.html) holds the page structure and [game.css](../web/game.css) handles layout.

- [Conversation](../web/src/conversation.ts) owns the current prompt, typed text, suspended draft and outstanding turn.
  A preview carries a reading. A review carries a proposal. “Yes” shares a new lesson
  and tries it here. “Just remember it” skips the trial. Naming recent steps saves
  them without repeating them. A blocked trial leaves the lesson available.
- [Dialogue](../web/src/dialogue.ts) connects the model to [controls](../web/src/controls.ts) and the
  [session](../web/src/session.ts). The session asks through [the keeper](../web/src/keeper.ts),
  which gives every request a time limit, sends it once and checks the answer against
  [the contract](../web/src/contract.ts) before the page uses it. The [map](../web/src/map.ts), [book](../web/src/book.ts) and [news](../web/src/news.ts)
  all use the same preview path. A late reply from a superseded request is ignored.
  With `?review=visual`, `Question.demonstration` supplies a private preview
  only for a standalone lesson made entirely of lichen, sky and building actions.
  The browser pictures it only if it can draw every built thing, as the spirit's
  daydream: imagined things and sky half there, the new color on its threads alone.
- [The campsite](../web/src/campsite.ts) coordinates the drawing, [effects](../web/src/effects.ts)
  and [sound](../web/src/sound.ts). Rendering never submits a turn.

Editing a lesson saves its words in this tab. Redrawing the controls leaves the draft
alone. Reloading can restore the words, but approval requires a fresh review.
[The server](../game.py) reconstructs the question from the
submitted words, rechecks the definition with [Spark](../spark.py) and compares the result with
the review. When another turn interrupts a demonstration, the original turn stays
attached to the draft. The server includes the intervening turn in the new proposal
and checks it again before saving. An issue number lets the browser find
its own reply even if another turn has already landed. Only the submitting tab receives the
one-use Undo proof. It stays in memory. The server checks the proof, the latest
turn and the campsite’s current state before restoring a change. See [the move reference](../web/play.md).

## Drawing a campsite

The [campsite model](../web/src/campsite-model.ts) describes the visible place. The server decides
which fires are lit, which campsite matches a name and how much wood remains. The client uses the
stable internal place name to seed the landscape and lichen. Renaming a campsite preserves both.

The [PixiJS stage](../web/src/grove.ts) draws [procedural textures](../web/src/procedural.ts) and animates
[the spirit and hearth](../web/src/watercolor.ts). It tracks changes in device pixel ratio
even at a fixed CSS size, capping the drawing resolution at 2×.
A shared lesson can grow a filament without interrupting a trip for wood.
The threads intertwine when the latest turn used a woven phrase and changed the campsite.
The [opening](../web/src/opening.ts) is a dialog over the page. It decides who has not been asked for a name from what
[the browser keeps](../web/src/visitor.ts), and holds the name until the forest accepts it on the way in. It is its own
script and imports nothing heavy, so the cover is up and **Play** works while the forest is still being found. Its three
pictures are listed in [web_assets.py](../web_assets.py). The [opening journey](../test/opening.ts) walks each way in.

The [SVG drawing](../web/src/art.ts) appears while PixiJS loads and takes over if WebGL fails.
Both renderers share the same model, spirit shape, touch positions and tending path.
The SVG drawing is the simpler of the two on purpose: it shows every state of the game and makes no promise of the
painted stage's motion or finish. The Chronicle illustrations are vector art.

The [map painting](../web/src/rings.ts) fits a centered 390 × 480 sheet into
the available view. [Map controls](../web/src/map.ts) use the same campsite
positions, including visitor-selected spots. The SVG overlay must fill that
view even when a lookup expands the details panel. Scrolling the overlay
would separate the buttons from the painting. The [arrival journey](../test/arrival.ts)
derives a tap from the painted home circle independently of the SVG button.

`framing()` in the painting is the map's one camera. A young forest is shown up to twice as close, chosen from the
forest's age, the fires anyone can see and where the visitor is, never from a campsite they have not found. It is
chosen when a forest is first seen and when the visitor arrives; after that it only steps back. The painting, the
page's woods, taps and controls all read it.

### Following a light

A light shows the way there. A name shows the way back. `POST /api/follow` takes a visitor to a fire that is burning
now, or that still has fireflies over it, as its name would, whether or not they know the name. It writes nothing and
never makes a campsite. Fireflies stay for ten minutes after a fire is put out.

The forest reply carries lists in one order, an entry for each campsite:

| List | Entry | For whom |
| --- | --- | --- |
| `glades` | Whether a fire is lit | Everyone |
| `lights` | A token to follow while that fire burns, or fireflies stay over it, otherwise null | Everyone |
| `stages`, `urgencies` | How that fire burns, and from 0 to 1 in twentieths how near an unfed one is to escaping | Everyone |
| `doused` | Whether a fire was put out in the last ten minutes | Everyone |
| `spots` | The place a visitor chose for it, or null | Everyone |

A token is a one-way hash of the campsite's mark. It opens no poll, names no place and cannot be used as a mark. Two
campsites on one spot have different tokens, and a regrown forest has new ones. The keeper checks again when the
request arrives: if nothing shines there any more, the answer is “That light has gone out.” and the visitor stays where they
were.

**Hidden positions are disclosed, and were before this.** The number of campsites and the place chosen for each are in
every reply, including unlit campsites the visitor has not found. The page never draws them, but anyone reading the
reply can. No name, mark, words or history comes with them, and laid kindling is not reported. A campsite whose fire was
just put out can be reached while its fireflies stay. Nothing else about unlit campsites has been added.

An unfed fire's `urgency` starts at minute 45 at its campsite and on the map alike. The map shows sparks and
smouldering ground past the stones first, then crowns catching in a widening broken ring.

When the sky answers a spell, the spirit unfurls into it. Both drawings hang the same curtains, from the
[shared model](../web/src/campsite-model.ts)'s shapes and colours, behind the moon, the ridge and the trees, and the
spirit streams light and spores in the spell's colour. The painted stage unfolds them for whoever is at the campsite
when the sky answers, sways them, and folds them away on undo. The SVG drawing hangs them open and still. The map
runs one ribbon of the same light over the three campsites.

To add a customization, first decide what another speaker should inherit. When someone learns
“moonlichen” as “add kindling, then spark, then turn silver”, the fire and the color travel.
The recipient keeps their own spirit's outline, terrain and supply of logs. Keep effects that
must survive a reload in the world's action and undo rules. A gesture while typing stays local.

## Local saves and recovery

Run one server per state directory. The default data lives under `state/local` or
`state/pixi/save/local` for `./run.sh preview`. Back up the complete directory with the
server stopped. Keep these files private. They contain submitted messages.
The game reads only forests begun under the current epoch, described below. It has no reader for earlier layouts.

**The aurora is found, not called.** Nothing offers it and no words make it. The first time a spell is
spoken at a third different campsite in a forest, [`answer_sky`](../game.py) records the answer on that turn
and, in the same save, lights an aurora in the spell's colour (its last tint, otherwise green) over all three
campsites for an hour. It happens once for each spell in each forest. The receipt adds “The sky remembers it
too.” and the Chronicle tells where the words travelled. Undoing the cast that brought it withdraws it, so the
next cast at a third campsite can bring it again.

On startup, the server intentionally begins a fresh forest if the save has no `epoch` file
or its date predates the [current epoch](../world.py) of `2026-12-22`. It locks the save and moves it, along with
the field study's resident roster when applicable, into `backups/before-<epoch>-<time>/` beside it.
The new forest starts without campsites, Chronicle entries or taught words. The server refuses to
start while another server holds the save lock. Later restarts preserve saves marked with the same
or a newer epoch. Rolling back does not restore the archive. Raise
`EPOCH` to give every forest a clean slate on its next start. The archive keeps submitted messages;
erasure checks it with the other standard backups.

For local saves, `pending.json` holds the complete file replacements for an interrupted operation.
Leave it in place. Startup finishes applying it before loading the world and grammar. An unfinished
request without a recorded decision is marked interrupted and never automatically repeated.
Confirming a lesson and acting on it are separate operations. A lesson can survive an interrupted
first use. The queue records acceptance and the final decision. In-progress status is transient.
This covers process restarts on persistent storage. It cannot recover a discarded volume.

## Spell discovery

The grammar is shared. Typing hints use local lessons and witnessed casts.
The browser receives one list of local expressions in `phrases`. A poll copies
only visible places from the cached map, recomputes fire stages and counts, and
uses the lesson history loaded at startup. A campsite write or regrowth invalidates
the map. Confirmation replaces the in-memory history with the journaled edition.

When [naming recent steps](#when-a-routine-feels-familiar), the draft keeps
each effective clause in its public wording. Repeated actions count separately
when both change the campsite. A review is bound to the observed turn.
Confirmation links the new lesson to the expressions in the reviewed definition.
An ambiguous mixed turn never earns direct credit for its whole effect.

For a direct cast that changes the campsite, the kernel records `ok` or,
if the forest falls, `world`. The latter stays neutral in the grammar.
The Chronicle keeps the ending separately from successful uses. Asking about
the last telling can recall either outcome without changing the spell’s standing.

The Chronicle only indexes spells taught here or directly responsible for a
local change. Their histories can lead to other places. A named lookup
can show a witnessed change there for a fixed expression whose revisions
are still current.

For `arrival_memory`, `place_memory(..., enduring=True)` follows local changes
backward to find a surviving trace of a direct cast. Lighting a fire again
cannot restore credit to the spell that lit the old one. Only the map
lookup can fall back to a purely historical use.

The memory includes the spell’s `words`, `sprig` and `trace`. On a first visit,
the greeting describes the change without naming the spell. Asking “What
words did they use?” reveals the phrase with the same sprig.

The spirit usually favors a still-lit hearth. On return, the
[session](../web/src/session.ts) sends the previous visit’s turn ID as `after`.
A newer cast with a surviving trace takes priority if its recorded
dependencies include a spell taught here by the previous visit. The greeting
then uses `arrival_memory.woven` to name both spells. “What changed?” uses
the same `after` to recount the latest local change, even if it came from
a different action.

The spirit describes the campsite and teaching controls offer basic actions.
Players supply spell names.

## Verification

[The test launcher](../test.py) keeps individual cases runnable by name. The
[offline suites](../test/) cover the world, actions, language, agents, startup
and [wish delivery](../test/test_feedback.py).
[Kernel cases](../test/kernel.py) exercise real lessons and memory across turns.

Run `python3 -B test.py` and `npm test` for the offline game tests.
The Docker build mounts the tests temporarily and runs `python -B test.py --kernel`. Each kernel case starts with a fresh
forest and grammar while reusing the engine process.

Python decides what happens. The browser's types come from one
[contract](../web/src/contract.ts), written with Effect Schema, that names every reply the
server sends, refusals included. A reply the contract does not know is refused at the
boundary, and the page treats it as a lost reply. The console then names the fields that did
not fit, never their values.

The [corpus](../test/contracts/corpus.json) keeps one example of every differently shaped
reply the real server gave in disposable forests, with its status. Three checks use it:

- The [contract test](../test/contract.test.ts) decodes each one offline.
- The [moderation test](../test/moderation.test.ts) passes each one through
  [the real projection](../test/contracts/moderate.py), one withdrawn wording at a time, and
  decodes every result. Withdrawn wording arrives as `null` or `[withdrawn]`. The page reads
  both, and never offers a withdrawn question, reading or spell for an answer.
- Replay decodes every live reply against the contract, then compares the shapes it heard
  with the corpus. A shape the corpus lacks fails the run, and so does one the server no
  longer gives. Only `node test/replay/replay.ts --corpus` rewrites the corpus, and only
  after every scenario passes. Read the diff before keeping it.

- **Replay.** Each [scenario](../test/replay/scenarios/) lists a visit's steps and what was
  seen after each one: the spirit's words, the controls, the requests sent and the campsite.
  [The replayer](../test/replay/replay.ts) plays the steps in a disposable forest with the
  server's clock and the browser's clock held, then names the first step that differs.
  Steps can hold, lose or fail a reply, drop the connection, hide a tab, stall the worker,
  crash or jam a save, break a move, withdraw and restore wording, age a save file, send a
  request the page never would and restart the server.
  `node test/replay/replay.ts --capture <name>` records a new baseline for the scenarios it
  names, and writes none of them if any fails. Read the diff before keeping it. `--jobs=N` sets how many play at once. An
  unknown name or option ends the run before anything is played or written.
- **Generated conversations.** [The property test](../test/property/conversation.test.ts)
  has fast-check write sequences of typing, lessons, approvals, edits, reloads and news from
  the campsite, and delivers replies in any order. A small model of what a visitor was
  promised judges each step. [Drawing](../test/property/rendering.test.ts) is checked
  against frozen data. A failure prints the shortest sequence that still fails, with a
  `seed`, a `path` and, for conversations, a `replayPath`. Give all three back to run that
  sequence again:

  ```sh
  SEED=2098410325 SHRINK=483:4:13:1:15:13:14:14:14:16 STEPS=AAGBCBDCCAPDAHAABBPAEACAFAHD3:VVVVV \
    node --test --test-name-pattern='breaks a promise' test/property/conversation.test.ts
  ```

  A drawing failure needs `SEED` and `SHRINK` alone, with the failing test's name as the
  pattern. `RUNS=20000 npm run test:property` searches longer.
- **Generated forests.** [The state machine](../test/invariants.py) has Hypothesis join,
  rename, build, tend, race two visitors, undo, interrupt a save at three points and reopen.
  It needs `pip install -r requirements-dev.txt`. Hypothesis keeps failing examples in
  `.hypothesis/`, outside Git, and prints the steps to repeat one.
  [Lessons](../test/invariants_kernel.py) run with `--kernel` in the game image.
- **Browsers.** [One runner](../test/journeys.ts) walks every journey against the
  production image in Chromium. The last journey repeats
  [one visit in Chromium, Firefox and WebKit](../test/browsers.ts). A journey passes only
  when its process exits with code 0.
  [The accessibility check](../test/accessibility.ts) applies axe to each main state on a
  phone and a desktop, then checks the keyboard, focus, dialogs, announcements, reduced
  motion and the sound preference.

[CI](../.github/workflows/tests.yml) checks the [offline studies](../research/README.md),
saved reports, both server modes, the hearth, [visual comparison](../test/visual/check.ts),
the replay baseline, generated tests and browser journeys. Its jobs run side by side. One
builds the image as a release does, with the kernel tests inside. The rest build the same
image without repeating them. Replays and journeys are divided between machines with
`--part=1/4`, and [one last job](../test/replay/corpus.ts) reads what every part of the
replay heard against the kept corpus. Experiments 10–12 replay a fixed old game, so a pass
is remembered until their inputs change. A run each Monday repeats everything.

A failed browser job keeps [a trace and a picture of each open page](../test/evidence.ts)
for two weeks, under Artifacts on the run's page. The [playtest guide](../.agents/skills/spark-forest/references/playtest.md)
explains how to repeat the journeys in disposable forests.

## Hosting

[Production](https://spark-forest.up.railway.app/) runs with
`SPARK_STUDY=1`. This selects the persistent `open-v1` world and starts
[autonomous residents and observation](../research/live/README.md).
Keep this setting across deployments.

Run one server per forest with persistent storage mounted at `/forest/state`. Route traffic to
`PORT` (default 8787). Configure an HTTP health check on `/healthz` with a 180-second startup timeout.
[The server](../server.py) checks the worker and web files. It also checks that
the resident thread is alive in study mode. The server and startup probe share
[one list of assets](../web_assets.py), including the modules the browser loads
on demand. Railway production uses service settings directly.
Verify the effective HTTP path and timeout on the service when setting up a new environment.
Back up the volume before replacing the server.
For the public field study, verify the served build after deployment with
`python3 -B scripts/check_startup.py https://spark-forest.up.railway.app --mode study`.

## Building the game on GitHub

Use a reproducible playtest as an issue. Start with a disposable scene and invented words.
Link the issue from a [pull request](../.github/pull_request_template.md) with a regression
check and the observed change. [CI](../.github/workflows/tests.yml) replays the rules,
kernel and browser journeys on pull requests to main. Review the effect on a second
campsite before merging a shared language change.

For [challenges across forks](research.md#forest-exchange-on-github), a maintainer can
run the [exchange workflow](../.github/workflows/exchange.yml) on a chosen revision.
The [replay](../research/exchange.py) uses the packaged game and temporary saves,
with the research code mounted read-only and networking disabled during play.
It writes a run summary. Source links are citations supplied by the participant.
The script never fetches them or installs lessons into another forest.

### Withdraw reported wording

Handle [conduct reports](../CODE_OF_CONDUCT.md#reporting-an-issue) privately.
Only an operator with access to the server and its persistent volume can change
visibility. Repository access alone does not grant this power. The Report link
opens an email draft. Wish remains a separate feedback channel.

1. Check the report against the public contribution. Choose the most specific
   wording possible, such as the entire campsite or spell name.
   A rule applies throughout this installation, including older chapters.
   Avoid common words and game commands.
2. In a private interactive shell in the running game container at `/forest`,
   run `python -m moderation hide`. For a local game started by `./run.sh`,
   use `docker exec -it spark-forest python -m moderation hide`. Enter the
   text at the hidden prompt so it stays out of shell history.
3. Reload the affected campsite and reopen the Chronicle. Check both the
   reported entry and an unrelated spell. If the rule was too broad, run
   `python -m moderation restore` in the same container and enter the same
   wording. No restart is required.

[Withdrawal](../moderation.py) matches literal wording at word boundaries,
ignoring case, canonical Unicode composition and repeated whitespace.
It hides matches in new public game responses and rejects matching submissions.
Spelling variants need separate review. Previously opened pages, player copies
and independent installations do not update automatically.

**Withdrawal hides content from public view.** The private list lives in
`state/moderation/withdrawals.sqlite3`. Keep it with the save when moving
or restoring a forest. The original records, backups and executable grammar
remain intact. A different spell can still use the underlying actions.
For sensitive personal data, restrict access and review the records below.
Keep reports private.

### Offline maintenance

Use [stewardship](../stewardship.py) in a private terminal with the game’s
Memory Kernel installed. Stop the server, residents and any other writers.
Mount the selected volume in a one-off game container at `/forest/state`.
From `/forest`, choose one preview. The study uses `state/open-v1/local`
in place of `state/local`.

```sh
python -m stewardship forget state/local
python -m stewardship erase state/local
```

- **Forget** accepts an exact spell name or its taught example. It retires
  the whole pattern and every live spell that depends on it, including
  nested calls through revised meanings. Physical changes and private
  history remain. Teaching the name again starts a fresh lineage. Keep a
  withdrawal rule if the wording must stay blocked.
- **Erase** searches string values in `issues.json`, `lessons.json`,
  `grammar.json` and `campsites/*.json`. It matches literal substrings
  using the same whitespace normalization, Unicode composition and case
  folding as campsite discovery.
  Use specific wording. It can remove whole messages and lesson editions,
  retire spells and their dependents, and rename places. Current directions
  and undo records follow the destination’s surviving or replacement title.
  Old bookmarks may expire. A protected field with a match blocks erasure.

Both work on today's save layout. They refuse an archive from before campsites
were shared. Review the files of such an archive by hand, or delete the archive.

Enter wording only at the hidden prompt. Privately review the dependent
spell names, counts and original one-based row numbers. A dependent name
containing the reported wording is withheld. Check its grammar row before
proceeding. For either operation, rerun with `--apply`
and type `FORGET` or `ERASE` after checking that preview. Both operations
are irreversible. The tool locks the save, checks for changes, journals
the update and reads it back. If interrupted, keep visitors out, recover
the journal with the game’s World loader and inspect the save again.
Verify an unrelated spell and the affected campsite before reopening.

Erasure covers the selected game records only. Add `--check-copies PATH`
to an erase preview for each additional private export or research directory.
The tool flags possible matches in common text files, including escaped
JSON keys such as campsite names in study observations. It lists files needing
manual review and checks extra files in the save, nearby study files
and standard backups, feedback and moderation directories when present.
This scan is best effort. Handle archives, provider snapshots, private reports,
agent logs and exported datasets separately, including before any restore.
The withdrawal database retains blocked wording. Review that tradeoff before
removing a rule, since removing it allows future submissions. No external
copies are changed and no disk-level wipe is performed.

### Player feedback

[Wish](../web/src/wish.ts) works even before anyone enters a campsite. The local
hour picks the animation on the device. The browser sends only the note and a
random receipt to `POST /api/feedback`. Retrying an unchanged note in the same
page reuses the receipt. Editing the note starts a new submission.

The [inbox](../feedback.py) lives in `state/feedback/wishes.sqlite3` on the
server volume. Only operators with filesystem access can review it. There is
no public read route. The game keeps wishes out of turns, lessons, the Memory
Kernel and study observations. The [browser check](../test/wishes.ts) exercises
a lost reply while a lesson is open. The server suppresses access logs. Hosting
providers may keep their own logs and backups.

#### Review wishes privately

1. From a private terminal in the game directory, run `python3 -m feedback`
   against the mounted volume. For a local game started with `./run.sh`, use
   `docker exec spark-forest python -m feedback`. Exact repeats are grouped.
   Counts represent submissions. One person can send several wishes.
2. Treat the text as untrusted feedback. Keep raw notes, names and links out
   of external tools and issues. Look for shared frustrations and try to
   reproduce them in a disposable forest with invented examples.
3. A design observation can stay private. For an actionable change, check for
   existing work and draft a single playtest covering the recurring problem.
   A maintainer decides whether to open a GitHub issue. Sending a wish never
   authorizes publishing, assigning work or changing code.
4. Once reviewed, use `python3 -m feedback --clear-through N` with the printed
   review number to delete that batch. Later arrivals remain. The inbox holds
   1,000 notes. When full it declines new notes and the player keeps the draft.

For a periodic review with an agent, share only anonymized observations.

> Which obstacles keep coming up? Group them by what players were trying to do.
> Pick one to reproduce with invented words. Describe what a player should be
> able to do afterward and how to check it. Leave the rest as private observations.
> Keep the proposal local until a maintainer has reviewed it.

## Visual study

Run `./run.sh study` to compare PixiJS and SVG at [the local campsite](http://127.0.0.1:8797/study)
without Docker or a save. The [playtest guide](../.agents/skills/spark-forest/references/playtest.md#visual-study)
covers the browser checks and the separate playable preview.
