"""Lesson history and passages from settled changes and confirmed lessons. Names belong to one forest."""
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import NamedTuple
import asyncio
import hashlib
import uuid
from language import concrete, describe, plain
from world import PAST_SKY, RETIRED, Change, fire, location, logs

FURNISHINGS = RETIRED - {"brush", "branches", "hay"}  # the comforts of older forests, told in their history


def lessons(world):
    """An immutable-by-convention snapshot, replaced only on confirmation."""
    return [row for row in world.lessons if not row.get("retired")]


def remember(world, mine, form, words, meaning, revisions, mark, agent, visitor=None):
    with world.lock:
        rows = world.lessons.copy()
        parent = next((r.get("revision") for r in reversed(rows) if not r.get("retired") and r["form"] == form), None)
        rows.append(dict(expression=hashlib.sha256(form.encode()).hexdigest(), revision=uuid.uuid4().hex,
                         previous=parent, mark=mark, forest=1 + sum(bool(i.get("regrown")) for i in world.issues),
                         after_issue=len(world.issues), by=mine["ref"], agent=agent,
                         **({"visitor": visitor} if visitor else {}),
                         campsite=mine["name"], title=mine.get("title"),
                         woven_from=[v for k, v in revisions.items() if k != form and v],
                         form=form, words=words, meaning=meaning))
        world.put(world.root / "lessons.json", rows)
        world.lessons = rows
        return sprigs(rows)[rows[-1]["revision"]]


def attribute(world, phrases, history=None):
    """Freeze the edition of every construction used by this turn, including dependencies."""
    if not phrases: return
    latest = {row["form"]: row for row in (lessons(world) if history is None else history)}
    for phrase in phrases:
        lesson = latest.get(phrase["form"])
        if lesson and lesson["by"] == phrase["by"]:
            phrase["origin"] = lesson.get("title")
            if lesson.get("visitor"): phrase["teacher"] = lesson["visitor"]
            for key in ("mark", "expression", "revision"):
                if key in lesson: phrase[key] = lesson[key]


def sprigs(history):
    """Derive illustration seeds from confirmed expressions, never from a private utterance.

    A new phrase inherits the stem of its first recorded ancestor. Its flower stays
    recognizable across revisions. Index by edition so sealed chapters keep their art.
    """
    seeds = {}
    for row in history:
        if not row.get("revision") or not row.get("expression"): continue
        flower = int(row["expression"][:8], 16)
        parents = [seeds[r] for r in row.get("woven_from", []) if r in seeds]
        seeds[row["revision"]] = [parents[0][0] if parents else flower, flower]
    return seeds


def witnessed_change(issue):
    """A lasting effect can be remembered. Refusals, Undo and forest loss have separate outcomes."""
    if issue.get("status") != "merged" or "stood" in issue or "after" not in issue:
        return None
    return Change.recorded(issue) or None


def exact_use(issue, words):
    """A longer request cannot establish which constituent caused a change."""
    if issue.get("retired"): return False
    if "spoken" in issue:
        return bool(words) and issue["spoken"] == words
    return bool(words) and issue["said"].lower().strip(" .!?") == words


def last_telling(world, words):
    """Recall a direct utterance, including endings that never count as successful uses."""
    earlier = False
    with world.lock:
        for issue in reversed(world.issues):
            earlier |= bool(issue.get("regrown"))
            if not issue.get("phrase") or not exact_use(issue, words):
                continue
            where = location(issue) + (" in an earlier forest" if earlier else "")
            if "stood" in issue:
                return f"Those were the last words {where}. {issue['caught']} The forest fell."
            if issue["status"] in ("undone", "not like that"):
                return f"The change {where} was taken back."
            if issue["status"] == "refused":
                if step := issue.get("blocked_step"):
                    return f"I stopped at step {step} {where}. Nothing changed. " + issue["line"]
                return f"I couldn’t carry it out {where}."
            if issue["status"] == "merged":
                line = passage(issue) or "Nothing changed."
                effects = issue.get("step_changes", [])
                if witnessed_change(issue) and False in effects and True in effects:
                    line += f" Only {sum(effects)} of {len(effects)} steps changed the campsite."
                return f"Last time {where}, I heard “{words}”. " + line
    return "I have no memory of those words being spoken on their own."


