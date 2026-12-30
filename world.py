"""Campsite rules and journaled storage for one forest."""
import copy, hashlib, json, math, os, re, threading, time, unicodedata
from pathlib import Path
from contextlib import contextmanager

# name and what you see
TERRAIN = {
    "pines": ("pine campsite", "The old pines are still."),
    "birch": ("birch campsite", "Pale birches lean in to listen."),
    "meadow": ("meadow", "The stars come low over the meadow."),
    "river": ("river campsite", "The river runs cold and loud."),
    "barn": ("old barn", "Moonlight slips through the boards."),
    "ridge": ("ridge", "Bare rock. The whole forest below us."),
}
# Things older forests had that this one does not. Saved campsites and turns are read without them.
RETIRED = {"brush", "branches", "hay", "stones", "tent", "rug", "hammock", "bunting", "bench", "lantern", "kettle", "flowers",
           "log pile", "sign"}
def current(things): return [t for t in things if t not in RETIRED]
ORDER = list(TERRAIN)
FURTHER = ["far", "little", "high", "low", "quiet"]  # each new stretch of forest names its campsites with the next of these
COLUMNS = 2
# Fire is the only thing anyone makes here. Its pit stays when it goes cold.
BUILT = {"fire pit"}
# What goes on a fire. Kindling never runs out; logs do.
FUEL = {"kindling", "log"}


