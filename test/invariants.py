"""Generated forests. Run with python3 test/invariants.py after installing requirements-dev.txt.

Hypothesis writes whole afternoons of joining, building, tending,
crashing and reopening, and checks what must hold after every step. Each forest
lives in its own temporary directory. Add --kernel in the game image to include
lessons with the real spirit.
"""
import copy
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from hypothesis import settings, strategies as st
from hypothesis.stateful import Bundle, RuleBasedStateMachine, invariant, precondition, rule

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import actions
import world
from world import BUILT, CannotTend, FIRE_TEXT, LICHEN, LOOSE_SECONDS, World

TITLES = st.sampled_from(["Ana", "Bo", "Cy", "Dee", "Eli", "Fen", "Straße", "Moon Bend"])
STEP = st.one_of(
    # Older forests built and cleared things, the aurora among them. No step does now.
    st.tuples(st.sampled_from(["build", "clear"]), st.sampled_from(sorted({*BUILT, "aurora"}))),
    st.tuples(st.just("spark"), st.just("fire")),
    st.tuples(st.just("douse"), st.just("fire")),
    st.tuples(st.just("tint"), st.sampled_from(sorted(LICHEN))),
).map(lambda step: {"tool": step[0], "thing": step[1]})
STEPS = st.lists(STEP, min_size=1, max_size=4)
CRASH = st.sampled_from(["before the journal", "after the journal", "between files"])


def physical(campsite):
    """What a visitor would find there: the things, and the hearth and sky."""
    return campsite["things"], world.snapshot(campsite)