def old_fire(issue):
    """A turn from before kindling and spark, when making fire built a pit and lit it from a log."""
    return any(s["tool"] == "feed" or (s["tool"], s.get("thing")) == ("build", "fire pit") for s in issue.get("steps") or [])


def who(row, unnamed="Someone"):
    """Who did it: the name they gave, or nobody in particular. An agent always says so."""
    name = row.get("visitor")
    if row.get("agent"): return f"{name} (an agent)" if name else "An agent"
    return name or unnamed


def passage(issue, change=None, *, speaker=None):
    if change is None:
        change = Change.recorded(issue)
    lines = []
    speaker = speaker or who(issue)
    older = old_fire(issue) or not issue.get("steps")
    if change.fed and "fire pit" in change.removed:
        lines.append(f"{speaker} fed the fire.")
    for item in change.removed:
        lines.append(f"{speaker} cleared the {item}.")
    for item in change.added:
        if item == "fire pit":
            # Kindling brings a pit now, and is told as kindling.
            if older: lines.append(f"{speaker} made fire.")
            continue
        lines.append({# Older forests
                      "log pile": f"{speaker} stacked firewood.", "sign": f"{speaker} put up a sign.",
                      "flowers": f"{speaker} planted flowers.", "stones": f"{speaker} laid stones around the fire.",
                      "bunting": f"{speaker} hung bunting."}.get(item, f"{speaker} added a {item}."))
    if older:
        if change.rekindled:
            lines.append(f"{speaker} made fire.")
    else:
        if change.laid:
            lines.append(f"{speaker} added kindling.")
        if change.sparked:
            lines.append(f"{speaker} sparked the fire.")
    if change.fed and "fire pit" not in change.removed:
        lines.append(f"{speaker} fed the fire." if older else f"{speaker} added a log.")
    if change.doused and not (older and change.sparked):
        lines.append(f"{speaker} put out the fire.")
    if change.lichen:
        lines.append(f"The lichen turned {change.lichen}.")
    for key, active in change.sky.items():
        line = "Mist gathered." if key == "mist" else "The aurora appeared."
        lines.append(line if active else f"The {key} faded.")
    if sky := issue.get("aurora"):
        *first, last = sky["places"]
        lines.append(f"The sky answered “{sky['words']}”, spoken at {', '.join(first)} and {last}.")
    return " ".join(lines)


# Tending a fire is told as one sitting: one visitor's fire steps, taken close together, become one line.
SITTING = 15 * 60
COUNTS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}


def tending(issue, change):
    """A turn that only tended the fire, as its steps in order. None for anything else worth its own line."""
    if old_fire(issue) or not issue.get("steps") or issue.get("aurora"): return None
    if change.removed or set(change.added) - {"fire pit"} or change.lichen or change.sky: return None
    before, after = issue.get("hearth_before", {}), issue.get("hearth_after", {})
    added = max(1, after.get("tended", 0) - before.get("tended", 0)) if change.fed else 0
    steps = ["kindling"] * change.laid + ["spark"] * change.sparked + ["log"] * added + ["douse"] * change.doused
    return steps or None


def sitting(speaker, steps):
    """One sentence for a run of fire steps: “Wren lit the fire, added two logs and put it out.”"""
    told, lit, at = [], False, 0
    while at < len(steps):
        step = steps[at]
        if step == "kindling" and steps[at + 1:at + 2] == ["spark"]:
            told.append("lit the fire again" if lit else "lit the fire")
            lit, at = True, at + 2
        elif step == "spark":
            told.append("sparked the fire again" if lit else "sparked the fire")
            lit, at = True, at + 1
        elif step == "log":
            run = next((n for n in range(at, len(steps)) if steps[n] != "log"), len(steps)) - at
            told.append("added a log" if run == 1 else f"added {COUNTS.get(run, run)} logs")
            at += run
        else:
            told.append("added kindling" if step == "kindling" else "put it out" if told else "put out the fire")
            at += 1
    return f"{speaker} {told[0] if len(told) == 1 else ', '.join(told[:-1]) + ' and ' + told[-1]}."


