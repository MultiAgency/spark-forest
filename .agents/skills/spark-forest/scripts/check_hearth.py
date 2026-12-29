"""Explore short Spark Forest routines using only disposable campsites."""
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import actions
import chronicle
import world


KINDLE = {"tool": "add", "thing": "kindling"}
SPARK = {"tool": "spark", "thing": "fire"}
LOG = {"tool": "add", "thing": "log"}
DOUSE = {"tool": "douse", "thing": "fire"}
TINT = {"tool": "tint", "thing": "silver"}
SKY = [{"tool": tool, "thing": item}
       for item in ("aurora",) for tool in ("build", "clear")]
STEPS = [KINDLE, SPARK, LOG, DOUSE, TINT, *SKY]
LIGHT = [KINDLE, SPARK, LOG]  # a fire with a log on it
NOW = 100_000


def expected_logs(home, steps, now):
    """Count the wood lying around, in order, independently of tend/resolve. None means refuse the whole turn."""
    wood, lit, laid = world.logs(home, now), world.lit(home, now), bool(home.get("laid"))
    # Every step runs at the same instant. Kindling and a spark are free; only a log burns wood.
    for step in steps:
        if step == KINDLE:
            laid = laid or not lit
        elif step == SPARK and not lit:
            if not laid:
                return None
            laid, lit = False, True
        elif step == LOG:
            if not lit or not wood:
                return None
            wood -= 1
        elif step == DOUSE:
            lit = False
        elif step in SKY or step == TINT and not lit:
            return None
    return wood


