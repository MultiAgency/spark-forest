"""Coordinate one forest, its shared grammar and the ordered actions of its players."""
import copy, hashlib, hmac, json, re, secrets, sys, threading, time, traceback
from dataclasses import asdict, dataclass, replace
from queue import Queue
from typing import NamedTuple

import actions
import chronicle
from language import (
    DOUSE, FEED, FIRE_WORDS, KINDLE, LIGHT, SPARK as STRIKE, STEP,
    bare_name, clarification, command, concrete, conversation, correction,
    definition, describe, fire_advice, heard, hints_at, joined, lights_fire, ordinary_word, phrase_name, plain,
    portable, request_question, split, whole,
)
from spark import SPARKED, STAND_IN, Spark
from world import (
    AURORA_SECONDS, FIRE_TEXT, LAID, LICHEN, LIT, CannotTend, Change, World,
    aurora, danger, fire, light, lit, location, logs, look as seen_in, map_mark, names, place_name, visitor_name,
    FIRELIGHT,
    valid_title,
)

# Turns this close together are one occasion.
OCCASION_SECONDS = 120
# How long fireflies stay after a fire is put out.
FIREFLY_SECONDS = 600


def fireflies(c, now):
    """A fire put out in the last few minutes. One left to burn out ends the forest instead."""
    return fire(c, now) == "cold" and "out" in c and 0 <= now - c["out"] < FIREFLY_SECONDS


def shines(c, now):
    """Whether anything can be seen here from above: a fire, or the fireflies over one just put out."""
    return lit(c, now) or fireflies(c, now)


# Colours to guess at, and to offer agents. Any other named colour works too.
SUGGESTED = ("gold", "silver", "copper")


WORLD = None


def start(world: World):
    """Start the single writer for this process after local recovery."""
    global WORLD, SPARK, WORKER
    if WORLD is not None:
        raise RuntimeError("A forest is already running")
    WORLD = world
    with world.batch():
        SPARK = Spark(world.root / "grammar.json", lambda rows: WORLD.put(WORLD.root / "grammar.json", rows))
    WORKER = threading.Thread(target=_drain, name="forest-actions", daemon=True)
    WORKER.start()


def stop():
    """Allow a short drain, then leave interrupted actions to startup recovery."""
    PENDING.put(None)
    WORKER.join(timeout=5)
    SPARK.close()


def forecast(mine, steps, now):
    """What casting would say here: why it is blocked, or that it would change nothing.
    The whole cast is resolved on a copy; a blocked step cancels even an earlier fire."""
    try:
        after = actions.resolve(mine, steps, now)
    except CannotTend as missing:
        return f" {missing}"
    return "" if Change(mine, after) else " It’s like that here already."


class Lesson(NamedTuple):
    form: str
    steps: list
    body: list
    original: str
    definition: str
    revisions: dict
    context: list
    prompt: str
    trial_steps: list | None = None
    grown_from: str | None = None  # the fixed phrase a pattern was opened from


@dataclass(frozen=True)
class Question:
    asked: str
    request: str
    inventing: bool = False
    revising: bool = False  # the visitor asked for a new meaning, by name
    lesson: Lesson | None = None
    memory: int | None = None
    interrupted_by: int | None = None

    @property
    def version(self):
        """The reviewed meaning, recomputable from the tab's words and the current grammar."""
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()

    def ask(self, line, **details):
        return {"reply": line, "ask": True, **details}

    def demonstration(self):
        """Only show a complete visual lesson. Never illustrate part of a longer request.

        Built things are listed once each, in order. The browser pictures the
        lesson only if it can draw every one of them."""
        lesson = self.lesson
        if not lesson or lesson.context != [None]:
            return None
        effects = {}
        for step in lesson.steps:
            tool, thing = step["tool"], step["thing"]
            if tool == "tint" and thing in LICHEN:
                effects["lichen"] = thing
            else:
                return None
        return effects

    def review(self, notice=""):
        # Only a completed review carries a proposal. export() supplies the
        # words needed to reconstruct this tab's question on the next turn.
        return {"reply": notice + self.lesson.prompt, "confirm": True, "proposal": self.version,
                "definition": self.lesson.original}


# A public turn number identifies a change. Only the submitting response
# carries its proof. It never enters a save, a log or a public snapshot.
_UNDO_KEY = secrets.token_bytes()


def _undo_proof(turn):
    return hmac.digest(_UNDO_KEY, f"{turn['mark']}:{turn['id']}".encode(), "sha256").hex()


PENDING = Queue()
SUBMIT_LOCK = threading.Lock()  # assign issue IDs and enqueue in the same order
ACTION_LOCK = threading.Lock()  # one draft at a time, so a check sees only its own change


def start_action(issue):
    PENDING.put(issue)


def log_failure():
    """Report where a handler failed. Exception messages can contain a player's words."""
    error = sys.exception()
    frames = traceback.extract_tb(error.__traceback__)
    path = " -> ".join(f"{frame.name}:{frame.lineno}" for frame in frames)
    print(type(error).__name__, path, file=sys.stderr)


def _drain():
    while True:
        issue = PENDING.get()
        try:
            if issue is None: return
            if not WORLD.failed:
                work(issue)
        except Exception:
            log_failure()
            if not WORLD.failed and issue["status"] in ("open", "building"):
                WORLD.update(issue, status="refused", line="I couldn't finish that. Please try again.")
        finally:
            PENDING.task_done()


def _learned(issue):
    """What a confirmed lesson changed for the whole forest, whether or not it could be tried here."""
    form = issue["phrase"]["form"]
    lesson = next(row for row in reversed(chronicle.lessons(WORLD)) if row["form"] == form)
    if lesson.get("previous"):
        return f'Now “{lesson["words"]}” means {lesson["meaning"]}, everywhere.'
    return f'I learned “{lesson["words"]}”.'


def work(issue):
    """Run one queued turn through the world's draft and commit path."""
    where = issue["campsite"]
    with ACTION_LOCK:
        WORLD.settle()
        if WORLD.over() or issue not in WORLD.current():
            return WORLD.update(issue, status="refused", line="That forest is gone.")
        try:
            failed = bool(WORLD.build(issue, actions.apply, finish_action))
        except CannotTend as exc:
            line = str(exc)
            if issue.get("source") == "confirmation":
                line = f"{_learned(issue)} {'It’s too dark to see it here. A fire would help.' if str(exc) == FIRELIGHT else exc}"
            elif issue["phrase"] and fire(WORLD.named(where)) == "cold":
                line = f"I remember those words. {exc}"
            # Without firelight the lichen flickers toward the colour it was asked for.
            hue = next((s["thing"] for s in issue["steps"] if s["tool"] == "tint"), None) if str(exc) == FIRELIGHT else None
            WORLD.update(issue, status="refused", line=line, **({"flicker": hue} if hue in LICHEN else {}))
            return
        except Exception:
            if WORLD.failed: raise
            log_failure()
            failed = True
    if failed:
        WORLD.update(issue, status="refused", line="That went wrong, so I left everything as it was. I'm sorry.")


def answer_sky(issue):
    """The first time a spell is spoken at a third campsite, the sky answers over all three, in the spell's colour.

    Once for each spell in each forest. Runs inside the turn's save, so every campsite changes with it.
    """
    form = (issue.get("phrase") or {}).get("form")
    if not form or not issue.get("spoken"): return None
    forest = WORLD.current()
    if any((i.get("aurora") or {}).get("form") == form for i in forest): return None
    places = list(dict.fromkeys(i["campsite"] for i in forest if i["status"] == "merged" and i.get("spoken")
                                and not i.get("retired") and (i.get("phrase") or {}).get("form") == form))
    if len(places) != 3 or places[-1] != issue["campsite"]: return None
    color = next((s["thing"] for s in reversed(issue["steps"]) if s["tool"] == "tint"), "green")
    until = time.time() + AURORA_SECONDS
    for name in places:
        WORLD.keep({**WORLD.held[name], "northern": {"color": color, "until": until}})
    return {"form": form, "words": issue["spoken"], "places": [WORLD.named(n)["title"] for n in places],
            "at": places, "color": color}


def finish_action(issue, was, now):
    """Finalize standing and feedback inside the same save as the world change."""
    ref = issue["place"]
    changed = Change.recorded(issue)
    # A mixed request records mentions, but its net effect cannot establish which clause did what.
    # A turn never ends the forest: only a fire left alone does, after everyone has gone.
    if changed and issue.get("spoken"):
        SPARK.record(issue["used"], "ok", ref)
    issue["outcome"] = "changed" if changed else "unchanged"
    if not changed:
        line = "It's like that already."
    else:
        line = chronicle.passage(issue, changed, speaker="I")
        if _third_time(issue):
            issue["repetition"] = True
            line += " We’ve done this before."
        elif changed.doused and fireflies(now, time.time()):
            line += " Fireflies rise from the ashes."
        elif changed.fed and lit(now):
            line += " The embers caught!" if fire(was) == "embers" else " The new log is catching."
    if sky := answer_sky(issue):
        issue["aurora"] = sky
        line += " The sky remembers it too."
    # Only a single spell that changed the campsite is named on the receipt.
    if (issue.get("source") == "confirmation" and issue["phrase"]
            and not (changed and issue.get("spoken"))):
        line = f'I learned “{plain(issue["phrase"]["form"], now)}”. {line}'
    issue["line"] = line
    issue["resolved_at"] = time.time()