def echoes(issues, home_name, mark, since):
    """Use the lesson's place of origin, without claiming who spoke it."""
    for issue in issues:
        if issue.get("retired") or issue["id"] <= since or issue["campsite"] == home_name: continue
        phrases = ([issue["phrase"], *issue["inside"]] if issue["phrase"] else []) + issue.get("alongside", [])
        if not phrases: continue
        change = witnessed_change(issue)
        if not change: continue
        words = [plain(concrete(p["form"], issue["said"]), {"name": issue["campsite"]}) for p in phrases if p.get("mark") == mark]
        if words:
            names = ", ".join(f"“{w}”" for w in words)
            spoken = issue["phrase"] and plain(concrete(issue["phrase"]["form"], issue["said"]), {"name": issue["campsite"]})
            # Link only an exact use of the outer phrase. Never quote a free-form request.
            if issue["inside"] and spoken not in words and exact_use(issue, spoken):
                verb = "wove" if issue.get("source") == "confirmation" else "used"
                prep = "into" if verb == "wove" else "in"
                line = f'At {issue["title"]}, someone {verb} {names} {prep} “{spoken}”.'
                yield [issue["id"], line, spoken]
                continue
            action = "used"
            if len(issue["steps"]) == 1 and (issue["steps"][0]["tool"] == "feed"
                                             or (issue["steps"][0]["tool"], issue["steps"][0]["thing"]) in (("add", "log"), ("add", "logs"))):
                action = "added a log using"
            elif len(words) == 1 and not issue["inside"] and all(s["thing"] in PAST_SKY for s in issue["steps"]):
                changes = change.sky
                if changes and exact_use(issue, words[0]):
                    effects = [("brought in the mist" if k == "mist" else "called the aurora")
                               if active else f"cleared the {k}" for k, active in changes.items()]
                    action = " and ".join(effects) + " using"
            yield [issue["id"], f'{who(issue)} {action} {names} {location(issue)}.']


def _arrival_change(issue, effect, trace, weaving=""):
    """Describe only the surviving part of a cast, never its full instructions."""
    doer = who(issue)
    if weaving:
        doer += f" {weaving} and"
    if trace == "fire pit":
        if effect.fed: return f"{doer} fed the fire here."
        if old_fire(issue) or not effect.sparked and not effect.laid: return f"{doer} made fire here."
        return f"{doer} sparked the fire here." if effect.sparked else f"{doer} laid kindling here."
    if trace == "lichen":
        return f"{doer} turned my lichen {effect.lichen}."
    return f"{doer} added this {trace}."


def _visible_trace(place, visible, effect):
    if "fire pit" in visible and (effect.fed or effect.sparked or effect.rekindled or effect.laid or "fire pit" in effect.added):
        return "fire pit"
    if "lichen" in visible and effect.lichen == place.get("lichen", "green"):
        return "lichen"
    return next((item for item in effect.added if item in visible), None)


def _weaving(issue, words, parents):
    # Only the dependencies recorded in this exact cast count. Today's
    # grammar and other phrases spoken alongside it cannot establish lineage.
    for part in issue.get("inside", []):
        parent = parents.get(part.get("revision"))
        if parent:
            if issue.get("source") == "confirmation":
                return f"wove “{parent}” into “{words}”"
            return f"cast “{words}”, woven from “{parent}”,"
    return ""