class Forest(RuleBasedStateMachine):
    """The save, driven the way the worker drives it: queue a turn, build its draft, install it."""
    places = Bundle("places")

    def __init__(self):
        super().__init__()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.now = 1_000_000.0
        clock = patch.object(world, "time", types.SimpleNamespace(time=lambda: self.now))
        clock.start()
        self.stop = clock.stop
        assert actions.time is not world.time
        self.actions = patch.object(actions, "time", world.time)
        self.actions.start()
        self.world = World(self.root)
        # The model: who is where.
        self.identity = {}    # title, casefolded -> the place's permanent name

    def teardown(self):
        self.actions.stop()
        self.stop()
        self.tmp.cleanup()

    # Reading

    def held(self, name): return copy.deepcopy(self.world.held[name])
    def others(self, name): return {n: copy.deepcopy(c) for n, c in self.world.held.items() if n != name}
    def over(self): return self.world.over() is not None
    def settled(self): return not self.world.failed and not self.over()

    def expect(self, name, steps):
        """Whether a plan leaves the fire lit, and the lichen's color. None when it asks for something nobody can do."""
        here = self.held(name)
        burning, color = world.lit(here, self.now), here.get("lichen", "green")
        for step in steps:
            tool, thing = step["tool"], step["thing"]
            if tool in ("build", "clear"): return None
            if tool == "douse": burning = False
            elif tool == "spark": burning = True
            elif not burning: return None  # Colors need firelight.
            else: color = thing
        return burning, color

    def left(self, name):
        here = self.held(name)
        return world.lit(here, self.now), here.get("lichen", "green")

    def turn(self, name, steps, apply=actions.apply):
        """One visitor's turn, as the worker runs it. Returns the turn and whether it was blocked."""
        issue = self.world.add_issue({"campsite": name, "steps": copy.deepcopy(steps), "status": "open"})
        try:
            problems = self.world.build(issue, apply)
        except CannotTend as blocked:
            self.world.update(issue, status="refused", line=str(blocked))
            return issue, True
        if problems: self.world.update(issue, status="refused", line="That went wrong.")
        return issue, bool(problems)

    def told(self, issue, before, after):
        """The Chronicle, receipts and echoes all rest on what a turn kept of its campsite."""
        assert (issue["before"], issue["hearth_before"]) == physical(before), "a turn keeps what it found"
        assert (issue["after"], issue["hearth_after"]) == physical(after), "a turn keeps what it left"

    # Rules

    @rule(target=places, title=TITLES)
    @precondition(lambda self: self.settled())
    def arrive(self, title):
        before = copy.deepcopy(self.world.held)
        here = self.world.join(title)
        known = self.identity.get(title.casefold())
        if known:
            assert here["name"] == known, "a known name leads to the same place"
            assert self.world.held == before, "arriving somewhere known changes nothing"
        else:
            assert here["name"] not in before, "a new name opens a new place"
            assert {n: c for n, c in self.world.held.items() if n != here["name"]} == before
            self.identity[title.casefold()] = here["name"]
            assert not world.lit(here, self.now), "a new campsite has no fire"
        return here["name"]

    @rule(name=places, steps=STEPS)
    @precondition(lambda self: self.settled())
    def act(self, name, steps):
        if name not in self.world.held: return
        before, others, expected = self.held(name), self.others(name), self.expect(name, steps)
        issue, blocked = self.turn(name, steps)
        after = self.held(name)
        assert self.others(name) == others, "a turn touches one campsite"
        assert blocked == (expected is None), "only a color in the dark or a retired step is refused"
        if blocked:
            assert after == before, "a blocked plan leaves the whole campsite as it was"
            assert issue["status"] == "refused"
            return
        assert issue["status"] == "merged"
        assert self.left(name) == expected, "the plan ran to its end, in order"
        self.told(issue, before, after)

    @rule(name=places, first=STEPS, second=STEPS)
    @precondition(lambda self: self.settled())
    def two_visitors(self, name, first, second):
        """A second visitor's turn lands while the first one's draft is being built."""
        if name not in self.world.held: return
        before, others, landed = self.held(name), self.others(name), {}

        def interrupted(issue, draft):
            landed["issue"], landed["blocked"] = self.turn(name, second)
            landed["after"] = self.held(name)
            return actions.apply(issue, draft)

        expected = self.expect(name, second)
        slow, refused = self.turn(name, first, interrupted)
        quick, after = landed["issue"], self.held(name)
        assert self.others(name) == others
        if landed["after"] != before:
            assert refused and slow["status"] == "refused", "a draft of a campsite that has changed is discarded"
            assert after == landed["after"], "the later turn is what stands"
        if after == landed["after"]:
            if not landed["blocked"]:
                assert self.left(name) == expected
                self.told(quick, before, after)
            return
        # The quick turn changed nothing, so the slow one went ahead from the same campsite.
        assert not refused and landed["after"] == before
        if not landed["blocked"]: self.told(quick, before, landed["after"])
        self.told(slow, before, after)

    @rule(seconds=st.sampled_from([1, 60, 6 * 3600, 18 * 3600, LOOSE_SECONDS - 1, LOOSE_SECONDS, LOOSE_SECONDS + 1]))
    def wait(self, seconds):
        before, standing = copy.deepcopy(self.world.held), self.settled()
        self.now += seconds
        assert self.world.held == before, "time alone writes nothing"
        # The next look accounts for what the clock did: a fire left alone for a day ends the forest
        # and changes nothing in any campsite.
        self.world.settle()
        assert self.world.held == before, "a fire left alone burns the forest, not a campsite"
        if standing:
            alone = [self.now - max(c["kindled"], c.get("tended", 0)) for c in before.values() if "kindled" in c and "out" not in c]
            assert self.over() == any(t >= LOOSE_SECONDS for t in alone), "a day alone, and nothing sooner, loses the forest"

    @rule(name=places)
    @precondition(lambda self: self.settled())
    def touch(self, name):
        """A touch looks after a lit fire. It is not a turn, and does nothing to a dead one."""
        if name not in self.world.held: return
        before, others, turns = self.held(name), self.others(name), copy.deepcopy(self.world.issues)
        lit = world.lit(before, self.now)
        assert self.world.touch(before["ref"]) == lit
        assert self.held(name) == (dict(before, tended=self.now) if lit else before)
        assert self.others(name) == others and self.world.issues == turns

    @rule()
    @precondition(lambda self: not self.world.failed)
    def reopen(self):
        campsites, issues = self.world.campsites(), copy.deepcopy(self.world.issues)
        self.world = World(self.root)
        assert self.world.campsites() == campsites, "reopening finds every campsite as it was left"
        assert self.world.issues == issues, "reopening replays nothing"

    @rule(name=places, steps=STEPS, crash=CRASH)
    @precondition(lambda self: self.settled())
    def crash(self, name, steps, crash):
        """The save is interrupted during a turn. The forest is reopened, twice."""
        if name not in self.world.held: return
        before, others, count = self.held(name), self.others(name), len(self.world.issues)
        replace = self.world._replace

        def fail(path, value):
            journaled = self.world.journal.exists()
            if (crash == "before the journal" and path == self.world.journal
                    or crash == "between files" and journaled and path.name == "issues.json"):
                raise OSError("interrupted")
            replace(path, value)

        def stop(writes): raise OSError("interrupted")

        seam = (patch.object(self.world, "_finish", stop) if crash == "after the journal"
                else patch.object(self.world, "_replace", fail))
        intended = None
        try:
            with seam:
                issue, blocked = self.turn(name, steps)
        except OSError:
            assert self.world.failed
            # Memory may be ahead of the disk. What it holds is what was decided.
            intended, decided = self.held(name), self.world.issues[-1]["status"]
        for _ in range(2):
            self.world = World(self.root)
            assert not self.world.journal.exists()
            assert len(self.world.issues) == count + 1, "the turn is on record once"
            assert self.others(name) == others
        issue, after = self.world.issues[-1], self.held(name)
        assert issue["status"] in ("merged", "refused"), "no turn is left waiting for a worker"
        if intended is None:
            if blocked: assert after == before
        elif crash == "before the journal":
            assert after == before and issue["status"] == "refused" and issue["interrupted"]
        else:
            assert after == intended and issue["status"] == decided, "a journaled decision is finished, once"
        if issue["status"] == "merged":
            self.told(issue, before, after)
        else:
            assert after == before, "a refused turn leaves the campsite as it was"

    @rule()
    @precondition(lambda self: not self.world.failed and self.over())
    def regrow(self):
        issues = len(self.world.issues)
        self.world.regrow()
        assert not self.world.held and not self.world.current() and not self.over()
        assert len(self.world.issues) == issues, "the lost forest keeps its history"
        assert not list((self.root / "campsites").glob("*.json"))
        self.identity.clear()

    # What always holds

    @invariant()
    def resources_are_valid(self):
        for name, c in self.world.held.items():
            things = c["things"]
            assert len(things) == len(set(things)) and set(things) <= BUILT
            assert world.check(c, c) == [], world.check(c, c)
            assert ("kindled" in c) <= ("fire pit" in things) and c.get("kindled", 0) <= self.now
            assert c.get("tended", 0) <= self.now and not {"fed", "live", "logs", "gathered"} & c.keys()
            assert world.fire(c, self.now) in (None, *FIRE_TEXT)
            assert c.get("lichen", "green") in LICHEN

    @invariant()
    def places_keep_their_names(self):
        if self.world.failed: return
        assert {c["name"] for c in self.world.campsites()} == set(self.identity.values())
        assert len({tuple(c["at"]) for c in self.world.held.values()}) == len(self.world.held)

    @invariant()
    def the_disk_holds_what_the_forest_holds(self):
        if self.world.failed: return
        assert not self.world.journal.exists()
        saved = {c["name"]: c for c in (json.loads(p.read_text()) for p in (self.root / "campsites").glob("*.json"))}
        assert saved == self.world.held
        issues = self.root / "issues.json"
        assert (json.loads(issues.read_text()) if issues.exists() else []) == self.world.issues
        assert [i["id"] for i in self.world.issues] == list(range(1, len(self.world.issues) + 1))
        assert not list(self.root.rglob("*.new"))


Forest.TestCase.settings = settings(max_examples=200, stateful_step_count=40, deadline=None)
GeneratedForest = Forest.TestCase


if __name__ == "__main__":
    if "--kernel" in sys.argv:
        sys.argv.remove("--kernel")
        from invariants_kernel import GeneratedLessons  # noqa: F401
    unittest.main()