def some(n, what): return f"{n} {what}{'' if n == 1 else 's'}"


def lasted(seconds):
    """How long a forest stood, in words. Past a day the seconds no longer matter."""
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    units = ((days, "day"), (hours, "hour"), (minutes, "minute"), (0 if days else seconds, "second"))
    return " ".join(some(n, unit) for n, unit in units if n) or "less than a second"


def lost(issue):
    """The end of a forest, as everyone is told it: how long it stood and how many fires remained, then the action that ended it."""
    duration = lasted(issue["stood"])
    total = some(issue.get("places", issue.get("players", 0)), "campsite")
    # A public ending can outlive the speaker. Never quote the raw request.
    words = issue.get("spoken") or describe(issue.get("steps", []))
    account = f" The last action {location(issue)} was “{words}”." if words else ""
    return {"score": f"Stood {duration}, {total}.", "from": issue["campsite"],
            "line": f"{issue['caught']} The forest is gone.{account} I still remember the words."}


def read(text, ref, mine, *, everyday=False, teaching=False, grammar=None):
    """Try the whole expression first. Split only when the grammar cannot read it."""
    if grammar is None:
        grammar = SPARK

    def dry(step, place=mine["name"]):
        thing = step["args"].get("thing", SPARKED)
        allowed = {"add": ("kindling", "log", "logs"), "spark": (SPARKED,), "tint": LICHEN, "douse": ("fire",)}
        return step["args"]["place"] == place and thing in allowed.get(step["tool"], ())
    request = whole(text, mine)
    got = grammar.read(request, ref, dry)
    if got["status"] == "unread":
        # The kernel learns a form beside a stand-in place, and the place decides whether it takes a word such as
        # “dawn” for a noun or a verb. Hear an exact local lesson again beside the place it was learned with.
        form = portable(request, mine)
        if form.endswith(" at {P}") and any(concrete(p["form"], text) == form for p in grammar.known()):
            local = grammar.read(form.removesuffix("{P}") + STAND_IN, ref,
                                 lambda step: dry(step, STAND_IN))
            if local["status"] == "steps" and exact_phrase(local, text, mine):
                got = dict(local, steps=[dict(step, place=mine["name"]) for step in local["steps"]])
    if got["status"] == "steps" and got["steps"]: return {**got, "parts": [text]}
    places = {s["place"] for s in got.get("steps", [])} & {c["name"] for c in WORLD.campsites()} - {mine["name"]}
    if places: return {"elsewhere": places.pop()}
    line = text.lower().strip(" .!?")
    parts = split(line, joined(grammar.known()))
    if len(parts) < 2:
        return {"lost": text}
    steps, clauses, used, segments = [], [], [], []
    phrase = None
    for part in parts:
        clause = read(part, ref, mine, everyday=everyday, teaching=teaching, grammar=grammar)
        if "steps" not in clause:
            if ("lost" in clause and not clauses and not STEP.search(line) and
                    all("lost" in read(other, ref, mine, everyday=everyday, teaching=teaching, grammar=grammar)
                        for other in parts[1:])):
                # “And” joins two steps only if one of them means something. Otherwise the whole phrase is new.
                return {"lost": text}
            if (everyday or teaching) and "lost" in clause:
                clause["preceding"] = len(clauses) + clause.get("preceding", 0)
            return clause
        steps.extend(clause["steps"])
        clauses.extend(clause["parts"])
        if "segments" in clause:
            segments.extend(clause["segments"])
        else:
            # Only a public phrase or a canonical action can enter a shared draft.
            if clause["phrase"]:
                form = clause["phrase"]["form"]
                words = plain(concrete(form, part), mine) if exact_phrase(clause, part, mine) else None
            else:
                words = describe(clause["steps"])
            segments.append((len(clause["steps"]), words))
        used.extend(clause["used"])
        phrase = phrase or clause["phrase"]
    return {"steps": steps, "parts": clauses, "segments": segments, "used": list(dict.fromkeys(used)), "phrase": phrase}


def exact_phrase(got, words, mine):
    """A phrase inside a longer request cannot authorize that whole request."""
    phrase = got.get("phrase")
    return bool(phrase and concrete(phrase["form"], words) == portable(whole(heard(words), mine), mine))


def reading(got):
    """Bind a preview to its meaning and nested lessons."""
    versions = lesson_revisions(got["phrase"]["form"], got["used"]) if got["phrase"] else {}
    plan = [got["steps"], got["used"], versions]
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


def turn_phrases(got, ref, learned):
    """Attribute a turn to an explicit lesson or a single expression.
    Preserve independent mentions without crediting them for the whole result."""
    if not got["used"]: return None, [], []
    if len(got["parts"]) == 1:
        # The kernel already returned the outer expression followed by its dependencies.
        inside = [SPARK.phrase(i) for i in got["used"][1:]]
        chronicle.attribute(WORLD, [got["phrase"], *inside])
        return got["phrase"], inside, []
    phrases = {i: SPARK.phrase(i) for i in got["used"]}
    chronicle.attribute(WORLD, phrases.values())
    target = next((i for i, p in phrases.items() if p["form"] == learned), None)
    phrase = phrases.pop(target, None)
    nested = SPARK.used([target], ref) if phrase else []
    inside = [phrases.pop(i) for i in nested if i in phrases]
    return phrase, inside, list(phrases.values())


def _turn(here, turns, number=None):
    """Latest or specified turn, always scoped to the current forest and campsite."""
    if not here:
        return None
    return next((turn for turn in reversed(turns)
                 if turn["campsite"] == here["name"] and (number is None or turn["id"] == number)), None)


def last(ref):
    return _turn(WORLD.of(ref), WORLD.current())


def _undo_target(here, turns):
    """Skip refusals and unchanged turns. Pending work and undo both end the search."""
    if not here: return None
    for turn in reversed(turns):
        if turn["campsite"] != here["name"] or turn["status"] == "refused":
            continue
        if turn["status"] != "merged" or "stood" in turn:
            return None
        if Change.recorded(turn):
            return None if World.undo_expired(turn) else turn


def calls(steps):
    """Steps as the kernel's own tool calls, in whichever campsite they are said."""
    return [{"call": s["tool"], "args": {"place": "{P}", **({} if s["tool"] == "spark" else {"thing": s["thing"]})}}
            for s in steps]


def stretch(words, ref, mine):
    """A known phrase said with another colour. One fixed phrase becomes a pattern with a blank in it, in the word
    order the visitor used. The kernel learns and reads the pattern. This only notices that it could be one."""
    words = place_name(words).lower().strip(" .!?")
    for color in sorted(LICHEN, key=len, reverse=True):
        for blank, known in (("{0} {{C}}", words.removesuffix(" " + color)), ("{{C}} {0}", words.removeprefix(color + " "))):
            if known == words or "{" in known: continue
            got = read(known, ref, mine)
            if not got.get("used") or not exact_phrase(got, known, mine) or "{C}" in got["phrase"]["form"]: continue
            tints = [step for step in got["steps"] if step["tool"] == "tint"]
            if len(tints) != 1 or tints[0]["thing"] == color: continue
            def painted(paint): return [dict(s, thing=paint) if s["tool"] == "tint" else s for s in got["steps"]]
            return {"form": portable(whole(blank.format(known).replace("{C}", "blankcolor"), mine), mine).replace("blankcolor", "{C}"),
                    "known": known, "parent": got["phrase"]["form"], "color": color,
                    "steps": painted(color), "body": calls(painted("{C}"))}


def request_context(pending, ref, mine):
    """Freeze the other clauses that confirmation will replay, separately from
    the definition. They belong to this turn, not to the new expression."""
    def clauses(text):
        if whole(text, mine) == pending.asked:
            yield None  # position of the proposed meaning
            return
        # Confirmation repeats the original request through Dialogue.say.
        got = read(text, ref, mine, everyday=True)
        # A correction can already be read in full using its old meaning.
        parts = split(text.lower().strip(" .!?"), joined(SPARK.known())) if "lost" in got else got.get("parts", [])
        if len(parts) > 1:
            for part in parts:
                yield from clauses(part)
            return
        yield (got.get("steps", []), reading(got) if got.get("phrase") else None)
    return list(clauses(heard(pending.request)))


def lesson_revisions(form, used):
    """Include the form being replaced and the nested lessons in its proposed meaning."""
    forms = {form, *(SPARK.phrase(i)["form"] for i in used)}
    return {r["form"]: r.get("revision") for r in chronicle.lessons(WORLD) if r["form"] in forms}