def place_memory(world, place, candidates, *, enduring=False, after=None):
    """Favor a lit hearth unless a new trace carries an earlier local lesson."""
    history = lessons(world)
    # A mark identifies a campsite, never a speaker. Name the shared words
    # without guessing who taught them. Skip patterns with unbound slots.
    parents = {r["revision"]: r["words"] for r in history
               if r.get("revision") and r.get("mark") == place["mark"]
               and (after is None or r.get("after_issue", 0) <= after)
               and "{X}" not in r["form"] and "{C}" not in r["form"]} if enduring else {}
    visible = set(place["things"]) | {"lichen"}
    if not place["lit"]:
        visible.discard("fire pit")
    best, priority = None, 0
    for words, issue in candidates:
        if not enduring and not words: continue
        if not (effect := witnessed_change(issue)): continue
        trace = _visible_trace(place, visible, effect) if words else None
        if enduring:
            # Walk backwards through *all* changes. Rebuilding an object or
            # relighting a cold hearth cannot revive credit for its old spell.
            visible.difference_update(effect.added, effect.removed, effect.sky)
            if effect.lichen: visible.discard("lichen")
            if effect.fed or effect.sparked or effect.rekindled or effect.laid or effect.doused: visible.discard("fire pit")
            if not trace: continue
        fresh = enduring and after is not None and issue["id"] > after
        weaving = _weaving(issue, words, parents) if fresh or after is None and enduring else ""
        if fresh and weaving:
            best = words, issue, effect, trace, weaving
            break
        score = 3 if trace == "fire pit" else 2 if trace else 1
        if score > priority:
            best, priority = (words, issue, effect, trace, weaving), score
        if not fresh and (priority == 3 or (enduring and "fire pit" not in visible)):
            break
    if not best: return None
    words, issue, effect, trace, weaving = best
    sprig = sprigs(history).get(issue["phrase"]["revision"])
    if enduring:
        # Undo can expose an older cast without changing the latest turn ID.
        # Even a single cast can leave several different traces.
        return {"mark": place["mark"], "words": words, "trace": f"{issue['id']}:{trace}", "who": who(issue),
                **({"woven": _arrival_change(issue, effect, trace, weaving)} if weaving else {}),
                "change": _arrival_change(issue, effect, trace), "sprig": sprig}
    return {"mark": place["mark"], "words": words, "meaning": describe(issue["steps"]),
            "change": passage(issue, effect), "sprig": sprig}