def unsettled(n):
    """The forest's nth campsite, before anyone settles it. Six terrains make a stretch; the forest never ends."""
    terrain, stretch, words = ORDER[n % len(ORDER)], n // len(ORDER), []
    while stretch: stretch, word = divmod(stretch - 1, len(FURTHER)); words.append(FURTHER[word])
    return {"name": " ".join([*words, TERRAIN[terrain][0]]), "terrain": terrain, "at": [n // COLUMNS, n % COLUMNS],
            "things": []}


PILE = 3
# A campfire's life, as it really burns: a new fire is small while the kindling catches,
# a log is hottest in its first half hour, burns down, then only coals remain.
KINDLING_SECONDS = 300
BURNING_SECONDS = 1800
EMBERS_SECONDS = 2700
COLD_SECONDS = 3600  # a fire nobody feeds escapes into the trees this long after its last log
WOOD_SECONDS = 7200  # dry wood falls near each campsite this often, a log at a time, up to a pile
# The spirit's own magic, its colours and the sky, wakes only where a fire is burning.
FIRELIGHT = "Not without firelight."
ESCAPED = "A fire was left burning {}. Nobody put it out, and the forest burned."
FIRE_TEXT = {"kindling": "The kindling is catching.", "blazing": "Flames leap above the logs.", "burning": "The fire burns steadily.",
             "embers": "Only glowing embers remain.", "cold": "The ashes are cold."}
LAID = "Kindling waits in the pit."


def fire(campsite, now=None):
    """The clock runs while everyone is away. No background updates or per-player timers."""
    kindled, fed, out = campsite.get("kindled"), campsite.get("fed"), campsite.get("out")
    # Kindling that has never caught is no fire, and leaves no ashes.
    if "fire pit" not in campsite["things"] or kindled is None and fed is None: return None
    now = time.time() if now is None else now
    sparked = kindled is not None and (out is None or kindled > out)
    if fed is not None and (out is None or fed > out) and (kindled is None or fed >= kindled):
        # A log is burning: hottest in its first half hour, then down to coals.
        age = now - fed
        if age >= COLD_SECONDS: return "cold"
        if sparked and now - kindled < KINDLING_SECONDS: return "kindling"
        if age < BURNING_SECONDS: return "blazing"
        if age < EMBERS_SECONDS: return "burning"
        return "embers"
    # Kindling with no log on it catches, then burns away to nothing.
    return "kindling" if sparked and now - kindled < KINDLING_SECONDS else "cold"


LIT = ("kindling", "blazing", "burning", "embers")


def danger(campsite, now=None):
    """How near an unfed fire is to escaping, from 0 as its embers start to 1 as it reaches the trees. None while safe."""
    if not campsite.get("live") or fire(campsite, now) != "embers": return None
    now = time.time() if now is None else now
    return min(1.0, max(0.0, (now - campsite["fed"] - EMBERS_SECONDS) / (COLD_SECONDS - EMBERS_SECONDS)))


def lit(campsite, now=None): return fire(campsite, now) in LIT


def aurora(campsite, now=None):
    """The colour of the sky's answer over this campsite, while it lasts."""
    sky = campsite.get("northern")
    now = time.time() if now is None else now
    return sky["color"] if sky and now < sky["until"] else None


def logs(campsite, now=None):
    """Dry wood lying near the campsite. It falls slower than a fire burns."""
    now = time.time() if now is None else now
    if "gathered" not in campsite: return PILE
    return min(PILE, int((now - campsite["gathered"]) // WOOD_SECONDS))


def take_log(campsite, now):
    """Making or feeding a fire burns a log from the wood lying around."""
    wood = logs(campsite, now)
    if not wood: raise CannotTend("There's no dry wood left near here. More will fall in time.")
    campsite["gathered"] = now - (wood - 1) * WOOD_SECONDS


# The sky answers a spell the first time it is spoken at a third campsite: an aurora in its colour over all three,
# for as long as a fire burns. Nobody can call it. It is the forest's own secret.
AURORA_SECONDS = 3600
AURORA = "An aurora ripples overhead."
# Older forests had mist, and an aurora anyone could call or clear. Their turns are still told as they happened.
PAST_SKY = ("mist", "aurora")
# The lichen takes any colour with a name. The browser paints from the same table.
LICHEN = json.loads(Path(__file__).with_name("colours.json").read_text())
# Keep the existing issue snapshot keys for undo across saved games.
# "live" marks a fire with a log on it whose end nobody has yet accounted for. Kindling alone burns out harmlessly.
# "gathered" dates the wood last taken from around the campsite.
# "laid" is kindling waiting for a spark; "kindled" when it was sparked; "out" when a fire was last put out.
MUTABLE = ("fed", "kindled", "live", "gathered", "tended", "laid", "out", "lichen")

def snapshot(campsite): return {k: campsite[k] for k in MUTABLE if k in campsite}


class Change:
    """Net effects of a turn. Object order, metadata and implicit defaults carry no credit."""

    def __init__(self, before, after):
        old, new = before["things"], after["things"]
        self.removed = [item for item in old if item not in new]
        self.added = [item for item in new if item not in old]
        self.sky = {key: bool(after.get(key)) for key in PAST_SKY
                    if bool(before.get(key)) != bool(after.get(key))}
        old_color, color = before.get("lichen", "green"), after.get("lichen", "green")
        self.lichen = color if color != old_color else None
        self.fed = after.get("tended", 0) > before.get("tended", 0)
        self.sparked = "kindled" in after and (
            after["kindled"] != before.get("kindled") or ("out" in before and "out" not in after))
        kept = "fire pit" in old and "fire pit" in new
        prior = before.get("fed", before.get("since"))
        # Early saves recorded a relight by advancing fed, without a kindled time.
        self.rekindled = kept and (self.sparked or (
            not self.fed and "fed" in after and (prior is None or after["fed"] > prior)))
        # Kindling went in during this turn, whether it waits or was sparked at once.
        self.laid = not before.get("laid") and (bool(after.get("laid")) or self.sparked)
        if "out" in after or "out" in before:
            self.doused = "out" in after and after["out"] != before.get("out")
        else:
            # Older forests put a fire out by moving its last log back in time.
            self.doused = kept and not self.fed and "fed" in after and prior is not None and after["fed"] < prior

    @classmethod
    def recorded(cls, issue):
        return cls(dict(issue.get("hearth_before", {}), things=issue.get("before", [])),
                   dict(issue.get("hearth_after", {}), things=issue.get("after", [])))

    def __bool__(self):
        return any((self.removed, self.added, self.sky, self.lichen, self.fed, self.laid, self.sparked, self.rekindled, self.doused))


class CannotTend(Exception):
    """A missing log or flame leaves the whole draft untouched."""


def tend(campsite, step, now):
    """Apply a spirit, sky or hearth action. Return False for a step this forest does not know."""
    things = campsite["things"]
    tool, item = step["tool"], step["thing"]
    if tool == "tint":
        if item not in LICHEN: raise ValueError("Unknown lichen color")
        if not lit(campsite, now): raise CannotTend(FIRELIGHT)
        if item == "green": campsite.pop("lichen", None)
        else: campsite["lichen"] = item
        return True
    if tool == "douse":
        if item != "fire": raise CannotTend("I can only put out a fire.")
        # A cold or missing fire is already out. Its pit and the wood stay.
        if lit(campsite, now):
            campsite["out"] = now
            campsite.pop("live", None)
        return True
    if tool == "spark":
        # Spark costs nothing, but it needs kindling to catch. A fire already burning has caught.
        if lit(campsite, now): return True
        if not campsite.pop("laid", None): raise CannotTend("Nothing here to catch.")
        # Multiple steps can share a clock tick. A fresh spark never inherits
        # the previous log or a douse earlier in the same request.
        campsite.pop("out", None)
        campsite.pop("fed", None)
        campsite["kindled"] = now
        return True
    if tool == "add":
        # One name per thing: "logs" is a log.
        item = item if item in FUEL else item.removesuffix("s")
        if item not in FUEL: raise CannotTend("Only kindling or a log will go on a fire.")
        if item == "kindling":
            # Kindling never runs out. It waits in the pit until a spark, and a burning fire needs none.
            if not lit(campsite, now): campsite["laid"] = True
            if "fire pit" not in things: things.append("fire pit")
            return True
        # A log catches only on a fire already sparked. Each one is taken from the wood lying around.
        if not lit(campsite, now): raise CannotTend("A log needs a fire to catch.")
        take_log(campsite, now)
        campsite.update(fed=now, live=True, tended=campsite.get("tended", 0) + 1)
        return True
    return False

def look(campsite):
    """What you see there: the place, then its sky."""
    lines = [TERRAIN[campsite["terrain"]][1], *([AURORA] if aurora(campsite) else [])]
    if "lichen" in campsite: lines.append(f'The spirit glows {campsite["lichen"]}.')
    return " ".join(lines)


def filename(name): return f"{name.replace(' ', '-')}.json"


def location(record):
    """Describe a place using the title it had when the event happened."""
    return f'at {record["title"]}' if record.get("title") else f'in the {record["campsite"]}'


def place_name(text):
    return unicodedata.normalize("NFC", " ".join(text.split()))


BOARD_LIMIT = 28


SPOT_REACH, SPOT_WIDTH = 185, 180  # how far from the first spark a camp can be made, and to either side, in the map's units


def valid_spot(spot):
    """Where on the map a visitor chose to make camp, as an offset from the first spark, or None."""
    if (isinstance(spot, list) and len(spot) == 2 and all(type(n) in (int, float) and math.isfinite(n) for n in spot)
            and math.hypot(*spot) <= SPOT_REACH and abs(spot[0]) <= SPOT_WIDTH):
        return [round(n) for n in spot]
    return None


def valid_title(text):
    title = place_name(text)
    if not 1 <= len(title) <= BOARD_LIMIT or not any(c.isalnum() for c in title):
        raise ValueError(f"Choose a name with a letter or number, up to {BOARD_LIMIT} characters.")
    if any(unicodedata.category(c)[0] == "C" or c in "<>" for c in title):
        raise ValueError("Try a name without hidden characters or angle brackets.")
    return title


# Anyone can go by any name. None of them may pass for the spirit, the forest or an agent.
POSING = re.compile(r"\b(?:spirit|lichen|forest|agent|bonfires|someone|visitor)s?\b", re.I)


def visitor_name(text):
    """A name a visitor goes by. Everyone sees it, and it proves nothing."""
    name = valid_title(text)
    if POSING.search(name):
        raise ValueError("That name belongs to the forest. Choose another.")
    return name


def map_mark(c):
    """Remember this name at this settlement. A namesake in a new forest is another place."""
    identity = [c["name"], c.get("since"), c["ref"].casefold()]
    if "generation" in c: identity.append(c["generation"])
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:24]


def light(mark):
    """What a fire, or the fireflies over one, shows to someone who does not know its name: a way there, and nothing else.
    It is made from the campsite's mark and cannot be turned back into one, so it opens no poll and names no place."""
    return hashlib.sha256(("light:" + mark).encode()).hexdigest()[:24]


def names(c):
    return (c["title"], *c.get("aliases", ()))


def check(old, new):
    """Validate the draft and preserve the identity of the campsite."""
    if not isinstance(new, dict): return ["invalid campsite"]
    problems = [f"{k} changed" for k in sorted(set(new) | set(old)) if k not in ("things", *MUTABLE) and (k not in new or k not in old or new[k] != old[k])
]
    if "lichen" in new and new["lichen"] not in LICHEN: problems.append("invalid lichen color")
    things = new.get("things")
    if not isinstance(things, list): return problems + ["things is not a list"]
    if "tended" in new and (type(new["tended"]) is not int or new["tended"] < 0):
        problems.append("invalid tended count")
    if "live" in new and (new["live"] is not True or "fire pit" not in things):
        problems.append("invalid fire")
    if "gathered" in new and (type(new["gathered"]) not in (float, int) or not math.isfinite(new["gathered"])):
        problems.append("invalid wood time")
    for key in ("kindled", "out"):
        if key in new and ("fire pit" not in things or type(new[key]) not in (float, int) or not math.isfinite(new[key])):
            problems.append(f"invalid {key} time")
    if "laid" in new and (new["laid"] is not True or "fire pit" not in things):
        problems.append("invalid kindling")
    if "fed" in new and ("fire pit" not in things or type(new["fed"]) not in (float, int) or not math.isfinite(new["fed"])):
        problems.append("invalid fire time")
    return problems + [f"unknown thing {t!r}" for t in things if not isinstance(t, str) or t not in BUILT]


def claim_save(root):
    """One writer, whether serving visitors or performing offline maintenance."""
    import fcntl
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        raise RuntimeError("Cannot lock the save. Stop the server and other writers first.") from None
    return fd


# Raising this date starts every save as an empty forest the next time its server starts.
EPOCH = "2026-12-22"


def fresh_start(root, epoch=EPOCH, along=()):
    """Archive a save from an earlier epoch, with anything kept beside it, so the forest begins empty.

    Only a server calls this, before it opens its save. An older epoch is never restored by a rollback.
    """
    root.mkdir(parents=True, exist_ok=True)
    marker = root / "epoch"
    if marker.exists() and marker.read_text().strip() >= epoch: return None
    lock = claim_save(root)  # A server still writing here refuses this.
    try:
        archive = None
        if any(p.name != "epoch" for p in root.iterdir()) or any(p.exists() for p in along):
            archive = root.parent / "backups" / f"before-{epoch}-{int(time.time())}"
            archive.mkdir(parents=True)
            os.rename(root, archive / root.name)
            for path in along:
                if path.exists(): os.rename(path, archive / path.name)
    finally:
        os.close(lock)
    root.mkdir(parents=True, exist_ok=True)
    marker.write_text(epoch)
    return archive


# Saves from before campsites kept them in clearings/ and named each turn's and lesson's place "clearing".
LEGACY = "clearings"


def moved(name):
    return "campsites/" + name.removeprefix(LEGACY + "/") if name.startswith(LEGACY + "/") else name


def renamed(row):
    if "clearing" in row: row["campsite"] = row.pop("clearing")
    return row


class World:
    def __init__(self, root: Path):
        self.root, self.lock = root, threading.RLock()
        if (root / LEGACY).is_dir() and not (root / "campsites").exists():
            os.rename(root / LEGACY, root / "campsites")
        (root / "campsites").mkdir(parents=True, exist_ok=True)
        self.journal = root / "pending.json"
        self._writes = None
        self.failed = False
        if self.journal.exists():
            self._finish(json.loads(self.journal.read_text()))
        self._map = None
        history = root / "lessons.json"
        self.lessons = [renamed(r) for r in json.loads(history.read_text())] if history.exists() else []
        self.held = {c["name"]: c for c in (json.loads(p.read_text()) for p in (root / "campsites").glob("*.json"))}  # the files, in memory
        for c in self.held.values():
            c["things"] = current(c["things"])
            for retired in ("delivery", "loose", "scorched", "quenched", "logs", "sign", *PAST_SKY): c.pop(retired, None)
        self.issues = [renamed(i) for i in json.loads((root / "issues.json").read_text())] if (root / "issues.json").exists() else []

        # No worker survives a restart. Never replay actions (including legacy
        # saves whose campsite may already have changed before a crash).
        interrupted = [i for i in self.issues if i.get("status") in ("open", "building")]
        for issue in interrupted:
            issue.update(status="refused", interrupted=True,
                         line="I lost my place. Check the campsite before asking again.")
        if interrupted: self.save()

    @staticmethod
    def _replace(path, value):
        new = path.with_suffix(".new")
        with new.open("w") as stream:
            stream.write(json.dumps(value, separators=(",", ":")))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(new, path)

    def _finish(self, writes):
        """Idempotent installation of complete files. A null entry removes a regrown campsite."""
        for name, value in writes.items():
            path = self.root / moved(name)
            if path.parent != self.root and path.parent != self.root / "campsites":
                raise ValueError("Unknown save location")
            if value is None:
                path.unlink(missing_ok=True)
            else:
                self._replace(path, value)
        self.journal.unlink()

    @contextmanager
    def batch(self):
        """Serialize local changes. Persist the full decision before installing any of it."""
        with self.lock:
            if self.failed: raise RuntimeError("Save interrupted. Restart before continuing.")
            if self._writes is not None:
                yield
                return
            self._writes = {}
            try:
                yield
                if self._writes:
                    self._replace(self.journal, self._writes)
                    self._finish(self._writes)
            except BaseException:
                # In-memory state may be ahead of disk. Keep the journal intact.
                self.failed = True
                raise
            finally:
                self._writes = None

    def put(self, path, value):
        with self.lock:
            if self.failed: raise RuntimeError("Save interrupted. Restart before continuing.")
            if self._writes is None:
                self._replace(path, value)
            else:
                self._writes[str(path.relative_to(self.root))] = value

    def keep(self, *campsites):
        with self.lock:
            self._map = None
            for c in campsites: self.put(self.root / "campsites" / filename(c["name"]), c); self.held[c["name"]] = copy.deepcopy(c)

    def settle(self, now=None):
        """Account for fires that burned out. The first one left to burn out ends the forest."""
        now = time.time() if now is None else now
        with self.lock:
            left = [c for c in self.held.values() if c.get("live") and not lit(c, now)]
            if self.failed or not left or self.over(): return
            out = lambda c: c.get("fed", c.get("since", now)) + COLD_SECONDS
            first = min(left, key=out)
            self._lose(first, out(first), list(self.held.values()))

    def _lose(self, origin, at, every):
        """The forest's last entry is nobody's turn: the fire that was left."""
        if not origin.get("title") or not origin.get("ref"):
            # Legacy camps have a public identity only on their map copies.
            origin = next(c for c in self._public_places() if c["name"] == origin["name"])
        hearth = snapshot(origin)
        self.add_issue({"place": origin["ref"], "mark": map_mark(origin), "source": "neglect", "agent": False,
                        "campsite": origin["name"], "title": origin.get("title"), "said": None, "spoken": None, "steps": [],
                        "status": "merged", "phrase": None, "inside": [], "alongside": [], "used": [], "at": at,
                        "before": origin["things"], "after": origin["things"], "hearth_before": hearth, "hearth_after": hearth,
                        "caught": ESCAPED.format(location(origin)), "stood": at - min(c.get("since", at) for c in every),
                        "places": len(every), "fires": sum(lit(c, at) for c in every)})

    def map_places(self):
        """Shared read-only geography. Polls copy just the places they display."""
        with self.lock:
            self.settle()
            if self._map is None:
                self._map = self.campsites()
                for c in self._map:
                    c["mark"] = map_mark(c)
            return self._map

    def campsites(self):
        with self.lock:
            self.settle()
            return self._public_places()

    def _public_places(self):
        """Build map copies under the world lock, including during settlement."""
        places = sorted(copy.deepcopy(list(self.held.values())), key=lambda c: c["at"])
        # Read old forests without rewriting saves or publishing former account names.
        taken = {n.casefold() for c in places if c.get("title") for n in names(c)}
        for c in places:
            c.pop("owner", None)
            c.pop("agent", None)
            if not c.get("title"):
                title = c["name"].title()[:BOARD_LIMIT]
                number = 1
                while title.casefold() in taken:
                    number += 1
                    suffix = f" {number}"
                    title = c["name"].title()[:BOARD_LIMIT-len(suffix)] + suffix
                c["title"] = title
                taken.add(title.casefold())
            c.setdefault("ref", c["title"])
        return places

    def of(self, ref):
        return next((c for c in self.campsites() if c["ref"] == ref), None)

    def find(self, title):
        wanted = place_name(title).casefold()
        return next((c for c in self.campsites() if any(n.casefold() == wanted for n in names(c))), None)

    def named(self, name): return next(c for c in self.campsites() if c["name"] == name)

    def free(self):
        """The unsettled campsites of the newest stretch, or of the next one when that is full."""
        with self.lock: n = len(self.held)
        end = (n // len(ORDER) + 1) * len(ORDER)
        return [unsettled(i) for i in range(n, end)]

    def join(self, title, spot=None):
        """Open a shared place by name, made where the visitor chose if they chose. Concurrent creation converges on one campsite."""
        title = valid_title(title)
        with self.batch():
            existing = self.find(title)
            if existing: return existing
            campsite = {**self.free()[0], "ref": title, "title": title, "since": time.time(),
                        "generation": sum(bool(i.get("regrown")) for i in self.issues)}
            if spot := valid_spot(spot): campsite["spot"] = spot
            self.keep(campsite)
            return campsite

    def name_campsite(self, ref, text):
        """A new name keeps earlier paths open and leaves past events intact."""
        title = valid_title(text)
        with self.lock:
            here = self.of(ref)
            if not here or self.over(): raise ValueError("Find a campsite first.")
            if here["title"] == title: return title
            other = self.find(title)
            if other and other["ref"] != ref:
                raise ValueError("That name leads to another campsite. Try another name.")
            with self.batch():
                here["aliases"] = [n for n in names(here) if n.casefold() != title.casefold()]
                here["title"] = title
                # A legacy file may still have old metadata. Only add the public place fields.
                self.keep({**self.held[here["name"]], **here})
            return title

    def current(self):
        """This forest's issues: those since the last one was lost and another begun."""
        with self.lock:
            for index in range(len(self.issues) - 1, -1, -1):
                if self.issues[index].get("regrown"):
                    return self.issues[index + 1:]
            return self.issues.copy()

    def over(self):
        """The issue whose fire took the whole forest, until another is begun."""
        return next((i for i in self.current() if i.get("stood") is not None), None)

    def regrow(self):
        """Another forest in place of the lost one: nobody has settled it."""
        with self.batch():
            self._map = None
            names = list(self.held); self.update(self.issues[-1], regrown=True); self.held.clear()
            for n in names: self.put(self.root / "campsites" / filename(n), None)

    def add_issue(self, issue):
        with self.lock:
            issue["id"] = len(self.issues) + 1
            # Never expose a pending action that could not be queued durably.
            self.put(self.root / "issues.json", [*self.issues, issue])
            self.issues.append(issue)
            return issue

    def update(self, issue, **fields):
        with self.batch():
            issue.update(fields)
            self.save()

    def save(self): self.put(self.root / "issues.json", self.issues)

    def build(self, issue, apply, finish=None):
        """Resolve one isolated draft. Install it only if its starting state still holds."""
        name = issue["campsite"]
        with self.lock:
            self.settle()
            if self.over(): return ["the forest is gone"]
            before = copy.deepcopy(self.held[name])
            # Both open and building become interrupted on restart.
            issue["status"] = "building"
        built = apply(issue, copy.deepcopy(before))
        problems = check(before, built)
        if problems: return problems
        with self.batch():
            # Another campsite's fire can expire while this draft is running.
            self.settle()
            if self.over(): return ["the forest is gone"]
            if self.held.get(name) != before:
                return ["the campsite changed during the build"]
            if built != before:
                self.keep(built)
            issue.update(status="merged", before=before["things"], after=built["things"],
                         hearth_before=snapshot(before), hearth_after=snapshot(built))
            if finish: finish(issue, before, built)
            self.save()
        return []

    @staticmethod
    def undo_expired(issue):
        """Undo may never restore a live fire whose original deadline passed."""
        old = issue.get("hearth_before", {})
        return bool(old.get("live") and not lit(dict(old, things=issue["before"])))

    def undo(self, issue):
        """Put the issue's campsite back as it was before the build, unless something has changed it since."""
        with self.batch():
            here = self.named(issue["campsite"])
            if self.over() or self.undo_expired(issue): return False
            old, new = issue.get("hearth_before", {}), issue.get("hearth_after", {})
            if here["things"] != current(issue["after"]) or snapshot(here) != snapshot(new):
                return False
            if Change.recorded(issue):
                for k in MUTABLE: here.pop(k, None)
                here.update(snapshot(old), things=current(issue["before"]))
                self.keep(here)
            # A cast taken back was never spoken there, so the sky's answer to it is withdrawn too.
            if sky := issue.pop("aurora", None):
                for name in sky["at"]:
                    if (place := self.held.get(name)) and place.pop("northern", None): self.keep(place)
            self.update(issue, status="undone", line="That change was taken back.")
            return True