def woven_from(form, ref, mine):
    """What each spell built on this one means today, by the kernel's own links."""
    row = next((row for row in SPARK.rows() if SPARK.phrase(row.id)["form"] == form), None)
    forms = [SPARK.phrase(r.id)["form"] for r in SPARK.dependents(row.id, ref)] if row else []
    return {f: describe(read(plain(f, mine), ref, mine)["steps"]) for f in forms}


def retry_words(mine):
    """A new campsite with the same name can revisit the words that ended the last forest."""
    ended = next((i for i in reversed(WORLD.issues) if "stood" in i), None)
    if not ended or ended.get("retired") or ended.get("title") != mine["title"] or not ended.get("used"): return None
    live = {row.id for row in SPARK.rows()}
    if not live.issuperset(ended["used"]): return None
    form = SPARK.wary(ended["used"])
    if form:
        return plain(concrete(form, ended["said"]), mine)


def place_memory(place, turns, *, enduring=False, after=None):
    """A greeting needs a surviving trace. An explicit map lookup can also recall the past."""
    local = [i for i in reversed(turns) if i["campsite"] == place["name"]]
    if not any(i.get("phrase") for i in local): return None
    live = {row.id for row in SPARK.rows()}

    def witnessed_words(issue):
        phrase = issue.get("phrase")
        if (not phrase or not phrase.get("revision") or not issue.get("title")
                or not issue.get("used") or not live.issuperset(issue["used"])):
            return None
        words = plain(phrase["form"], place)
        if chronicle.exact_use(issue, words) and not SPARK.wary(issue["used"]):
            return words

    # Ordinary turns can replace a spell's effect without inheriting its credit.
    memory = chronicle.place_memory(WORLD, place, ((witnessed_words(i), i) for i in local),
                                    enduring=enduring, after=after)
    if enduring and memory:
        # Let the trace stand in for the scenery, keeping heat and directions.
        conditions = [FIRE_TEXT.get(place["fire"], "It’s cold tonight.")]
        memory["conditions"] = " ".join(conditions)
    return memory


def at(mark, campsites=None):
    """Public map coordinates. A place with the same name after regrowth is distinct."""
    if not mark: return ""
    if campsites is None: campsites = WORLD.map_places()
    return next((c["ref"] for c in campsites if c["mark"] == mark), "")


def _current_origin(phrase):
    """A historical name can only direct a visitor to the original place."""
    origin = phrase.get("origin")
    if origin and phrase.get("mark"):
        source = WORLD.find(origin)
        if not source or map_mark(source) != phrase["mark"]:
            return None
    return origin


def forest(ref="", since=None, *, known=(), find="", focus="", issue=None, mark=None, after=None):
    # The worker lands the campsite, standing and reply together under this lock.
    # A poll must never report a finished turn alongside the previous campsite.
    with WORLD.lock:
        campsites = WORLD.map_places()
        if mark is not None: ref = at(mark, campsites)
        return _forest(ref, since, known, find, focus, issue, campsites, WORLD.current(), after)


def _visible_campsites(campsites, ref, known, wanted, now, over):
    """Annotate only the copies in this snapshot. A search must match a full name."""
    known, match, visible = set(known), None, []
    for c in campsites:
        if wanted and any(wanted == n.casefold() for n in names(c)):
            match = c["name"]
        if c["ref"] != ref and c["name"] != match and c.get("mark") not in known:
            continue
        c = copy.deepcopy(c)
        stage = fire(c, now) if not over else None
        # A dying fire nobody has fed shows where it is going. The spirit names no rule.
        risk = None if over else danger(c, now)
        sparks = "" if risk is None else " Sparks drift out past the fire pit."
        # urgency: how near the escape is, for the picture to build toward. The words stay the same throughout.
        if sparks: c.update(sparks=True, urgency=round(risk, 2))
        if not over and fireflies(c, now): c["doused"] = True
        hearth = LAID if c.get("laid") and stage not in LIT else FIRE_TEXT.get(stage, "")
        c.update(look=(seen_in(c) + " " + hearth).strip() + sparks, fire=stage,
                 lit=stage in LIT, burned=bool(over), logs=logs(c, now))
        # The sky's answer, in its spell's colour, while it lasts. Its record stays on the server.
        sky = c.pop("northern", None)
        if not over and (color := aurora({"northern": sky}, now)): c["aurora"] = color
        visible.append(c)
    return visible, match


def _local_words(mine, turns):
    if not mine: return []
    mark = map_mark(mine)
    live = chronicle.lessons(WORLD)
    words = dict.fromkeys(row["words"] for row in live if row.get("mark") == mark)
    # A forgotten spell's casts stay in the Chronicle, but are no words to offer here.
    forgotten = {row["form"] for row in WORLD.lessons if row.get("retired")} - {row["form"] for row in live}
    for turn in turns:
        if (turn.get("phrase") or {}).get("form") in forgotten: continue
        if turn["campsite"] == mine["name"] and turn.get("spoken") and chronicle.witnessed_change(turn):
            words[turn["spoken"]] = None
    return list(words)


def _fire_care(mine):
    """The next of the fire's sentences that would do something here."""
    if mine["fire"] in LIT: return [FEED] if logs(mine) else []
    if mine.get("laid"): return [STRIKE]
    return [KINDLE]


def _actions(mine, over, turns):
    """Keep the full teaching vocabulary separate from actions useful right now."""
    local = _local_words(mine, turns)
    ideas = []
    if mine and not over:
        ideas = _fire_care(mine)
        # The spirit's own magic needs a fire here. The aurora is never offered: it is for finding.
        if mine["fire"] in LIT:
            ideas += [f"turn {color}" for color in SUGGESTED if color != mine.get("lichen", "green")] + [DOUSE]
    asks = list(ideas)
    if mine and not over:
        # Teaching can include steps that are already complete or not yet possible here.
        ideas.extend(words for words in FIRE_WORDS if words not in ideas)
        ideas.append(f'turn {mine.get("lichen", "green")}')
    return {"phrases": local, "ideas": ideas, "asks": asks}


def guesses(words, mine, turns):
    """What unfamiliar words might mean here: what they sound like, then tending, then what the campsite lacks."""
    known = _actions({**mine, "fire": fire(mine)}, None, turns)
    # Its own magic is what words most often lean toward, whether or not there is light for it yet.
    # A colour named anywhere in them is the likeliest meaning, the last one first: "sky blue" is blue.
    named = [f"turn {w}" for w in reversed(re.findall(r"[a-z]+", words.lower())) if w in LICHEN and w != mine.get("lichen", "green")]
    sounds = [idea for idea in known["ideas"] if hints_at(words, idea)]
    # Asking for a fire means a fire: a spark, once kindling is waiting.
    lighting = [STRIKE if mine.get("laid") else LIGHT] if lights_fire(words) and not lit(mine) else []
    # Wood is spent only when someone asks for a log by name. A guess never burns it.
    return [idea for idea in dict.fromkeys([*named, *lighting, *sounds, *known["asks"], *known["ideas"]]) if idea != FEED]


def _recent_clauses(mine, turns):
    """Read the latest uninterrupted run here, newest public clause first."""
    newer = None
    for turn in reversed(turns):
        if turn["campsite"] != mine["name"]:
            # Other visitors can act elsewhere after this run, but never join two runs.
            if newer is not None: break
            continue
        at = turn.get("at")
        if newer is not None and (at is None or not 0 <= newer - at < OCCASION_SECONDS):
            break
        if turn.get("retired") or turn["status"] != "merged" or turn.get("outcome") != "changed":
            break
        steps = turn["steps"]
        if not steps: break
        if "performed" in turn:
            if not turn["performed"] or not all(turn["performed"]): break
            yield from reversed(turn["performed"])
        elif turn.get("spoken"):
            yield turn["spoken"]
        elif not turn.get("used"):
            for step in reversed(steps):
                yield describe([step])
        else:
            # Nothing here records which public clauses took effect.
            break
        if at is None: break
        newer = at


def recent_sequence(mine, turns, *, single=False):
    """The steps here the spirit can still name. Learning words here closes the run before them."""
    if not mine:
        return None
    mark = map_mark(mine)
    named = max((row.get("after_issue", 0) for row in WORLD.lessons if row.get("mark") == mark), default=0)
    return _sequence(mine, [turn for turn in turns if turn["id"] > named], single=single)


def _sequence(mine, turns, *, single=False):
    """Keep the longest suffix that fits. Only an explicit request can name one clause."""
    if not mine:
        return None
    parts = []
    remaining = 200
    for words in _recent_clauses(mine, turns):
        if len(words) > remaining: break
        parts.append(words)
        remaining -= len(words) + len(", then ")
    if len(parts) >= 2 or (single and parts):
        return ", then ".join(reversed(parts))
    return None


def _routine(turn, prior):
    """Recognize only a sequence the ordinary naming interaction can reproduce."""
    def eligible(t):
        return (t and t.get("at") is not None and t.get("outcome") == "changed"
                and t["status"] == "merged" and not t.get("retired") and not t.get("used"))

    if not eligible(turn):
        return None
    # Recognition still compares one compound request or a pair of nearby turns.
    mine = {"name": turn["campsite"]}
    words = _sequence(mine, [turn])
    if words or not eligible(prior):
        return words
    return _sequence(mine, [prior, turn])