def book(world, ref, live, example, ending):
    """Only confirmed phrases and public outcomes reach the client. No drafts or free-form move logs."""
    reader = ForestReader()
    with world.lock:
        history = lessons(world)
        issues = [dict(i) for i in world.issues]
        mine = world.of(ref)
    title = mine and mine.get("title")
    chapters, pages, known = [], [], {}
    uses, revisions = defaultdict(list), defaultdict(list)
    for row in history:
        revisions[row["form"]].append(row)
    editions = {r["revision"]: r for r in history if r.get("revision")}
    art = sprigs(history)
    number, chapter = 1, {}
    for i in issues:
        if i.get("status") == "merged" and "after" in i and "stood" in i:
            # Preserve the public ending, even when nobody taught a phrase.
            account = ending(i) if i.get("caught") and (i.get("said") or i.get("source") == "neglect") else None
            chapters.append(dict(number=number, places=i.get("places", i.get("players")),
                                 fires=i.get("fires"), ending=account, words=chapter))
        elif change := witnessed_change(i):
            form = (i.get("phrase") or {}).get("form")
            # A compound request cannot establish which part changed the campsite.
            words = example(form, i["said"]) if form in live else None
            if not exact_use(i, words):
                words = None
            if words:
                reader.add(number, i, words)
                uses[form].append((number, i))
                if title and i.get("title") == title:
                    chapter[form] = words
            if mine and i["campsite"] == mine["name"]:
                steps = None if words else tending(i, change)
                last = pages[-1] if pages else None
                if steps and "at" in i and last and "until" in last and last["who"] == who(i) and i["at"] - last["until"] <= SITTING:
                    steps = last.pop("steps") + steps
                    pages.pop()
                page = dict(line=sitting(who(i), steps) if steps else passage(i, change), who=who(i), words=words)
                if steps and "at" in i:
                    page.update(steps=steps, until=i["at"])
                if words:
                    known[form] = words
                    # The margin belongs to the edition spoken then, even after a correction.
                    origin = editions.get(i["phrase"].get("revision"))
                    if origin and (origin["forest"] != number or origin["campsite"] != mine["name"]):
                        page["margin"] = f'Taught {location(origin)}'
                        if origin["forest"] != number:
                            page["margin"] += f' · Forest {origin["forest"]}'
                pages.append(page)
        if i.get("regrown"):
            number += 1
            pages, known, chapter = [], {}, {}
    sealed = {c["number"]: c["words"] for c in chapters}
    for row in history:
        form = row["form"]
        if form not in live: continue
        if row["forest"] == number and mine and row["campsite"] == mine["name"]:
            known.setdefault(form, row["words"])
        if row["forest"] in sealed and title and row.get("title") == title:
            sealed[row["forest"]].setdefault(form, row["words"])

    async def entry(form, words, through):
        rows = [r for r in revisions[form] if r["forest"] <= through]
        events = [(n, i) for n, i in uses[form] if n <= through]
        notes, parents = [], []
        for row in rows:
            author = who(row)
            notes.append(f'Forest {row["forest"]} · {author} taught “{row["words"]}” {location(row)} to mean “{row["meaning"]}”.')
            for revision in row.get("woven_from", []):
                parent = editions.get(revision)
                if parent and parent["forest"] <= row["forest"]:
                    if row is rows[0]:
                        parents.append(dict(words=parent["words"], sprig=art.get(revision)))
                    notes.append(f'Woven from “{parent["words"]}”, taught {location(parent)} in Forest {parent["forest"]}.')
        # Report an observed revision change only when the outer phrase stayed
        # the same and both inner lessons were used by it in recorded turns.
        seen = set()
        for n, issue in events:
            outer = issue["phrase"].get("revision")
            if not outer: continue
            for part in issue.get("inside", []):
                revision = part.get("revision")
                lesson = editions.get(revision)
                if not lesson or lesson["forest"] > n or (outer, revision) in seen: continue
                prior = lesson.get("previous")
                if (outer, prior) in seen:
                    notes.append(f'Forest {n} · “{words}” used the revision from {lesson.get("title") or lesson["campsite"]} of “{lesson["words"]}” '
                                 f'{location(issue)}. The new lesson was “{lesson["meaning"]}”.')
                seen.add((outer, revision))
        # Only compare names within the forest in which the lesson was confirmed.
        for n, i in events:
            origin = editions.get(i["phrase"].get("revision"))
            if origin and origin["forest"] == n and origin["campsite"] != i["campsite"]:
                doer = who(i, "someone")
                notes.append(f'In Forest {n}, {"an agent" if doer == "An agent" else doer} borrowed the words {location(i)}.')
                break
        seed = art.get(rows[-1].get("revision")) if rows else None
        first = rows[0] if rows else None
        origin = first and dict(where=location(first), forest=first["forest"], parents=parents,
                                meaning=first["meaning"], agent=first["agent"], who=who(first))
        memory = await recall(reader, form, through, editions, art)
        return dict(words=words, notes=notes, sprig=seed, origin=origin, memory=memory)

    async def compose():
        for c in chapters:
            c["words"] = [await entry(f, w, c["number"]) for f, w in c["words"].items()]
        entries = [await entry(f, w, number) for f, w in known.items()]
        available = {e["words"]: e["sprig"] for e in entries}
        return dict(number=number, campsite=mine and mine["name"], title=mine and mine.get("title"),
                    pages=[{k: v for k, v in p.items() if k not in ("steps", "until")} for p in pages[-30:][::-1]],
                    sprigs=available,
                    words=entries, chapters=chapters[::-1])

    return asyncio.run(compose())


