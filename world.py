"""Campsite rules and journaled storage for one forest."""
import copy, hashlib, json, math, os, re, threading, time, unicodedata
from pathlib import Path
from contextlib import contextmanager

# name and what you see
TERRAIN = {
    "pines": ("pine campsite", "The old trees are still."),
    "birch": ("birch campsite", "Pale birches lean in to listen."),
    "meadow": ("meadow", "The stars come low over the meadow."),
    "river": ("river campsite", "The river runs cold and loud."),
    "barn": ("old barn", "Moonlight slips through the boards."),
    "ridge": ("ridge", "Bare rock. The whole forest below us."),
}
ORDER = list(TERRAIN)
FURTHER = ["far", "little", "high", "low", "quiet"]  # each new stretch of forest names its campsites with the next of these
COLUMNS = 2
# Fire is the only thing anyone makes here. Its pit stays when it goes out.
BUILT = {"fire pit"}


def unsettled(n):
    """The forest's nth campsite, before anyone settles it. Six terrains make a stretch; the forest never ends."""
    terrain, stretch, words = ORDER[n % len(ORDER)], n // len(ORDER), []
    while stretch: stretch, word = divmod(stretch - 1, len(FURTHER)); words.append(FURTHER[word])
    return {"name": " ".join([*words, TERRAIN[terrain][0]]), "terrain": terrain, "at": [n // COLUMNS, n % COLUMNS],
            "things": []}


# A fire burns until someone puts it out. A day after anyone lit or touched it, it reaches the trees.
# For the last hours of that day it is wild, and shows where it is going.
WILD_SECONDS = 18 * 3600
LOOSE_SECONDS = 24 * 3600
# The spirit's own magic, its colours and the sky, wakes only where a fire is burning.
FIRELIGHT = "It’s too dark here for colors to show. A fire would help."
ESCAPED = "A fire was left burning {}. Nobody put it out, and the forest burned."
FIRE_TEXT = {"burning": "The fire burns steadily.", "wild": "The flames are leaping high."}


def looked_after(campsite):
    """When someone last lit this fire or touched it. None where no fire is burning."""
    if "kindled" not in campsite or "out" in campsite: return None
    return max(campsite["kindled"], campsite.get("tended", 0))


def fire(campsite, now=None):
    """The clock runs while everyone is away. No background updates or per-player timers."""
    since = looked_after(campsite)
    # A fire is lit, or it is out. It makes no difference whether one ever burned here.
    if since is None: return None
    now = time.time() if now is None else now
    age = now - since
    if age >= LOOSE_SECONDS: return None
    return "burning" if age < WILD_SECONDS else "wild"


def danger(campsite, now=None):
    """How near a neglected fire is to escaping, from 0 as it turns wild to 1 as it reaches the trees. None while safe."""
    now = time.time() if now is None else now
    if fire(campsite, now) != "wild": return None
    return (now - looked_after(campsite) - WILD_SECONDS) / (LOOSE_SECONDS - WILD_SECONDS)


def lit(campsite, now=None): return fire(campsite, now) is not None


def aurora(campsite, now=None):
    """The colour of the sky's answer over this campsite, while it lasts."""
    sky = campsite.get("northern")
    now = time.time() if now is None else now
    return sky["color"] if sky and now < sky["until"] else None


# The sky answers a spell the first time it is spoken at a third campsite: an aurora in its colour over all three,
# for an hour. Nobody can call it. It is the forest's own secret.
AURORA_SECONDS = 3600
AURORA = "An aurora ripples overhead."
# The lichen takes any colour with a name. The browser paints from the same table.
LICHEN = json.loads(Path(__file__).with_name("colours.json").read_text())
# The keys every turn keeps of a campsite, before and after.
# "kindled" is when the fire was sparked, "tended" when it was last touched, and "out" when it was put out.
MUTABLE = ("kindled", "tended", "out", "lichen")


def snapshot(campsite): return {k: campsite[k] for k in MUTABLE if k in campsite}


class Change:
    """Net effects of a turn. Object order, metadata and implicit defaults carry no credit."""

    def __init__(self, before, after):
        old_color, color = before.get("lichen", "green"), after.get("lichen", "green")
        self.lichen = color if color != old_color else None
        self.sparked = "kindled" in after and (
            after["kindled"] != before.get("kindled") or ("out" in before and "out" not in after))
        self.doused = "out" in after and after["out"] != before.get("out")

    @classmethod
    def recorded(cls, issue):
        return cls(dict(issue.get("hearth_before", {}), things=issue.get("before", [])),
                   dict(issue.get("hearth_after", {}), things=issue.get("after", [])))

    def __bool__(self):
        return any((self.lichen, self.sparked, self.doused))


class CannotTend(Exception):
    """A missing flame leaves the whole draft untouched."""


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
        # A fire that is out stays out. Its pit stays.
        if lit(campsite, now): campsite["out"] = now
        return True
    if tool == "spark":
        # A fire already burning is only looked after by hand.
        if lit(campsite, now): return True
        if "fire pit" not in things: things.append("fire pit")
        # A fresh spark never inherits the last fire's end, or the care it was given.
        campsite.pop("out", None)
        campsite.pop("tended", None)
        campsite["kindled"] = now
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


def valid_title(text, kind="name"):
    title = place_name(text)
    if not 1 <= len(title) <= BOARD_LIMIT or not any(c.isalnum() for c in title):
        raise ValueError(f"Choose a {kind} with a letter or number, up to {BOARD_LIMIT} characters.")
    if any(unicodedata.category(c)[0] == "C" or c in "<>" for c in title):
        raise ValueError(f"Try a {kind} without hidden characters or angle brackets.")
    return title


# Anyone can go by any name. None of them may pass for the spirit, the forest or an agent.
POSING = re.compile(r"\b(?:spirit|lichen|forest|agent|bonfires|someone|visitor)s?\b", re.I)


def visitor_name(text):
    """A name a visitor goes by. Everyone sees it, and it proves nothing."""
    name = valid_title(text, "visitor name")
    if POSING.search(name):
        raise ValueError("That visitor name belongs to the forest. Choose another.")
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


def check(old, new):
    """Validate the draft and preserve the identity of the campsite."""
    if not isinstance(new, dict): return ["invalid campsite"]
    problems = [f"{k} changed" for k in sorted(set(new) | set(old)) if k not in ("things", *MUTABLE) and (k not in new or k not in old or new[k] != old[k])
]
    if "lichen" in new and new["lichen"] not in LICHEN: problems.append("invalid lichen color")
    things = new.get("things")
    if not isinstance(things, list): return problems + ["things is not a list"]
    for key in ("kindled", "tended", "out"):
        if key in new and ("fire pit" not in things or type(new[key]) not in (float, int) or not math.isfinite(new[key])):
            problems.append(f"invalid {key} time")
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
EPOCH = "2026-12-31"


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


class World:
    def __init__(self, root: Path):
        self.root, self.lock = root, threading.RLock()
        (root / "campsites").mkdir(parents=True, exist_ok=True)
        self.journal = root / "pending.json"
        self._writes = None
        self.failed = False
        if self.journal.exists():
            self._finish(json.loads(self.journal.read_text()))
        self._map = None
        history = root / "lessons.json"
        self.lessons = json.loads(history.read_text()) if history.exists() else []
        self.held = {c["name"]: c for c in (json.loads(p.read_text()) for p in (root / "campsites").glob("*.json"))}  # the files, in memory
        self.issues = json.loads((root / "issues.json").read_text()) if (root / "issues.json").exists() else []

        # No worker survives a restart. Never replay actions.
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
            path = self.root / name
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
        """Account for fires nobody looked after. The first to get loose ends the forest."""
        now = time.time() if now is None else now
        with self.lock:
            left = [c for c in self.held.values() if looked_after(c) is not None and not lit(c, now)]
            if self.failed or not left or self.over(): return
            first = min(left, key=looked_after)
            self._lose(first, looked_after(first) + LOOSE_SECONDS, list(self.held.values()))

    def _lose(self, origin, at, every):
        """The forest's last entry is nobody's turn: the fire that was left."""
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
            return sorted(copy.deepcopy(list(self.held.values())), key=lambda c: c["at"])

    def of(self, ref):
        return next((c for c in self.campsites() if c["ref"] == ref), None)

    def find(self, title):
        wanted = place_name(title).casefold()
        return next((c for c in self.campsites() if c["title"].casefold() == wanted), None)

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

    def touch(self, ref):
        """Bring a burning fire back under control, for another day. Nobody's turn: it is told nowhere and earns nothing."""
        with self.batch():
            here = self.of(ref)
            if not here or self.over() or not lit(here): return False
            here["tended"] = time.time()
            self.keep(here)
            return True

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