def _already_named(words):
    # Use the latest public definition.
    return any(words == lesson["meaning"] for lesson in chronicle.lessons(WORLD))


def _third_time(issue):
    """Count distinct occasions across this forest. Never look ahead to queued turns."""
    if issue.get("used"):
        return False
    turns = WORLD.current()
    here = issue["campsite"]
    prior = next((t for t in reversed(turns) if t["id"] < issue["id"] and t["campsite"] == here), None)
    words = _routine(issue, prior)
    if not words:
        return False

    previous, seen = {}, {}
    occasions = 0
    for turn in turns:
        if turn["id"] > issue["id"]:
            break
        place = turn["campsite"]
        earlier = previous.get(place)
        previous[place] = turn
        if turn.get("repetition") and place == here and issue["at"] - turn["at"] < OCCASION_SECONDS:
            return False
        # Most of a long history ends in a different action. Skip reconstructing it.
        if not issue.get("performed") and not turn.get("performed") and turn.get("steps"):
            last, wanted = turn["steps"][-1], issue["steps"][-1]
            if last.get("tool") != wanted["tool"] or last.get("thing") != wanted["thing"]:
                continue
        if _routine(turn, earlier) != words:
            continue
        last_time = seen.get(place)
        seen[place] = turn["at"]
        if last_time is None or turn["at"] - last_time >= OCCASION_SECONDS:
            occasions += 1
            if occasions == 3:
                return turn["id"] == issue["id"] and not _already_named(words)
    return False


def public_line(turn):
    """The account kept with a turn, told afresh when its words were withdrawn: the old line may repeat them."""
    if "stood" in turn:
        return lost(turn)["line"]
    if turn.get("retired") and turn["status"] == "merged" and "after" in turn:
        return chronicle.passage(turn) or "Nothing changed."
    return turn.get("line")


def _receipt(turn):
    if not turn:
        return None
    line = "That change was taken back." if turn["status"] in ("not like that", "undone") else public_line(turn)
    receipt = {"id": turn["id"], "status": turn["status"], "line": line,
               **({"flicker": turn["flicker"]} if "flicker" in turn else {})}
    if "stood" in turn:
        return dict(receipt, outcome="lost", line=lost(turn)["line"])
    # Describe this turn even if a visitor has since changed the campsite.
    if chronicle.witnessed_change(turn):
        receipt["changed"] = True
        if words := turn.get("spoken"):
            revision = turn["phrase"].get("revision")
            receipt.update(spell=words, meaning=describe(turn["steps"]), learned=turn.get("source") == "confirmation",
                           sprig=chronicle.sprigs(chronicle.lessons(WORLD)).get(revision))
    return receipt


def _latest_change(turn, undo):
    if not turn:
        return None
    change = Change.recorded(turn)
    merged = turn["status"] == "merged"
    return {
        "id": turn["id"], "status": turn["status"], "line": public_line(turn),
        "undoable": undo and undo["id"],
        "composed": bool(merged and "stood" not in turn and change and turn.get("inside")),
        "change": chronicle.passage(turn, change) if merged and change else "",
    }


def _forest(ref, since, known, find, focus, issue, campsites, turns, after):
    over = next((turn for turn in turns if "stood" in turn), None)
    now = time.time()
    wanted = place_name(find).casefold() if not over else ""
    visible, match = _visible_campsites(campsites, ref, known, wanted, now, over)
    # A focus can select only an already discovered place. Never search by marker alone.
    mine = next((c for c in visible if c["ref"] == ref), None)
    undo = _undo_target(mine, turns) if not over else None
    if wanted:
        target = next((c for c in visible if c["name"] == match), None)
    else:
        target = next((c for c in visible if focus and c.get("mark") == focus), None)
    past = [i["stood"] for i in WORLD.issues if i.get("stood") is not None]
    age = now - min(c.get("since", now) for c in campsites) if campsites and not over else None
    # A later visit can land a turn before this tab receives its own result.
    return {
        "you": mine and mine["name"],
        "mark": mine and mine["mark"],
        "last": _latest_change(_turn(mine, turns), undo),
        "sequence": recent_sequence(mine, turns) if not over else None,
        "receipt": _receipt(_turn(mine, turns, issue)) if issue else None,
        "campsites": visible,
        "match": match,
        "memory": place_memory(target, turns) if target and not over else None,
        "arrival_memory": place_memory(mine, turns, enduring=True, after=after) if mine and not over else None,
        "echoes": list(chronicle.echoes(turns, mine["name"], map_mark(mine), since))
                  if mine and not over and since is not None else [],
        "free": [] if mine else WORLD.free()[:1],
        "fires": over.get("fires") if over else sum(lit(c, now) for c in campsites),
        "rings": sum(bool(i.get("regrown")) for i in WORLD.issues),
        "over": lost(over) if over else None,
        # The time to beat, and how long this forest has stood since its first campsite.
        "record": lasted(max(past)) if past else None,
        "standing": lasted(age) if age is not None else None,
        # The forest as tree rings: how long each one stood, this one's age, and its campsites by whether a fire is lit.
        "past": past, "age": age, "glades": [lit(c, now) for c in campsites],
        # A light shows the way there. A fire can be followed by this while it burns, and by its fireflies for as long
        # as they stay. After that nothing leads there but its name.
        "lights": [light(c["mark"]) if not over and shines(c, now) else None for c in campsites],
        # How each of those fires burns, and how near an unfed one is to the trees, in twentieths. Anyone can see as much
        # from above. Kindling laid and never sparked is no fire, and shows nothing.
        "stages": [None if over else fire(c, now) if lit(c, now) else None for c in campsites],
        "urgencies": [None if over or (near := danger(c, now)) is None else round(near * 20) / 20 for c in campsites],
        "doused": [not over and fireflies(c, now) for c in campsites],
        # The sky's answer over each campsite, in its spell's colour, so the map can join the places it travelled.
        "skies": [None if over else aurora(c, now) for c in campsites],
        # Where each was made, for those whose maker chose: an offset from the first spark.
        "spots": [c.get("spot") for c in campsites],
        # Whether the spirit knows any taught words anywhere. Words outlive a burned forest, not a clean slate.
        "remembers": bool(SPARK.known()),
        **_actions(mine, over, turns),
    }


def look(ref="", find="", issue=None, *, mark=None):
    """An agent can also look up a place by its public name."""
    seen = forest(ref, find=find, issue=issue, mark=mark)
    mine = next((c for c in seen["campsites"] if c["name"] == seen["you"]), None)
    if seen["over"]: return {"receipt": seen["receipt"], "look": "There's nothing left but ash.", "over": f"{seen['over']['score']} {seen['over']['line']}"}
    if not mine: return {"expired": True, "reply": "Find a campsite by name first."}

    def view(c):
        return {"campsite": c["name"], "title": c.get("title"), "look": c["look"], "here": c["things"],
                "fire": c["fire"], "logs": logs(c)}

    near = [c for c in seen["campsites"] if c["name"] != seen["you"]]
    return {**view(mine), "mark": seen["mark"], "last": seen["last"], "receipt": seen["receipt"], "match": seen["match"],
            "neighbours": [view(c) for c in near],
            "sequence": seen["sequence"], "phrases": [], "ideas": seen["asks"], "parts": seen["ideas"]}


def enter(text, spot=None, visitor=None):
    """A name is a path. Taking one nobody has taken makes its campsite, where the visitor pointed if they did."""
    try:
        if visitor: visitor_name(str(visitor))
        title = valid_title(text)
    except ValueError as error:
        return {"reply": str(error)}
    with ACTION_LOCK, WORLD.lock:
        # A lookup settles unattended fires, even on the first request in hours.
        here = WORLD.find(title)
        over = WORLD.over()
        created = bool(over) or not here
        if created:
            with WORLD.batch():
                if over:
                    WORLD.regrow()
                here = WORLD.join(title, spot)
        return {"title": here["title"], "mark": map_mark(here), "campsite": here["name"], "created": created}


GONE = "That light has gone out."


def follow(token, visitor=None):
    """A light shows the way there: arrive at the campsite whose fire or fireflies can be seen now, as its name
    would lead. Nothing is made and nothing is written. A light that has gone, or a forest that has, leads nowhere."""
    try:
        if visitor: visitor_name(str(visitor))
    except ValueError as error:
        return {"reply": str(error)}
    with WORLD.lock:
        # Reading the map settles unattended fires first, as a lookup by name does.
        campsites = WORLD.map_places()
        if over := WORLD.over():
            return {"reply": lost(over)["line"]}
        now = time.time()
        here = next((c for c in campsites if shines(c, now) and light(c["mark"]) == token), None)
        if not here:
            return {"reply": GONE}
        return {"title": here["title"], "mark": here["mark"], "campsite": here["name"], "created": False}