class ForestReader:
    """Project each changed turn as an episode, linked to its words, speaker, place and forest.

    The book and phrase traces share this reader. Match the kernel's published query constants exactly.
    Never interpret arbitrary Cypher or expose the original player message.
    """
    def __init__(self):
        self.episodes = {}
        self.links = defaultdict(list)

    def add(self, forest, issue, words):
        uid = f'change:{issue["id"]:012d}'
        stamp = datetime.fromtimestamp(issue["at"], timezone.utc).isoformat() if issue.get("at") else None
        # The kernel's speaker: the name a visitor gave, or a visitor to the campsite where it happened.
        sender = who(issue, f'a visitor to {issue.get("title") or issue["campsite"]}')
        episode = dict(uuid=uid, valid_at=stamp, sender=sender, content=words)
        self.episodes[uid] = forest, issue, episode
        for form in {issue["phrase"]["form"], *(p["form"] for p in issue.get("inside", []))}:
            self.links[form].append(uid)

    def add_deeds(self, forest, issue, deeds):
        """A changed turn, mentioning what it did rather than any words."""
        uid = f'deed:{issue["id"]:012d}'
        stamp = datetime.fromtimestamp(issue["at"], timezone.utc).isoformat()
        sender = who(issue, f'a visitor to {issue.get("title") or issue["campsite"]}')
        self.episodes[uid] = forest, issue, dict(uuid=uid, valid_at=stamp, sender=sender, content=" ".join(deeds))
        for deed in deeds:
            self.links[deed].append(uid)

    def mentions(self, form):
        from kernel_runtime import ops_memory
        memory = ops_memory.StoreMemory(self, "chronicle")
        matches = asyncio.run(memory.run("mentions", {"entity": form}))
        return [self.episodes[m["uuid"]] for m in matches]

    async def rows(self, cypher, params):
        from kernel_runtime import ops_memory
        if params["g"] != "chronicle": return []
        if cypher == ops_memory.MENTIONS_CYPHER:
            ids = {uid for form in params["uuids"] for uid in self.links.get(form, ())}
            return sorted((self.episodes[u][2] for u in ids), key=lambda e: (e["valid_at"] or "", e["uuid"]))
        rows = []
        for uid in params["uuids"]:
            forest, issue, _ = self.episodes[uid]
            if cypher == ops_memory.SOURCE_CYPHER:
                rows.append(dict(uuid=uid, message=issue["id"], saga=forest, session=f"Forest {forest}"))
            elif cypher == ops_memory.ROLE_FILLER_CYPHER:
                # arg0 is who did it, as the kernel's speaker names them. arg2 is where.
                for role, label, name in (("arg0", "Person", self.episodes[uid][2]["sender"]), ("arg2", "Place", issue["campsite"])):
                    if [None, role] in params["pairs"]:
                        rows.append(dict(event=uid, uuid=f"{forest}:{role}:{name}", name=name, labels=[label]))
            else:
                raise ValueError("Unsupported chronicle query")
        return rows


def deeds(change):
    """What a turn did, as the who-questions name it."""
    return [deed for deed, done in (("kindling", change.laid), ("spark", change.sparked), ("log", change.fed),
                                    ("douse", change.doused), ("lichen", change.lichen),
                                    (f"lichen {change.lichen}", change.lichen)) if done]


def last_deed(world, campsite, deed):
    """Who last did this here in this forest, asked of the memory kernel: the latest episode mentioning the deed,
    and the person filling its first role. None if nobody has."""
    reader = ForestReader()
    for issue in world.current():
        if issue["campsite"] == campsite and issue.get("at") and (change := witnessed_change(issue)):
            if done := deeds(change):
                reader.add_deeds(0, issue, done)

    async def ask():
        from kernel_runtime import ops_memory
        memory = ops_memory.StoreMemory(reader, "chronicle")
        mentions = await memory.run("mentions", {"entity": deed})
        if not mentions: return None
        latest = await memory.run("order", {"set": mentions, "end": "latest"})
        doer, = await memory.run("role-filler", {"event": latest, "role": "arg0"})
        return dict(who=doer["name"], issue=reader.episodes[latest["uuid"]][1])

    return asyncio.run(ask())


async def milestones(memory, reader, mentions):
    """Keep the endpoints. Between them favor new lifetimes and readings, then new places."""
    dated = [m for m in mentions if m.get("valid_at")]
    if not dated:
        return []
    first = await memory.run("order", {"set": dated, "end": "first"})
    last = await memory.run("order", {"set": dated, "end": "latest"})
    keep = {first["uuid"], last["uuid"]}
    lifetimes, readings, places = set(), set(), set()
    candidates = []
    for index, m in enumerate(dated):
        uid = m["uuid"]
        forest, issue, _ = reader.episodes[uid]
        reading = tuple(p.get("revision") or p["form"] for p in [issue["phrase"], *issue.get("inside", [])])
        place = (forest, issue["campsite"])
        if forest not in lifetimes or reading not in readings or place not in places:
            candidates.append((forest in lifetimes, reading in readings, index))
            lifetimes.add(forest)
            readings.add(reading)
            places.add(place)
    for _, _, index in sorted(candidates):
        if len(keep) >= 6: break
        keep.add(dated[index]["uuid"])
    return [m for m in dated if m["uuid"] in keep]


