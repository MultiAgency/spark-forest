"""Explore short Spark Forest routines using only disposable campsites."""
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import actions
import chronicle
import world


SPARK = {"tool": "spark", "thing": "fire"}
DOUSE = {"tool": "douse", "thing": "fire"}
TINT = {"tool": "tint", "thing": "silver"}
SKY = [{"tool": tool, "thing": item}
       for item in ("aurora",) for tool in ("build", "clear")]
STEPS = [SPARK, DOUSE, TINT, *SKY]
HOUR = 3600
NOW = 100_000


def expected(home, steps, now):
    """Follow the fire and the lichen in order, independently of resolve. None means refuse the whole turn."""
    lit, color = world.lit(home, now), home.get("lichen", "green")
    # Every step runs at the same instant.
    for step in steps:
        if step == SPARK:
            lit = True
        elif step == DOUSE:
            lit = False
        elif step in SKY or not lit:
            return None
        else:
            color = step["thing"]
    return lit, color


class Hearth(unittest.TestCase):
    def test_a_day_of_fire(self):
        home = actions.resolve({"things": []}, [SPARK], NOW)
        for hours, stage in [(0, "burning"), (17.9, "burning"), (18, "wild"), (23.9, "wild"), (24, None), (48, None)]:
            with self.subTest(hours=hours):
                now = NOW + hours * HOUR
                self.assertEqual(world.fire(home, now), stage)
                self.assertEqual(world.lit(home, now), stage is not None)
                self.assertEqual(world.danger(home, now) is not None, stage == "wild")
                if stage:
                    # Saying the first word again looks after nothing.
                    self.assertEqual(actions.resolve(home, [SPARK], now), home)

    def test_douse_and_light_again(self):
        lit = actions.resolve({"things": []}, [SPARK], NOW)
        out = actions.resolve(dict(lit, tended=NOW + 30), [DOUSE], NOW + 60)
        self.assertEqual(out["things"], ["fire pit"])
        self.assertEqual(world.fire(out, NOW + 60), None)
        with self.assertRaises(world.CannotTend):
            actions.resolve(out, [TINT], NOW + 60)
        again = actions.resolve(out, [SPARK], NOW + 600)
        self.assertEqual(again, {"things": ["fire pit"], "kindled": NOW + 600})
        self.assertEqual(world.fire(again, NOW + 600 + 17 * HOUR), "burning")

    def test_firelight(self):
        home = actions.resolve({"things": []}, [SPARK, TINT], NOW)
        self.assertEqual(home["lichen"], "silver")
        out = actions.resolve(home, [DOUSE], NOW)
        with self.assertRaisesRegex(world.CannotTend, "too dark"):
            actions.resolve(out, [TINT], NOW)

    def test_nobody_calls_the_aurora(self):
        """The sky answers on its own. A request for it is refused, by firelight or without, and changes nothing."""
        lit = actions.resolve({"things": []}, [SPARK], NOW)
        for home in ({"things": []}, lit, actions.resolve(lit, [DOUSE], NOW)):
            for step in SKY:
                for steps in ([step], [SPARK, step]):
                    with self.subTest(home=home, steps=steps):
                        before = deepcopy(home)
                        with self.assertRaisesRegex(world.CannotTend, "I can’t do that here"):
                            actions.resolve(home, steps, NOW)
                        self.assertEqual(home, before)

    def test_settle(self):
        for followup in (None, "touch", DOUSE, SPARK):
            with self.subTest(followup=followup), TemporaryDirectory() as root:
                forest = world.World(Path(root))
                home = forest.join("Fern")
                start = home["since"]
                fire = actions.resolve(home, [SPARK], start)
                if isinstance(followup, dict):
                    fire = actions.resolve(fire, [followup], start + 600)
                forest.keep(fire)
                if followup == "touch":
                    with patch("time.time", return_value=start + 600):
                        self.assertTrue(forest.touch("Fern"))
                deadline = start + 24 * HOUR + (600 if followup == "touch" else 0)
                forest.settle(deadline - 1)
                self.assertIsNone(forest.over())
                forest.settle(deadline)
                if followup == DOUSE:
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
                    forest.settle(deadline + HOUR)
                    self.assertEqual(forest.issues, [ending])

    def test_short_routines(self):
        accepted = blocked = 0
        for home in (
            {"things": []},
            {"things": ["fire pit"], "kindled": NOW - 100},
            {"things": ["fire pit"], "kindled": NOW - 100, "lichen": "silver"},
            {"things": ["fire pit"], "kindled": NOW - 30 * HOUR, "tended": NOW - 20 * HOUR},
            {"things": ["fire pit"], "kindled": NOW - 30 * HOUR, "tended": NOW - 25 * HOUR, "lichen": "gold"},
            {"things": ["fire pit"], "kindled": NOW - 500, "out": NOW - 100},
        ):
            for steps in product(STEPS, repeat=3):
                before = deepcopy(home)
                plan = expected(home, steps, NOW)
                with self.subTest(home=home, steps=steps):
                    try:
                        after = actions.resolve(before, steps, NOW)
                    except world.CannotTend as error:
                        self.assertIsNone(plan, f"Legal routine refused: {error}")
                        blocked += 1
                        continue
                    finally:
                        self.assertEqual(before, home)
                    self.assertIsNotNone(plan, "Routine ran despite a missing fire")
                    issue = dict(steps=list(steps), before=home["things"], after=after["things"],
                                 hearth_before=world.snapshot(home), hearth_after=world.snapshot(after))
                    changed = bool(world.Change.recorded(issue))
                    self.assertEqual(changed, bool(chronicle.passage(issue)))
                    self.assertEqual(changed, home != after)
                    self.assertEqual((world.lit(after, NOW), after.get("lichen", "green")), plan)
                    accepted += 1
        self.assertGreater(min(accepted, blocked), 0)
        print(f"{accepted} completed routines and {blocked} expected refusals")


if __name__ == "__main__":
    unittest.main()