def name_campsite(ref, text):
    """Serialize naming with drafts, which replace the entire campsite when they land."""
    if not ACTION_LOCK.acquire(blocking=False):
        return {"reply": "I’m still working. Try the name again in a moment."}
    try:
        pending = last(ref)
        if pending and pending["status"] in ("open", "building"):
            return {"reply": "Let me finish your last request first."}
        try:
            title = WORLD.name_campsite(ref, text)
        except ValueError as error:
            return {"reply": str(error)}
        return {"title": title, "reply": f"We’ll call this place {title}. Its earlier names still lead here."}
    finally:
        ACTION_LOCK.release()


def book(ref):
    mine = WORLD.of(ref)
    live = {p["form"] for p in SPARK.known()}
    return chronicle.book(WORLD, ref, live, lambda form, said: plain(concrete(form, said), mine), lost)


def whisper(place):
    """One detail the spirit can notice here, without offering a solution."""
    heat = fire(place)
    if heat == "embers" and place.get("live"):
        return "Sparks are drifting out past the fire pit."
    if heat == "cold":
        return "I curled up in the ashes. They’re cold all the way through."
    if heat == "embers":
        return "There’s a little red heart beating under the ash."
    if aurora(place):
        return "When the sky moves like that, I can’t help swaying with it."
    if heat:
        return "I can feel the fire all the way out to the tips of my lichen."
    return {
        "pines": "When the wind moves through the pines, I can hear the sea.",
        "birch": "Put an ear to a birch. I like to listen to the water climbing.",
        "meadow": "The grass bends in waves. From down here it’s a green sea.",
        "river": "The river keeps saying something. I almost have it.",
        "barn": "I like the little stripes of moonlight between the boards.",
        "ridge": "Up here I can hear the wind coming before it reaches us.",
    }[place["terrain"]]


UNCHANGED = "That's what I do already. What else could I do?"
WORDS_KNOWN = re.compile(r"(?:what|which) (?:magic )?(?:words|spells|phrases) do you (?:know|remember)(?: here)?|"
                         r"(?:teach|show|tell) me (?:a|your|some|the) (?:magic )?(?:words?|spells?)|do you know any (?:words|spells)")


def words_known(mine):
    """The words this campsite has met, as the page's own list has them. The rest are for finding."""
    words = _local_words(mine, WORLD.current())
    if not words: return "No words have been said here yet. Whisper a name and what it means, and I’ll keep it."
    named = [f"“{w}”" for w in words[:4]]
    line = named[0] if len(named) == 1 else ", ".join(named[:-1]) + " and " + named[-1]
    return f"Here I’ve heard {line}." + (f" There are {len(words) - 4} more in the book." if len(words) > 4 else "")


NOBODY = {"spark": "Nobody has lit a fire here yet.", "douse": "Nobody has put out a fire here yet.",
          "log": "Nobody has added a log here yet.", "kindling": "Nobody has added kindling here yet.",
          "lichen": "Nobody has changed my colour here."}