class Hearth(unittest.TestCase):
    def test_return(self):
        home = actions.resolve({"things": []}, LIGHT, NOW)
        self.assertEqual(world.logs(home, NOW), 2)
        for age, stage in [(0, "kindling"), (299, "kindling"), (300, "blazing"),
                           (1799, "blazing"), (1800, "burning"), (2000, "burning"),
                           (2699, "burning"), (2700, "embers"), (3599, "embers"),
                           (3600, "cold"), (86400, "cold")]:
            with self.subTest(age=age):
                now = NOW + age
                self.assertEqual(world.fire(home, now), stage)
                self.assertEqual(world.lit(home, now), stage != "cold")
                if stage == "cold":
                    # A live fire this old ends the forest on settlement.
                    continue
                saved = deepcopy(home)
                with self.assertRaises(world.CannotTend):
                    actions.resolve(home, [LOG, LOG, LOG], now)
                self.assertEqual(home, saved)
                result = actions.resolve(home, [LOG], now)
                self.assertEqual(world.logs(result, now), 1)
                self.assertEqual(world.fire(result, now), "kindling" if age < 300 else "blazing")
                if age < 300:
                    self.assertEqual(world.fire(result, NOW + 300), "blazing")
                self.assertEqual(world.fire(result, now + 1799), "blazing")
                self.assertEqual(world.fire(result, now + 1800), "burning")

    def test_kindling_alone(self):
        home = actions.resolve({"things": []}, [KINDLE, SPARK], NOW)
        self.assertEqual((world.logs(home, NOW), world.fire(home, NOW + 299), world.fire(home, NOW + 300)),
                         (world.PILE, "kindling", "cold"))
        self.assertNotIn("live", home)
        with self.assertRaisesRegex(world.CannotTend, "Nothing here to catch"):
            actions.resolve({"things": []}, [SPARK], NOW)

    def test_douse_and_light_again(self):
        lit = actions.resolve({"things": []}, LIGHT, NOW)
        out = actions.resolve(lit, [DOUSE], NOW + 60)
        self.assertEqual(out["things"], ["fire pit"])
        self.assertEqual(world.logs(out, NOW + 60), 2)
        self.assertEqual(world.fire(out, NOW + 60), "cold")
        self.assertNotIn("live", out)
        for step in (LOG, SPARK):
            with self.assertRaises(world.CannotTend):
                actions.resolve(out, [step], NOW + 60)
        again_at = NOW + 600
        again = actions.resolve(out, [KINDLE, SPARK], again_at)
        self.assertEqual(world.fire(again, again_at), "kindling")
        self.assertNotIn("live", again)
        self.assertEqual(again.get("tended", 0), 1)
        self.assertEqual(world.logs(again, again_at), 2)
        fed = actions.resolve(again, [LOG], again_at + 1)
        self.assertTrue(fed["live"])
        self.assertEqual(world.logs(fed, again_at + 1), 1)
        self.assertEqual(world.fire(fed, again_at + 299), "kindling")
        self.assertEqual(world.fire(fed, again_at + 300), "blazing")

    def test_firelight(self):
        # Kindling alone is light enough for the spirit's magic.
        home = actions.resolve({"things": []}, [KINDLE, SPARK, TINT], NOW)
        self.assertEqual(home["lichen"], "silver")
        out = actions.resolve(home, [DOUSE], NOW)
        with self.assertRaisesRegex(world.CannotTend, "firelight"):
            actions.resolve(out, [TINT], NOW)

    def test_nobody_calls_the_aurora(self):
        """The sky answers on its own. A request for it is refused, by firelight or without, and changes nothing."""
        lit = actions.resolve({"things": []}, LIGHT, NOW)
        for home in ({"things": []}, lit, actions.resolve(lit, [DOUSE], NOW)):
            for step in SKY:
                for steps in ([step], [KINDLE, SPARK, step]):
                    with self.subTest(home=home, steps=steps):
                        before = deepcopy(home)
                        with self.assertRaisesRegex(world.CannotTend, "I can’t do that here"):
                            actions.resolve(home, steps, NOW)
                        self.assertEqual(home, before)

    def test_wood_falls_again(self):
        self.assertEqual(world.logs({"things": []}, NOW), world.PILE)
        empty = actions.resolve({"things": []}, [*LIGHT, LOG, LOG, DOUSE], NOW)
        self.assertEqual(world.logs(empty, NOW), 0)
        with self.assertRaises(world.CannotTend):
            actions.resolve(empty, LIGHT, NOW + 7199)
        for elapsed, logs in [(7200, 1), (14399, 1), (14400, 2), (21600, 3), (28800, 3)]:
            with self.subTest(elapsed=elapsed):
                now = NOW + elapsed
                self.assertEqual(world.logs(empty, now), logs)
                made = actions.resolve(empty, LIGHT, now)
                self.assertEqual(world.logs(made, now), logs - 1)

    def test_settle(self):
        for followup in (None, LOG, DOUSE, "kindling only"):
            with self.subTest(followup=followup), TemporaryDirectory() as root:
                forest = world.World(Path(root))
                home = forest.join("Fern")
                start = home["since"]
                fire = actions.resolve(home, [KINDLE, SPARK] if followup == "kindling only" else LIGHT, start)
                if isinstance(followup, dict):
                    fire = actions.resolve(fire, [followup], start + 600)
                forest.keep(fire)
                deadline = start + 3600 + (600 if followup == LOG else 0)
                forest.settle(deadline - 1)
                self.assertIsNone(forest.over())
                forest.settle(deadline)
                if followup in (DOUSE, "kindling only"):
                    self.assertIsNone(forest.over())
                else:
                    ending = forest.over()
                    self.assertEqual(ending["source"], "neglect")
                    self.assertEqual(ending["at"], deadline)
                    self.assertEqual(ending["campsite"], home["name"])
                    self.assertEqual(ending["stood"], deadline - start)
                    self.assertIsNone(ending["said"])
                    self.assertIsNone(ending["phrase"])
                    self.assertEqual(ending["steps"], [])
                    # A later poll must not credit a second loss or extend the record.
                    forest.settle(deadline + 3600)
                    self.assertEqual(forest.issues, [ending])

    def test_short_routines(self):
        accepted = blocked = 0
        for home in (
            {"things": []},
            {"things": ["fire pit"], "laid": True},
            {"things": ["fire pit"], "kindled": NOW - 100},
            {"things": ["fire pit"], "fed": NOW - 500, "gathered": NOW - 7200},
            {"things": ["fire pit"], "aurora": True, "fed": NOW - 2000},
            {"things": ["fire pit"], "fed": NOW - 3600, "gathered": NOW},
            {"things": ["fire pit"], "fed": NOW - 3600, "gathered": NOW - 7200},
        ):
            for steps in product(STEPS, repeat=3):
                before = deepcopy(home)
                expected = expected_logs(home, steps, NOW)
                with self.subTest(home=home, steps=steps):
                    try:
                        after = actions.resolve(before, steps, NOW)
                    except world.CannotTend as error:
                        self.assertIsNone(expected, f"Legal routine refused: {error}")
                        blocked += 1
                        continue
                    finally:
                        self.assertEqual(before, home)
                    self.assertIsNotNone(expected, "Routine ran despite missing wood or fire")
                    issue = dict(steps=list(steps), before=home["things"], after=after["things"],
                                 hearth_before=world.snapshot(home), hearth_after=world.snapshot(after))
                    changed = bool(world.Change.recorded(issue))
                    self.assertEqual(changed, bool(chronicle.passage(issue)))
                    self.assertEqual(changed, home != after)
                    if not changed:
                        # A turn that leaves nothing changed burns no wood.
                        expected = world.logs(home, NOW)
                    self.assertEqual(after.get("tended", 0) - home.get("tended", 0), steps.count(LOG) if changed else 0)
                    self.assertEqual(world.logs(after, NOW), expected)
                    accepted += 1
        self.assertGreater(min(accepted, blocked), 0)
        print(f"{accepted} completed routines and {blocked} expected refusals")


if __name__ == "__main__":
    unittest.main()