async def recall(reader, form, through, editions, art):
    """Resolve evidence through the kernel, stopping at the chapter boundary before ranking."""
    from kernel_runtime import ops_memory
    memory = ops_memory.StoreMemory(reader, "chronicle")
    mentions = await memory.run("mentions", {"entity": form})
    mentions = [m for m in mentions if reader.episodes[m["uuid"]][0] <= through]
    if not mentions: return None
    places = await memory.run("role-filler", {"event": mentions, "role": "arg2"})
    total = await memory.run("count", {"set": places})
    moments = []
    for episode in await milestones(memory, reader, mentions):
        source, = await memory.run("source", {"item": episode})
        place, = await memory.run("role-filler", {"event": episode, "role": "arg2"})
        _, issue, _ = reader.episodes[episode["uuid"]]
        # Cite the whole recorded cast. A nested phrase alone cannot claim its effects.
        revision = issue["phrase"].get("revision")
        lesson = editions.get(revision)
        steps = issue.get("steps", [])
        change = Change.recorded(issue)
        # Only summarize a pure building ritual as a set of objects. Tending and
        # weather have effects beyond the objects present at the end of a turn.
        furnishings = steps and all(s["tool"] == "build" and s["thing"] in FURNISHINGS for s in steps)
        already = [s["thing"] for s in steps if s["thing"] in issue.get("before", [])] if furnishings else []
        moments.append(dict(issue=source["message"], forest=source["saga"],
                            agent=bool(issue.get("agent")), who=who(issue), place=place["name"], title=issue.get("title"), words=episode["content"],
                            taught=location(lesson) if lesson else None, sprig=art.get(revision),
                            meaning=describe(steps) if steps else None,
                            already=list(dict.fromkeys(already)),
                            added=change.added if furnishings else [],
                            nested=issue["phrase"]["form"] != form, change=passage(issue, change)))
    # Include an example even when the first and latest uses were both direct.
    woven = list(dict.fromkeys(m["content"] for m in mentions
                               if reader.episodes[m["uuid"]][1]["phrase"]["form"] != form))
    return dict(places=total, moments=moments, woven=woven[:3])


def _effect(issue):
    """A short, comparable account. Never quote the request or a refusal message."""
    if "stood" in issue:
        return issue["caught"] + " The forest fell."
    if issue["status"] == "refused":
        step = issue.get("blocked_step")
        return f"I stopped at step {step}. Nothing changed." if step else "I couldn’t carry it out."
    change = Change.recorded(issue)
    if not change:
        return "Nothing changed."
    if change.sparked and not (change.fed or change.doused or change.lichen or change.sky):
        return "A fire came to life."
    if all(s["tool"] == "build" and s["thing"] in FURNISHINGS for s in issue["steps"]):
        names = {"stones": "a ring of stones", "flowers": "flowers", "bunting": "bunting"}
        def objects(items):
            return " and ".join(names.get(item, "a " + item) for item in items)
        already = list(dict.fromkeys(s["thing"] for s in issue["steps"] if s["thing"] in issue["before"]))
        if change.added and len(change.added) + len(already) <= 3:
            start = f"I found {objects(already)} already there. " if already else ""
            added = objects(change.added)
            return start + added[0].upper() + added[1:] + " appeared."
    # Bound a long ritual to the last two observed changes.
    # The sky's answer happens once; it is no part of what the words do each time.
    lines = passage(dict(issue, agent=False, aurora=None), change).split(". ")
    return ". ".join(lines[-2:])


class _Memory(NamedTuple):
    meaning: str
    effect: str
    forest: int
    similarity: tuple
    turn: dict


