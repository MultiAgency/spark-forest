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
        story = chronicle.passage(dict(agent=True, before=["brush"], after=["bench"]))
        self.assertEqual(story, "An agent cleared the brush. An agent added a bench.")

    def test_offer_expires_before_a_queued_turn_spends_wood(self):
        before = {"things": ["fire pit"], "gathered": 100 - 2 * world.WOOD_SECONDS, "fed": 100}
        issue = plan("home", ("add", "log"))
        issue["hearth"] = actions.hearth(before, 600)
        with patch("time.time", return_value=601):
            for changed in (dict(before, gathered=100 - world.WOOD_SECONDS), dict(before, fed=600)):
                with self.assertRaises(CannotTend):
                    actions.apply(issue, changed)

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
        dark, lit = {"things": []}, {"things": ["fire pit"], "fed": 10}
        with self.assertRaisesRegex(CannotTend, "firelight"):
            actions.resolve(dark, plan("home", ("tint", "silver"))["steps"], 10)
        self.assertEqual(actions.resolve(lit, plan("home", ("tint", "silver"))["steps"], 10)["lichen"], "silver")
        # A fire made earlier in the same words is light enough.
        both = actions.resolve(dark, plan("home", *LIGHT, ("tint", "silver"))["steps"], 10)
        self.assertEqual(both["lichen"], "silver")
        # Mist and a called aurora belong to older forests. Nobody builds or clears anything now.
        for step in (("build", "mist"), ("build", "aurora"), ("clear", "aurora")):
            with self.assertRaisesRegex(CannotTend, "can’t do that"):
                actions.resolve(lit, plan("home", step)["steps"], 10)

    def test_lichen_is_a_reversible_effect(self):
        base = {"things": ["fire pit"], "fed": 10, "gathered": 10}
        steps = plan("home", ("tint", "silver"))["steps"]
        silver = actions.resolve(base, steps, 10)
        self.assertEqual(Change(base, silver).lichen, "silver")
        self.assertFalse(Change(silver, actions.resolve(silver, steps, 11)))
        self.assertEqual(actions.resolve(silver, plan("home", ("tint", "green"))["steps"], 12), base)
        with self.assertRaises(CannotTend):
            actions.resolve(base, [*steps, {"tool": "add", "thing": "log"}], 13)
        self.assertEqual(base, {"things": ["fire pit"], "fed": 10, "gathered": 10})
        self.assertTrue(check(base, dict(base, lichen="sparkle")))
        self.assertFalse(check(base, dict(base, lichen="violet")))

    def test_order_only_changes_and_legacy_defaults(self):
        before = {"things": ["fire pit"], "fed": 10, "live": True, "lichen": "gold"}
        steps = plan("home", ("tint", "green"), ("tint", "gold"))["steps"]
        self.assertEqual(actions.resolve(before, steps, 10), before)
        # An older forest's turn may list the same things in another order, and wood that is no longer kept.
        issue = dict(before=["sign", "fire pit", "log pile"], after=["fire pit", "log pile", "sign"], hearth_after={"logs": 3})
        self.assertFalse(Change.recorded(issue))
        self.assertEqual(chronicle.passage(issue), "")
        # An older forest's mist is still told as it happened.
        issue["hearth_after"]["mist"] = True
        self.assertTrue(Change.recorded(issue))
        self.assertEqual(chronicle.passage(issue), "Mist gathered.")
        issue["hearth_before"] = issue.pop("hearth_after")
        self.assertEqual(chronicle.passage(issue), "The mist faded.")

    def test_hearth_facts_survive_replay(self):
        kindle, spark, log = {"tool": "add", "thing": "kindling"}, {"tool": "spark", "thing": "fire"}, {"tool": "add", "thing": "log"}
        for steps, old, new, line in [
            ([kindle], {}, {"laid": True}, "Someone added kindling."),
            ([spark], {"laid": True}, {"kindled": 20}, "Someone sparked the fire."),
            ([kindle, spark, log], {}, {"kindled": 20, "fed": 20, "live": True, "tended": 1},
             "Someone added kindling. Someone sparked the fire. Someone added a log."),
            ([log], {"fed": 10}, {"fed": 20, "tended": 1}, "Someone added a log."),
            ([{"tool": "douse", "thing": "fire"}], {"fed": 10, "live": True}, {"fed": 10, "out": 20}, "Someone put out the fire."),
            # Older forests made fire from a log in one step, and fed it.
            ([{"tool": "build", "thing": "fire pit"}], {"fed": 10}, {"fed": 20, "kindled": 20}, "Someone made fire."),
            ([{"tool": "feed", "thing": "log"}], {"fed": 10}, {"fed": 10, "tended": 1}, "Someone fed the fire."),
        ]:
            with self.subTest(line=line):
                issue = dict(steps=steps, before=["fire pit"], after=["fire pit"], hearth_before=old, hearth_after=new)
                self.assertTrue(Change.recorded(issue))
                self.assertEqual(chronicle.passage(issue), line)

    def test_only_the_sky_is_built_or_cleared(self):
        lit = {"things": ["fire pit"], "fed": 100, "live": True}
        for step in (("clear", "fire pit"), ("build", "fire pit"), ("build", "tent")):
            with self.assertRaisesRegex(CannotTend, "can’t"):
                actions.resolve(lit, plan("home", step)["steps"], 600)
        with self.assertRaisesRegex(CannotTend, "can’t do that"):
            actions.resolve(lit, plan("home", ("feed", "log"))["steps"], 600)

    def test_preview_and_draft_agree(self):
        before = {"things": ["fire pit"], "fed": 100}
        issue = plan("pine campsite", ("add", "log"), ("tint", "rust"))
        preview = actions.resolve(before, issue["steps"], 600)
        with patch("time.time", return_value=600):
            self.assertEqual(preview, actions.apply(issue, before))
        self.assertEqual(before, {"things": ["fire pit"], "fed": 100})
        self.assertEqual((preview["lichen"], world.logs(preview, 600)), ("rust", 2))

    def test_douse_puts_out_only_a_live_fire_and_keeps_the_hearth(self):
        douse = plan("home", ("douse", "fire"))["steps"]
        before = {"things": ["fire pit"], "fed": 100, "live": True, "gathered": 0, "tended": 1}
        out = actions.resolve(before, douse, 600)
        self.assertEqual(world.fire(out, 600), "cold")
        self.assertEqual((out["things"], out["gathered"], out["tended"], "live" in out), (before["things"], 0, 1, False))
        self.assertFalse(check(before, out))
        change = Change(before, out)
        self.assertTrue(change.doused)
        self.assertFalse(change.sparked)
        issue = dict(before=before["things"], after=out["things"],
                     hearth_before=world.snapshot(before), hearth_after=world.snapshot(out))
        self.assertEqual(chronicle.passage(issue), "Someone put out the fire.")
        # A cold or missing fire is already out, so a ritual can still go on.
        for already in (out, {"things": []}, dict(before, fed=600 - world.COLD_SECONDS)):
            self.assertEqual(actions.resolve(already, douse, 600), already)
        self.assertEqual(world.fire(actions.resolve(out, douse, 5000), 5000), "cold")
        with self.assertRaises(CannotTend):
            actions.resolve(before, [*douse, {"tool": "add", "thing": "log"}], 600)
        with self.assertRaises(CannotTend):
            actions.resolve(before, plan("home", ("douse", "aurora"))["steps"], 600)

    def test_a_fire_put_out_needs_new_kindling(self):
        before = {"things": ["fire pit"], "fed": 100, "gathered": 100}
        steps = plan("home", ("douse", "fire"), *LIGHT)["steps"]
        # Kindling and a spark are free. The log is not.
        with self.assertRaisesRegex(CannotTend, "no dry wood"):
            actions.resolve(before, steps, 600)
        self.assertEqual(actions.resolve(dict(before, gathered=600 - world.WOOD_SECONDS), steps, 600)["fed"], 600)
        before.pop("gathered")
        cold = actions.resolve(before, steps[:1], 600)
        with self.assertRaisesRegex(CannotTend, "Nothing here to catch"):
            actions.resolve(cold, plan("home", ("spark", "fire"))["steps"], 650)
        relit = actions.resolve(cold, steps[1:], 700)
        self.assertEqual((relit["kindled"], relit["fed"], relit["live"]), (700, 700, True))
        self.assertTrue(Change(cold, relit).sparked)
        self.assertFalse(Change(cold, relit).doused)

    def test_a_fire_put_out_and_relit_in_one_breath_is_lit(self):
        lit = {"things": ["fire pit"], "kindled": 100, "fed": 100, "live": True}
        relit = actions.resolve(lit, plan("home", ("douse", "fire"), ("add", "kindling"), ("spark", "fire"))["steps"], 600)
        self.assertEqual(world.fire(relit, 600), "kindling")
        self.assertTrue(Change(lit, relit).sparked)
        self.assertFalse(Change(lit, relit).doused)
