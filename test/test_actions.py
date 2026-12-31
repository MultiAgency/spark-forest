"""Action resolution."""
import unittest
from unittest.mock import patch
import actions
import chronicle
import world
from world import CannotTend, Change, check
from fixtures import LIGHT, plan


class ActionSelection(unittest.TestCase):
    def test_all_agent_changes_share_one_speaker(self):
        story = chronicle.passage(dict(agent=True, before=[], after=["fire pit"], hearth_after={"kindled": 20}))
        self.assertEqual(story, "An agent sparked the fire.")

    def test_a_queued_color_needs_the_fire_it_was_asked_by(self):
        lit = {"things": ["fire pit"], "kindled": 100}
        issue = plan("home", ("tint", "gold"))
        with patch("time.time", return_value=601):
            self.assertEqual(actions.apply(issue, lit)["lichen"], "gold")
            with self.assertRaises(CannotTend): actions.apply(plan("home", ("tint", "gold")), dict(lit, out=600))

    def test_sprig_lineage_uses_confirmed_editions(self):
        rows = [dict(revision="a", expression="aaaaaaaa"),
                dict(revision="b", expression="bbbbbbbb", woven_from=["a"]),
                dict(revision="c", expression="cccccccc", woven_from=["b"])]
        first = chronicle.sprigs(rows)
        rows.append(dict(revision="d", expression="bbbbbbbb", previous="b"))
        updated = chronicle.sprigs(rows)
        self.assertEqual(first, {r:updated[r] for r in first})
        self.assertEqual(first["a"][0], first["c"][0])
        self.assertNotEqual(first["a"][1], first["c"][1])
        self.assertEqual(updated["d"][1], first["b"][1])
        self.assertNotEqual(updated["d"][0], first["b"][0])

    def test_the_spirits_own_magic_needs_firelight(self):
        dark, lit = {"things": []}, {"things": ["fire pit"], "kindled": 10}
        with self.assertRaisesRegex(CannotTend, "too dark here for colors"):
            actions.resolve(dark, plan("home", ("tint", "silver"))["steps"], 10)
        self.assertEqual(actions.resolve(lit, plan("home", ("tint", "silver"))["steps"], 10)["lichen"], "silver")
        # A fire made earlier in the same words is light enough.
        both = actions.resolve(dark, plan("home", *LIGHT, ("tint", "silver"))["steps"], 10)
        self.assertEqual(both["lichen"], "silver")
        # Nobody builds or clears anything, the sky included.
        for step in (("build", "mist"), ("build", "aurora"), ("clear", "aurora")):
            with self.assertRaisesRegex(CannotTend, "can’t do that"):
                actions.resolve(lit, plan("home", step)["steps"], 10)

    def test_lichen_is_a_reversible_effect(self):
        base = {"things": ["fire pit"], "kindled": 10}
        steps = plan("home", ("tint", "silver"))["steps"]
        silver = actions.resolve(base, steps, 10)
        self.assertEqual(Change(base, silver).lichen, "silver")
        self.assertFalse(Change(silver, actions.resolve(silver, steps, 11)))
        self.assertEqual(actions.resolve(silver, plan("home", ("tint", "green"))["steps"], 12), base)
        with self.assertRaises(CannotTend):
            actions.resolve(base, plan("home", ("tint", "silver"), ("douse", "fire"), ("tint", "gold"))["steps"], 13)
        self.assertEqual(base, {"things": ["fire pit"], "kindled": 10})
        self.assertTrue(check(base, dict(base, lichen="sparkle")))
        self.assertFalse(check(base, dict(base, lichen="violet")))

    def test_a_color_changed_back_is_no_change(self):
        before = {"things": ["fire pit"], "kindled": 10, "lichen": "gold"}
        steps = plan("home", ("tint", "green"), ("tint", "gold"))["steps"]
        self.assertEqual(actions.resolve(before, steps, 10), before)

    def test_hearth_facts_survive_replay(self):
        spark = {"tool": "spark", "thing": "fire"}
        for steps, old, new, line in [
            ([spark], {}, {"kindled": 20}, "Someone sparked the fire."),
            ([{"tool": "douse", "thing": "fire"}], {"kindled": 10, "tended": 15}, {"kindled": 10, "tended": 15, "out": 20}, "Someone put out the fire."),
        ]:
            with self.subTest(line=line):
                issue = dict(steps=steps, before=["fire pit"], after=["fire pit"], hearth_before=old, hearth_after=new)
                self.assertTrue(Change.recorded(issue))
                self.assertEqual(chronicle.passage(issue), line)

    def test_only_the_sky_is_built_or_cleared(self):
        lit = {"things": ["fire pit"], "kindled": 100}
        for step in (("clear", "fire pit"), ("build", "fire pit"), ("build", "tent")):
            with self.assertRaisesRegex(CannotTend, "can’t"):
                actions.resolve(lit, plan("home", step)["steps"], 600)
        for step in (("feed", "log"), ("add", "log")):
            with self.assertRaisesRegex(CannotTend, "can’t do that"):
                actions.resolve(lit, plan("home", step)["steps"], 600)

    def test_preview_and_draft_agree(self):
        before = {"things": ["fire pit"], "kindled": 100, "out": 200}
        issue = plan("pine campsite", *LIGHT, ("tint", "rust"))
        preview = actions.resolve(before, issue["steps"], 600)
        with patch("time.time", return_value=600):
            self.assertEqual(preview, actions.apply(issue, before))
        self.assertEqual(before, {"things": ["fire pit"], "kindled": 100, "out": 200})
        self.assertEqual((preview["lichen"], world.fire(preview, 600)), ("rust", "burning"))

    def test_douse_puts_out_only_a_live_fire_and_keeps_the_hearth(self):
        douse = plan("home", ("douse", "fire"))["steps"]
        before = {"things": ["fire pit"], "kindled": 100, "tended": 300}
        out = actions.resolve(before, douse, 600)
        self.assertEqual(world.fire(out, 600), None)
        self.assertEqual(out, dict(before, out=600))
        self.assertFalse(check(before, out))
        change = Change(before, out)
        self.assertTrue(change.doused)
        self.assertFalse(change.sparked)
        issue = dict(before=before["things"], after=out["things"],
                     hearth_before=world.snapshot(before), hearth_after=world.snapshot(out))
        self.assertEqual(chronicle.passage(issue), "Someone put out the fire.")
        # A cold or missing fire is already out, so a ritual can still go on.
        for already in (out, {"things": []}, dict(before, kindled=600 - world.LOOSE_SECONDS, tended=600 - world.LOOSE_SECONDS)):
            self.assertEqual(actions.resolve(already, douse, 600), already)
        self.assertEqual(world.fire(actions.resolve(out, douse, 5000), 5000), None)
        with self.assertRaises(CannotTend):
            actions.resolve(before, [*douse, {"tool": "tint", "thing": "gold"}], 600)
        with self.assertRaises(CannotTend):
            actions.resolve(before, plan("home", ("douse", "aurora"))["steps"], 600)

    def test_a_fire_put_out_takes_one_spark_to_light_again(self):
        before = {"things": ["fire pit"], "kindled": 100, "tended": 200}
        steps = plan("home", ("douse", "fire"), *LIGHT)["steps"]
        cold = actions.resolve(before, steps[:1], 600)
        relit = actions.resolve(cold, steps[1:], 700)
        self.assertEqual(relit, {"things": ["fire pit"], "kindled": 700})
        self.assertTrue(Change(cold, relit).sparked)
        self.assertFalse(Change(cold, relit).doused)

    def test_a_fire_put_out_and_relit_in_one_breath_is_lit(self):
        lit = {"things": ["fire pit"], "kindled": 100}
        relit = actions.resolve(lit, plan("home", ("douse", "fire"), ("spark", "fire"))["steps"], 600)
        self.assertEqual(world.fire(relit, 600), "burning")
        self.assertTrue(Change(lit, relit).sparked)
        self.assertFalse(Change(lit, relit).doused)