def recollection(world, mine, form, words, steps):
    """Look up direct casts separately from the book's lasting changes."""
    reader = ForestReader()
    chapter = 1
    with world.lock:
        for turn in world.issues:
            settled = turn["status"] == "refused" or (turn["status"] == "merged" and "after" in turn)
            if (settled and turn.get("steps") and (turn.get("phrase") or {}).get("form") == form
                    and exact_use(turn, words)):
                reader.add(chapter, dict(turn), words)
            chapter += bool(turn.get("regrown"))

    # Compare the actual expanded actions, including any revised inner spell.
    today = describe(steps)
    here = set(mine["things"])
    heat = fire(mine)
    examples = []
    for forest, turn, _ in reader.mentions(form):
        scene = turn.get("scene", {})
        things = set(scene.get("things", turn.get("before", [])))
        similarity = (scene.get("terrain") == mine["terrain"], -len(here ^ things),
                      scene.get("fire") == heat, scene.get("logs") == logs(mine))
        examples.append(_Memory(describe(turn["steps"]), _effect(turn), forest, similarity, turn))
    if not examples:
        return "I have no memory of those words being spoken on their own."

    def relevance(example):
        return example.meaning == today, example.similarity, example.turn["id"]

    first = max(examples, key=relevance)
    others = [e for e in examples if e.meaning != first.meaning or e.effect != first.effect]
    selected = [first]
    if others:
        def contrast(example):
            return (example.meaning == first.meaning, example.effect != first.effect,
                    example.forest != first.forest, relevance(example))
        selected.append(max(others, key=contrast))

    lines = []
    for meaning, effect, forest, _, turn in sorted(selected, key=lambda e: e.turn["id"]):
        where = location(turn) + (" in an earlier forest" if forest < chapter else "")
        if meaning != today:
            lines.append(f"Back then {where}, the words meant {meaning}. {effect}")
        elif "stood" in turn:
            lines.append(f"Those were the last words {where}. {effect}")
        else:
            detail = effect if effect.startswith(("I ", "I’")) else effect[0].lower() + effect[1:]
            lines.append(f"{where[0].upper() + where[1:]}, {detail}")
    return " ".join(lines)


def provenance(world, form, history, dependencies, example):
    """Follow the live kernel expansion and the editions witnessed at execution time."""
    reader = ForestReader()
    with world.lock:
        issues = [dict(i) for i in world.issues]
    attempts = deque(maxlen=12)
    number = 1
    for issue in issues:
        outer = (issue.get("phrase") or {}).get("form")
        if (outer == form and issue.get("scene") and not issue.get("retired")
                and issue["status"] in ("merged", "refused") and issue.get("spoken")):
            attempts.append(dict(forest=number, issue=issue["id"], revision=issue["phrase"].get("revision"),
                                 words=issue["spoken"], scene=issue["scene"],
                                 outcome=issue.get("outcome", issue["status"]),
                                 step_changes=issue.get("step_changes"), blocked_step=issue.get("blocked_step")))
        if (outer and witnessed_change(issue)
                and (form == outer or any(p["form"] == form for p in issue.get("inside", [])))):
            public = example(outer, issue["said"])
            if exact_use(issue, public):
                reader.add(number, issue, public)
        if issue.get("regrown"):
            number += 1

    uses = []
    for chapter, i, _ in reader.mentions(form):
        uses.append(dict(forest=chapter, title=i.get("title") or i["campsite"], issue=i["id"],
                         nested=i["phrase"]["form"] != form, revision=next(
                             (p.get("revision") for p in [i["phrase"], *i.get("inside", [])] if p["form"] == form), None)))
    def edition(r):
        return dict(words=r["words"], forest=r["forest"], title=r.get("title") or r["campsite"],
                    meaning=r["meaning"], revision=r.get("revision"), parents=r.get("woven_from", []))
    rows = [edition(r) for r in history if r["form"] == form]
    current = {r["form"]:r for r in history}
    parts = [edition(current[f]) for f in dict.fromkeys(dependencies) if f in current]
    return dict(editions=rows, dependencies=parts, uses=uses, attempts=list(attempts))