def ago(seconds):
    """How long ago, the way the spirit would say it."""
    minutes, hours, days = int(seconds // 60), int(seconds // 3600), int(seconds // 86400)
    if minutes < 2: return "just now"
    if hours < 1: return f"{minutes} minutes ago"
    if days < 1: return "an hour ago" if hours == 1 else f"{hours} hours ago"
    return "yesterday" if days == 1 else f"{days} days ago"


@dataclass
class Dialogue:
    """One conversation at a place. HTTP reconstructs it from this tab's words on each turn."""
    ref: str
    agent: bool = False
    visitor: str | None = None  # the name this visitor goes by, if they gave one
    question: Question | None = None
    about: str | None = None

    def respond(self, action, body):
        """Rebuild a review from text only. Never execute client-supplied plans or share pending words."""
        text = str(body.get("text", "")).strip()
        if self.visitor is not None:
            try:
                self.visitor = visitor_name(str(self.visitor))
            except ValueError as problem:
                return {"failed": True, "reply": str(problem)}
        if len(text) > 200 or (action == "confirm" and len(str(body.get("definition", ""))) > 200):
            return {"failed": True, "reply": "Please shorten that to 200 characters or fewer."}
        here = WORLD.of(self.ref)
        if action in ("teach", "confirm"):
            problem = self._restore_question(body.get("question"), here)
            if problem:
                return problem
            if action == "confirm":
                review = self.teach(str(body.get("definition", "")))
                if not review.get("confirm"): return self.export(review, here)
                # source="save" also shares without acting. The agent runner sends it.
                try_now = body.get("try_now", body.get("source") != "save")
                answer = self.confirm(body.get("proposal"), try_now=try_now is True)
            else:
                previous = body.get("definition")
                if not previous and self.question.memory and not self.question.interrupted_by:
                    previous = recent_sequence(here, WORLD.current(), single=True)
                if (text.lower().startswith(("just ", "only ")) and
                        isinstance(previous, str) and 0 < len(previous) <= 200):
                    prior = definition(previous, plain(self.question.asked, here))
                    text = correction(text, read(prior, self.ref, here, teaching=True).get("steps", []))
                answer = self.teach(text)
        elif action in ("say", "command"):
            source = body.get("source")
            if action == "say" and source == "lookup":
                # A taught name takes precedence over the browser's map shortcut.
                form = portable(whole(heard(text), here), here)
                if not any(row["form"] == form for row in SPARK.known()):
                    return {"reply": "", "lookup": True}
                source = "input"
            self.about = str(body.get("about") or "") or None
            if self.about and len(self.about) > 200: self.about = None
            answer = self.say(text, source if source in ("book", "input", "echo", "map") else "api",
                              body.get("reading"), body.get("hearth"), command_only=action == "command",
                              observed=body.get("observed"), arrival=body.get("arrival"), after=body.get("after"))
        elif action == "guess":
            problem = self._restore_question(body.get("question"), here)
            if problem:
                return problem
            # Turning down a name for what we just did leaves the words to be guessed at like any others.
            self.question = replace(self.question, memory=None)
            answer = self.guess(body.get("tried"))
        elif action == "undo": answer = self.undo(body.get("issue"), body.get("undo"))
        elif action == "listen": answer = self.listen()
        elif action == "preview": answer = self.preview(text)
        elif action == "invent":
            answer = self.invent(text)
            if answer.get("ask") and body.get("sequence"):
                if body["sequence"] != recent_sequence(here, WORLD.current()):
                    return {"name_needed": True, "stale": True, "reply": "Something changed while we were talking. I kept your draft so we can check the steps together."}
                self.question = replace(self.question, memory=last(self.ref)["id"])
                answer = self.teach(body["sequence"])
        elif action == "cancel": return self.cancel()
        elif action == "book": return book(self.ref)
        elif action == "name":
            if body.get("previous") != here["title"]:
                return {"failed": True, "reply": "The name has changed. Cancel and tap the new name to try again."}
            return name_campsite(self.ref, text)
        else: raise ValueError("Unknown move")
        if answer.get("confirm") and (body.get("visual") is True or action == "guess") and self.question:
            if effects := self.question.demonstration():
                answer["demonstration"] = effects
        return self.export(answer, here)

    def _restore_question(self, q, here):
        """Reconstruct the question from this tab's words and the public record."""
        if not isinstance(q, dict) or q.get("mark") != map_mark(here):
            return {"reply": "Ask me again in this campsite.", "stale": True}
        request, words = q.get("request"), q.get("words")
        if "correction" in q or not all(isinstance(t, str) and 0 < len(t) <= 200 for t in (request, words)):
            return {"reply": "Which words should I learn?", "stale": True}
        elif q.get("revising"):
            if request != words or not self.revise(words):
                return {"reply": "Those words have changed. Ask me again.", "stale": True}
        elif q.get("inventing"):
            if request != words: return {"reply": "Give that phrase a name again.", "stale": True}
            result = self.invent(words)
            if not self.question: return result
            if "memory" in q:
                return self._check_memory(here, q["memory"])
        else:
            self.question = Question(whole(words, here), request)
            if None not in request_context(self.question, self.ref, here):
                return {"reply": "Those words have changed. Ask me again.", "stale": True}

    def _check_memory(self, here, memory):
        """A later turn changes the approval, never the steps being named."""
        turns = WORLD.current()
        if type(memory) is not int or not _turn(here, turns, memory):
            self.cancel()
            return {"reply": "The campsite has changed. Ask me again.", "stale": True}
        latest = _turn(here, turns)["id"]
        changed = latest != memory or not recent_sequence(here, turns, single=True)
        self.question = replace(self.question, memory=memory, interrupted_by=latest if changed else None)

    def export(self, answer, here):
        if self.question and (answer.get("ask") or answer.get("confirm")):
            q = self.question
            answer["question"] = {"words": plain(q.asked, here), "mark": map_mark(here),
                                  "request": q.request, "inventing": q.inventing,
                                  **({"revising": True} if q.revising else {})}
            if q.memory:
                answer["question"]["memory"] = q.memory
        if self.about: answer["about"] = self.about
        return answer

    def _arrival_reply(self, changes, observed, arrival, after):
        """Recall the greeting, or the latest local change since the previous visit."""
        self.about = None
        if type(after) is not int or after < 0:
            after = None
        with WORLD.lock:
            visit = forest(self.ref, after=after)
            memory, latest = visit["arrival_memory"], visit["last"]
            # Undo can replace a trace without changing the latest turn number.
            if ((observed is not None and observed != (latest["id"] if latest else 0))
                    or (arrival is not None and arrival != (memory["trace"] if memory else ""))
                    or (arrival is None and observed is not None and latest and latest["status"] == "undone")):
                return {"reply": "The campsite has changed. Ask me again." if changes
                        else "I can’t tell which words they used here."}
            if changes:
                recent = next((i for i in reversed(WORLD.current()) if i["id"] > (after or 0)
                               and i["campsite"] == visit["you"] and chronicle.witnessed_change(i)), None)
                if not recent:
                    return {"reply": "It’s quiet here. Nothing has changed."}
                # A plain action or a removal can leave an older spell visible.
                # Never credit that spell for the newer change.
                if not memory or not memory["trace"].startswith(f"{recent['id']}:"):
                    line = chronicle.passage(recent)
                    if memory and memory.get("woven") and after is not None:
                        line = f'{memory["woven"]} {line}'
                    return {"reply": line}
            if not memory:
                return {"reply": "I can’t tell which words they used here."}
            self.about = memory["words"]
            line = memory.get("woven") or f'{memory["change"]} They said “{self.about}”.'
            return {"reply": line, "arrival": memory["trace"], "sprig": memory["sprig"]}

    def _run_command(self, intent, said, source, mine, observed=None, arrival=None, after=None):
        """Only a recognized command gets here. Literal arguments never become build instructions."""
        kind, subject, _ = intent
        if kind in ("arrival", "changes"):
            return self._arrival_reply(kind == "changes", observed, arrival, after)
        if kind == "rename":
            return {"previous": mine["title"], "naming": subject, "reply": "What shall we call this place?"}
        if kind == "doer":
            return {"reply": self._doer(subject, mine)}
        if subject.lower() in ("that", "it", "those words", "this expression", "its meaning"):
            subject = self.about
            if not subject:
                return {"reply": "Which words do you mean?"}
        if kind in ("meaning", "teacher"):
            return self.preview(subject, teacher_only=kind == "teacher")
        if kind == "why":
            turn = last(self.ref)
            if (not turn or not turn.get("spoken") or turn["spoken"] != subject or
                    turn["status"] != "merged" or turn.get("retired")):
                return {"reply": "Which words do you mean?"}
            return {"reply": f'I heard “{subject}”. At the time, that meant “{describe(turn["steps"])}”.'}
        return self.trace(subject, kind)

    def _doer(self, deed, mine):
        """Who last did it here, as the memory kernel recalls this forest."""
        done = chronicle.last_deed(WORLD, mine["name"], deed)
        if not done:
            return NOBODY.get(deed) or f"Nobody has turned me {deed.split()[1]} here."
        issue = done["issue"]
        mine_too = self.visitor and issue.get("visitor") == self.visitor and not issue.get("agent")
        name = "You" if mine_too else done["who"][0].upper() + done["who"][1:]
        colour = f" turned me {Change.recorded(issue).lichen}" if deed.startswith("lichen") else " did"
        words = f", with “{issue['spoken']}”" if issue.get("spoken") else ""
        return f"{name}{colour}{words}, {ago(time.time() - issue['at'])}."

    def trace(self, words, topic="all"):
        mine = WORLD.of(self.ref)
        got = read(heard(words), self.ref, mine)
        if not exact_phrase(got, words, mine):
            return {"reply": f"I haven't been taught “{words}”."}
        phrase = got["phrase"]
        self.about = words
        if topic in ("last", "remember"):
            spoken = plain(concrete(phrase["form"], words), mine)
            if topic == "remember":
                memory = chronicle.recollection(WORLD, mine, phrase["form"], spoken, got["steps"])
                account = f'Today “{spoken}” means {describe(got["steps"])}. ' + memory
            else:
                account = chronicle.last_telling(WORLD, spoken)
            return {"reply": account}

        def descendants():
            children = SPARK.dependents(got["used"][0], self.ref)
            return [f'“{plain(SPARK.phrase(row.id)["form"], mine)}”' for row in children]

        if topic == "woven":
            names = descendants()
            return {"reply": ("I hear those words in " + ", ".join(names) + ".") if names
                    else "I don’t know another spell that uses those words yet."}
        trail = chronicle.provenance(WORLD, phrase["form"], chronicle.lessons(WORLD),
                                     [SPARK.phrase(i)["form"] for i in got["used"][1:]],
                                     lambda form, said: plain(concrete(form, said), mine))
        rows = trail["editions"]
        trail["current"] = describe(got["steps"])
        def where(r):
            return f'{r["title"]} (Forest {r["forest"]})'
        parts = [f'“{r["words"]}” from {where(r)}' for r in trail["dependencies"]]
        places = list(dict.fromkeys(where(r) for r in trail["uses"] if not r["nested"]))
        changes = [f'At {where(r)} I learned to {r["meaning"]}.' for r in rows]
        if not rows or trail["current"] != rows[-1]["meaning"]:
            changes.append(f'Now I {trail["current"]}.')
        answers = {
            "origin": f'First taught at {where(rows[0])}.' if rows else "I have no record of the first lesson.",
            "parts": "It uses " + ", ".join(parts) + "." if parts else "It calls no other taught expressions.",
            "places": "It changed " + ", ".join(places) + "." if places else "I have no direct, lasting use on record.",
            "history": " ".join(changes),
        }
        if topic == "all":
            # Tell the first lesson once. A living connection isn't evidence of a cast.
            story = [answers["origin"]]
            if rows:
                story.append(f'I learned to {rows[0]["meaning"]}.')
            if rows and places == [where(rows[0])]:
                story.append("I saw it change that campsite.")
            elif places:
                story.append(answers["places"])
            story.extend(changes[1:] if rows else changes)
            if parts:
                story.append("It is woven from " + ", ".join(parts) + ".")
            if names := descendants():
                story.append("I hear those words in " + ", ".join(names[:3]) + ".")
            line = " ".join(story)
        else:
            line = answers[topic]
        return {"reply": f'“{words}” · {line}', "provenance": trail}

    def preview(self, words, teacher_only=False, *, alternative=None):
        mine = WORLD.of(self.ref)
        got = read(heard(words), self.ref, mine)
        if not exact_phrase(got, words, mine):
            return {"reply": f"I haven't been taught “{words}”."}
        phrase = got["phrase"]
        # An unresolved choice must preserve the subject of “trace that”.
        if not alternative:
            self.about = words
        history = chronicle.lessons(WORLD)
        chronicle.attribute(WORLD, [phrase], history)
        origin = _current_origin(phrase)
        if origin and phrase.get("teacher"):
            credit = f"{phrase['teacher']} taught me those words at {origin}."
        elif origin:
            credit = f"I learned those words at {origin}."
        elif phrase.get("origin"):
            credit = f"I learned those words at {phrase['origin']} in an earlier forest."
        else:
            credit = "Those words came from an earlier telling."
        if teacher_only: return {"reply": credit}
        now = time.time()
        note = forecast(mine, got["steps"], now)
        meaning = describe(got["steps"])
        notice = "These words also have a lesson. " if alternative else ""
        line = f"{notice}“{words}” means {meaning}. {credit}{note}"
        # Publish only the same actions described in the preview. The reading
        # still binds a later request to the exact lesson that was shown.
        steps = [{"tool": step["tool"], "thing": step["thing"]} for step in got["steps"]]
        answer = {"reply": line, "reading": reading(got), "words": words, "origin": origin, "steps": steps,
                  "sprig": chronicle.sprigs(history).get(phrase.get("revision"))}
        if any(step["tool"] in ("add", "spark") for step in steps):
            answer["hearth"] = actions.hearth(mine, now)
        if alternative:
            answer["command"] = alternative.label
        return answer

    def cancel(self):
        self.question = None
        return {"reply": "Never mind, then. What would you like?"}

    def name_taken(self):
        self.cancel()
        return {"reply": "Those words already mean something to me. What else could we call it?", "name_needed": True}

    def reserved_name(self):
        self.cancel()
        return {"reply": "I use those words as a command. What else could we call it?", "name_needed": True}

    def _check_name(self, pending, mine):
        """Only the spirit's request to repair failed words can replace a live meaning."""
        words = plain(pending.asked, mine)
        got = read(words, self.ref, mine)
        if pending.revising and exact_phrase(got, words, mine):
            return
        if not pending.inventing and got.get("used"):
            failed = SPARK.wary(got["used"])
            if failed and concrete(failed, words) == portable(pending.asked, mine):
                return
        if command(words) or command(pending.request):
            return self.reserved_name()
        # A second visitor can finish teaching while this question is still open.
        if got.get("lost") != words:
            return self.name_taken()

    def invent(self, words):
        """Reserve no names and never act on a proposed name, even if it already works."""
        self.cancel()
        mine = WORLD.of(self.ref)
        name = phrase_name(words)
        if not name:
            if command(words):
                return self.reserved_name()
            return {"reply": "Give it a short name of its own.", "name_needed": True}
        if ordinary_word(name):
            return self.name_taken()
        asked = whole(heard(name), mine)
        if asked != f"{name} at the {mine['name']}" or read(name, self.ref, mine).get("lost") != name:
            return self.name_taken()
        self.question = Question(asked, name, inventing=True)
        return self.question.ask(f'“{name}” … What shall I do when I hear it?')

    def revise(self, words):
        """Open a live phrase to a new meaning. Only a whole phrase someone taught, never a plain action."""
        mine, name = WORLD.of(self.ref), phrase_name(words)
        if not name or not exact_phrase(read(name, self.ref, mine), name, mine): return None
        self.question = Question(whole(heard(name), mine), name, revising=True)
        return self.question.ask(f"What should “{name}” mean instead?")

    def _change_notice(self, asked, mine):
        """What a new meaning replaces, and every spell the kernel says would change with it."""
        words = plain(asked, mine)
        got = read(words, self.ref, mine)
        now = f"Now “{words}” means {describe(got['steps'])}. "
        if got["phrase"]["form"] != portable(asked, mine):
            # Said through a pattern. The new lesson is an exception and the pattern keeps its meaning.
            return now + "Only these words would change, not the other colors. "
        woven = [plain(form, mine) for form in woven_from(got["phrase"]["form"], self.ref, mine)]
        if not woven: return now + "No other spell is woven from it. "
        return now + "This would also change " + ", ".join(f"“{w}”" for w in woven) + ". "

    def name_memory(self, name, mine, observed):
        """Offer a reading of a local memory. Only confirmation can publish it."""
        if ordinary_word(name.lower()):
            return {"reply": "I already know that word. What else shall we call it?"}
        answer = self.invent(name)
        if not answer.get("ask"):
            return {"reply": answer["reply"]}
        sequence = recent_sequence(mine, WORLD.current(), single=True)
        if not sequence:
            return answer
        turn = last(self.ref)
        if observed is not None and observed != turn["id"]:
            self.cancel()
            return {"reply": "The campsite has changed. Which steps did you mean?"}
        self.question = replace(self.question, memory=turn["id"])
        return self.teach(sequence)

    def say(self, text, source="input", expected=None, hearth=None, *, learned=None, command_only=False,
            observed=None, arrival=None, after=None, reviewed_steps=None):
        mine, said = WORLD.of(self.ref), text
        if hearth is not None and hearth != actions.hearth(mine, time.time()):
            return {"reply": "The fire has changed. Ask me again."}

        # A reviewed phrase can only execute its reviewed meaning. A command button
        # can only run a command. Neither may fall through to the other on failure.
        intent = command(said) if expected is None and learned is None else None
        if command_only and not intent:
            return {"failed": True, "reply": "I can’t use those words as a command."}
        if intent:
            if not command_only:
                # A spell can be older than the command that now shares its name.
                form = portable(whole(heard(said), mine), mine)
                if any(row["form"] == form for row in SPARK.known()):
                    return self.preview(said, alternative=intent)
            if intent.kind == "spell":
                return self.name_memory(intent.subject, mine, observed)
            if intent.kind == "define":
                answer = self.revise(intent.subject) or self.invent(intent.subject)
                if answer.get("ask"):
                    answer = self.teach(intent.detail)
                return {**answer, "definition": intent.detail}
            return self._run_command(intent, said, source, mine, observed, arrival, after)

        previous_topic, self.about = self.about, None
        self.cancel()
        text = heard(said)
        # A question can acquire a costly reading when someone teaches a
        # spell elsewhere. Only a deliberate cast should run that reading.
        if expected is None and learned is None and (question := request_question(said)):
            if question.kind == "request":
                asked = read(question.subject, self.ref, mine)
                if exact_phrase(asked, question.subject, mine):
                    return self.preview(plain(concrete(asked["phrase"]["form"], question.subject), mine))
                if asked.get("used"):
                    return {"reply": "Ask me about one spell at a time."}
            if advice := fire_advice(question, mine):
                return {"reply": advice}
        got = read(text, self.ref, mine, everyday=True)
        if expected is not None and "steps" not in got:
            return self.preview(said)
        if "elsewhere" in got: return {"reply": "Open that campsite on the map first. I can only work where we are."}
        if "lost" in got:
            # A specific request such as “could you gather …” takes precedence
            # over a generic question. Keep whole accounts ahead of list repair.
            if grown := stretch(got["lost"], self.ref, mine):
                self.question = Question(whole(got["lost"], mine), said)
                return self.teach(f"{grown['known']}, but {grown['color']}")
            if WORDS_KNOWN.fullmatch(place_name(said).casefold().strip(" .!?")):
                return {"reply": words_known(mine)}
            detail = clarification(text, got["lost"], got.get("preceding", 0))
            if detail and got["lost"] == text:
                return {"reply": detail}
            if reply := conversation(said, mine=mine, observation=whisper(mine), about=previous_topic):
                return {"reply": reply}
            if detail:
                return {"reply": detail}
            if name := bare_name(said):
                if ordinary_word(name):
                    return {"reply": f"What would you like to do with {name}?"}
                if name == heard(name) and recent_sequence(mine, WORLD.current()):
                    return self.name_memory(name, mine, observed)
            words = whole(got["lost"], mine)
            if command(plain(words, mine)):
                return self.reserved_name()
            self.question = Question(words, said)
            return self.question.ask(f"“{plain(words, mine)}” is new to me.\nWhat does it mean?")
        if reviewed_steps is not None and got["steps"] != reviewed_steps:
            return {"reply": "The request has changed. Ask me again."}
        # A reviewed phrase can only be cast with the meaning that was shown.
        if expected is not None:
            if not exact_phrase(got, said, mine):
                return {"reply": "The request has changed. Ask me again."}
            if reading(got) != expected:
                revised = self.preview(said)
                revised["reply"] = "Something has changed. " + revised["reply"]
                return revised
        if wary := SPARK.wary(got["used"]):  # words that have gone wrong as often as well are taught again before they are used
            words = concrete(wary, said).replace("{P}", f"the {mine['name']}")
            self.question = Question(words, said)
            if None not in request_context(self.question, self.ref, mine):
                # A failing phrase can be nested inside a longer routine. Repair
                # just that phrase without replaying unreviewed outer steps.
                self.question = Question(words, plain(words, mine))
            return self.question.ask(f"I've done “{plain(words, mine)}” before, and it went wrong. What should I do instead?",
                                     review=plain(words, mine) == retry_words(mine))
        return self._submit(mine, said, source, got, learned, hearth)

    def _submit(self, mine, said, source, got, learned=None, hearth=None):
        phrase, inside, alongside = turn_phrases(got, self.ref, learned)
        if phrase:
            self.about = plain(concrete(phrase["form"], said), mine)
        # Store only the canonical public expression from a single reading.
        # Null records a mixed use.
        spoken = None
        if phrase and len(got["parts"]) == 1 and exact_phrase(got, said, mine):
            spoken = plain(concrete(phrase["form"], said), mine)
        with SUBMIT_LOCK:
            issue = WORLD.add_issue({"place": self.ref, "mark": map_mark(mine), "source": source,
                                     "agent": self.agent, **({"visitor": self.visitor} if self.visitor else {}),
                                     "campsite": mine["name"], "title": mine.get("title"),
                                     "said": said, "spoken": spoken, "steps": got["steps"],
                                     **({"segments": got["segments"]} if got.get("segments") else {}),
                                     **({"hearth": hearth} if hearth is not None else {}),
                                     "status": "open", "phrase": phrase, "inside": inside,
                                     "alongside": alongside, "used": got["used"], "at": time.time()})
            start_action(issue)
        origin = _current_origin(phrase) if phrase and phrase.get("mark") != map_mark(mine) else None
        line = f"I learned those words at {origin}. Watch." if origin else "Watch."
        answer = {"reply": line, "issue": issue["id"]}
        if not self.agent: answer["undo"] = _undo_proof(issue)
        return answer

    def undo(self, expected, proof):
        """Restore this change alone. The lesson and its standing survive."""
        if not ACTION_LOCK.acquire(timeout=1):
            return {"failed": True, "reply": "I’m in the middle of something. Try again in a moment."}
        try:
            with WORLD.lock:
                turn = _undo_target(WORLD.of(self.ref), WORLD.current())
                eligible = (turn and type(expected) is int and turn["id"] == expected
                            and turn.get("mark") and isinstance(proof, str) and proof.isascii()
                            and hmac.compare_digest(proof, _undo_proof(turn)))
                if not eligible or not WORLD.undo(turn):
                    return {"stale": True, "reply": "That change can’t be undone anymore."}
                reply = "I’ve put it back the way it was."
                if turn["used"]:
                    reply += " I still remember the words."
                return {"reply": reply}
        finally:
            ACTION_LOCK.release()

    def teach(self, meaning):
        """A new meaning for the words, in every campsite: the words belong to the forest."""
        pending, mine = self.question, WORLD.of(self.ref)
        if not pending: return {"reply": "Tell me what you'd like."}
        asked = pending.asked
        # Editing a proposal invalidates the previous confirmation, even if the edit fails.
        pending = replace(pending, lesson=None)
        self.question = pending
        if problem := self._check_name(pending, mine):
            return problem
        original = meaning
        grown = stretch(plain(asked, mine), self.ref, mine)
        if grown and original == f"{grown['known']}, but {grown['color']}":
            return self._open_pattern(pending, mine, original, grown)
        meaning = definition(original, plain(asked, mine))
        got = read(meaning, self.ref, mine, teaching=True)
        if "steps" not in got:
            return self.question.ask(f"I don't follow “{got.get('lost', meaning)}”. Can you say that part another way?")
        words, body = portable(asked, mine), []
        for part in got["parts"]:
            clause = portable(whole(part, mine), mine)
            if clause == words:
                # Capture the previous meaning so an edit cannot refer to itself.
                body.extend(calls(read(part, self.ref, mine)["steps"]))
            else:
                body.append(clause)
        if [portable(whole(part, mine), mine) for part in got["parts"]] == [words]:
            return pending.ask(UNCHANGED)
        parents = [form for i in got["used"] if (form := SPARK.phrase(i)["form"]) != words]
        problems = SPARK.validate(words, body, self.ref)
        if problems and any(clause in parents for clause in body) and all(
                "does not read in the live grammar" in problem for problem in problems):
            # The kernel can read “nightfall at the P” where “nightfall at P”
            # fails. Keep the parent reference and validate the whole lesson again.
            body = [clause.replace(" at {P}", " at the {P}") if clause in parents else clause
                    for clause in body]
            problems = SPARK.validate(words, body, self.ref)
        if any("already the live" in p for p in problems):
            return pending.ask(UNCHANGED)
        if problems:
            return pending.ask("I can't learn it that way. Try other words.")
        revisions = lesson_revisions(words, got["used"])
        notice = "This will change the meaning for everyone. " if words in revisions else ""
        if pending.interrupted_by:
            prompt = f"The campsite changed. Shall I still remember “{plain(asked, mine)}” as “{describe(got['steps'])}”?"
        elif pending.memory and original == recent_sequence(mine, WORLD.current(), single=True):
            # Offer the reading of recent steps as a guess the visitor can correct.
            prompt = f"“{plain(asked, mine)}”… for what we just did: “{describe(got['steps'])}”?"
        elif pending.memory:
            prompt = f"“{plain(asked, mine)}”… So that means “{describe(got['steps'])}”."
        else:
            effect = describe(got["steps"]) if got["used"] else ", then ".join(got["parts"])
            prompt = (self._change_notice(asked, mine).rstrip() if pending.revising else
                      f"{notice}“{plain(asked, mine)}” means {effect}.")
        context = request_context(pending, self.ref, mine)
        steps = []
        if None in context and all(c is None or c[0] for c in context):
            steps = [s for c in context for s in (got["steps"] if c is None else c[0])]
        if steps and len(context) > 1:
            prompt += f" For the whole request I'll {describe(steps)}."
        if parents:
            prompt += (" The new meaning" if pending.revising else " This") + " is woven from " + ", ".join(f"“{plain(p, mine)}”" for p in parents).replace(" (any color)”", "”, in any color") + "."
        if not pending.interrupted_by:
            # The question says what yes does.
            prompt += (f" Shall it mean {effect} instead, for the whole forest? I’ll try it here." if pending.revising else
                       " Shall I remember it for the whole forest?" if pending.memory else
                       " Shall I remember it for the whole forest and try it here?")
        lesson = Lesson(form=words, body=body, steps=got["steps"], original=original, definition=meaning,
                        revisions=revisions, context=context, prompt=prompt,
                        trial_steps=steps if len(context) > 1 else None)
        self.question = replace(pending, lesson=lesson)
        return self.question.review()

    def _open_pattern(self, pending, mine, original, grown):
        """Offer to hear a known phrase with any colour in it."""
        if SPARK.validate(grown["form"], grown["body"], self.ref):
            return pending.ask("I can't learn it that way. Try other words.")
        context = request_context(pending, self.ref, mine)
        steps = []
        if None in context and all(c is None or c[0] for c in context):
            steps = [s for c in context for s in (grown["steps"] if c is None else c[0])]
        prompt = (f"“{plain(pending.asked, mine)}”… like “{grown['known']}”, but {grown['color']}? "
                  "Then I’d know it in any color. Shall I remember it for the whole forest and try it here?")
        lesson = Lesson(form=grown["form"], body=grown["body"], steps=grown["steps"], original=original,
                        definition=describe(grown["steps"]), revisions=lesson_revisions(grown["form"], []), context=context,
                        prompt=prompt, trial_steps=steps if len(context) > 1 else None, grown_from=grown["parent"])
        self.question = replace(pending, lesson=lesson)
        return self.question.review()

    def guess(self, tried):
        """Imagine one meaning the visitor has not turned down. Never one that would change nothing."""
        pending, mine = self.question, WORLD.of(self.ref)
        tried = tried if isinstance(tried, list) else []
        for idea in guesses(plain(pending.asked, mine), mine, WORLD.current()):
            if idea in tried:
                continue
            self.question = pending
            review = self.teach(idea)
            if not self.question:
                return review
            lesson = self.question.lesson
            blocked = forecast(mine, lesson.trial_steps or lesson.steps, time.time()) if lesson else ""
            if FIRELIGHT in blocked and hints_at(plain(pending.asked, mine), idea):
                # It knows what the words lean toward and says what it lacks. Nothing is taught and
                # nothing stays open: the same words can be tried again by firelight.
                self.question = None
                # The lichen flickers toward the colour it understood and fades. The spirit names no command.
                hue = idea.removeprefix("turn ") if idea.startswith("turn ") else None
                return {"reply": FIRELIGHT, **({"flicker": hue} if hue in LICHEN else {})}
            if not lesson or blocked:
                continue
            return {**self.question.review("Or this. " if tried else "Let me imagine it. "), "guess": True}
        self.question = replace(pending, lesson=None)
        return self.question.ask("I’ve run out of guesses. Tell me in your own words.")

    def confirm(self, proposal, *, try_now=True):
        """Publish a reviewed lesson. Only a requested trial earns action feedback."""
        pending = self.question
        if not pending or not pending.lesson:
            return {"reply": "That lesson is no longer waiting."}
        asked, request, lesson = pending.asked, pending.request, pending.lesson
        if proposal != pending.version:
            if pending.interrupted_by:
                return pending.review()
            return pending.review("The lesson has changed. ")
        mine = WORLD.of(self.ref)
        if problem := self._check_name(pending, mine):
            return problem
        current = read(lesson.definition, self.ref, mine, teaching=True)
        if (current.get("steps") != lesson.steps or
                lesson_revisions(lesson.form, current["used"]) != lesson.revisions or
                request_context(pending, self.ref, mine) != lesson.context):
            self.question = replace(pending, lesson=None)
            if "steps" not in current:
                return self.question.ask("Those words have changed. What should I do now?")
            revised = self.teach(lesson.original)
            if revised.get("confirm"):
                return self.question.review("Those words have changed. ")
            return revised
        with WORLD.batch():
            if pending.memory:
                if problem := self._check_memory(mine, pending.memory):
                    return problem
                if self.question.interrupted_by != pending.interrupted_by:
                    return self.teach(lesson.original)

            def reads_back(new):
                got = read(heard(plain(asked, mine)), self.ref, mine)
                return got.get("steps") == lesson.steps and got["used"][:1] == [new]

            was = woven_from(lesson.form, self.ref, mine) if lesson.form in lesson.revisions else {}
            if not SPARK.confirm(lesson.form, lesson.body, self.ref, verify=reads_back):
                self.question = None
                return {"name_needed": True, "reply": "That word slips away from me. What else could we call it?"}
            bloom = chronicle.remember(WORLD, mine, lesson.form, plain(asked, mine), describe(lesson.steps),
                                       {**lesson.revisions, **(lesson_revisions(lesson.grown_from, []) if lesson.grown_from else {})},
                                       map_mark(mine), self.agent, self.visitor,
                                       carried=[dict(form=f, words=plain(f, mine), was=was[f], meaning=now) for f, now in
                                                (woven_from(lesson.form, self.ref, mine) if was else {}).items() if f in was])
        if pending.memory or not try_now:
            self.question = None
            self.about = plain(asked, mine)
            return {"learned": True, "sprig": bloom, "reply": f"I’ll remember “{self.about}” wherever I grow."}
        reply = self.say(request, "confirmation", learned=lesson.form, reviewed_steps=lesson.trial_steps)
        return {**reply, "learned": True, "sprig": bloom, "reply": "I’ll remember. " + reply["reply"]}

    def listen(self):
        """Describe the campsite without choosing words for the visitor."""
        pending = last(self.ref)
        if pending and pending["status"] in ("open", "building"):
            return {"reply": "I’m still working on your last request.", "cue": "pause"}
        mine = WORLD.of(self.ref)
        return {"reply": whisper(mine), "cue": "observe"}
