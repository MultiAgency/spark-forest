"""Campsite rules, isolated drafts and restart recovery."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import actions
import chronicle
from world import AURORA_SECONDS, ESCAPED, LOOSE_SECONDS, WILD_SECONDS, World, aurora, check, claim_save, danger, fire, fresh_start, look, valid_title, visitor_name
from fixtures import LIGHT, execute, plan


class Forest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = World(Path(tmp.name))
        for player in ("Ana", "Bo", "Cy", "Di"):
            self.w.join(player)

    def left(self, name, seconds=LOOSE_SECONDS):
        """The campsite as the next visitor finds it, this long after its fire was lit."""
        self.w.settle(self.w.named(name)["kindled"] + seconds)
        return self.w.named(name)

    def test_expiry_during_a_draft_prevents_installation(self):
        execute(self.w, plan("pine campsite", *LIGHT))
        end = self.w.of("Ana")["kindled"] + LOOSE_SECONDS
        before = self.w.of("Bo")
        issue = self.w.add_issue(plan(before["name"], *LIGHT))
        with patch("time.time", return_value=end - 1) as clock:
            def cross_deadline(turn, draft):
                built = actions.apply(turn, draft)
                clock.return_value = end
                return built
            self.assertEqual(self.w.build(issue, cross_deadline), ["the forest is gone"])
            self.assertEqual(self.w.over()["place"], "Ana")
            self.assertEqual(self.w.of("Bo"), before)
            self.assertNotEqual(issue["status"], "merged")

    def test_dousing_and_relighting_on_the_same_tick(self):
        with patch("time.time", return_value=self.w.of("Ana")["since"]):
            execute(self.w, plan("pine campsite", *LIGHT))
            execute(self.w, plan("pine campsite", ("douse", "fire")))
            turn = plan("pine campsite", *LIGHT)
            execute(self.w, turn)
            change = actions.Change.recorded(turn)
            self.assertTrue(change.sparked)
            self.assertFalse(change.doused)
            here = self.w.of("Ana")
            self.assertEqual(fire(here), "burning")

    def test_a_fire_left_alone_for_a_day_ends_the_forest_at_once(self):
        execute(self.w, plan("pine campsite", *LIGHT, ("tint", "gold")))
        lit = self.w.named("pine campsite")["kindled"]
        self.w.settle(lit + LOOSE_SECONDS - 1)
        self.assertFalse(self.w.over())
        here = self.left("pine campsite")
        ending = self.w.over()
        first = min(c["since"] for c in self.w.campsites())
        self.assertEqual((ending["caught"], ending["campsite"], ending["places"], ending["said"]), (ESCAPED.format("at Ana"), "pine campsite", 4, None))
        self.assertAlmostEqual(ending["stood"], lit + LOOSE_SECONDS - first)
        # Nothing in the campsite burns. The forest does.
        self.assertEqual((here["things"], here["lichen"]), (["fire pit"], "gold"))
        self.w.settle(lit + 99 * LOOSE_SECONDS)
        self.assertEqual(sum("stood" in i for i in self.w.issues), 1)

    def test_a_touch_gives_a_fire_another_day(self):
        execute(self.w, plan("pine campsite", *LIGHT))
        touched = self.w.named("pine campsite")["kindled"] + LOOSE_SECONDS - 1
        turns = json.dumps(self.w.issues)
        with patch("time.time", return_value=touched):
            self.assertIsNotNone(danger(self.w.named("pine campsite")))
            self.assertTrue(self.w.touch("Ana"))
            self.assertIsNone(danger(self.w.named("pine campsite")), "a touch settles the fire at once")
        self.assertEqual(json.dumps(self.w.issues), turns, "a touch is nobody's turn")
        # It is kept: another server finds the fire looked after.
        self.w = World(self.w.root)
        self.w.settle(touched + LOOSE_SECONDS - 1)
        self.assertFalse(self.w.over())
        self.w.settle(touched + LOOSE_SECONDS)
        self.assertEqual(self.w.over()["place"], "Ana")
        self.assertFalse(self.w.touch("Ana"), "there is nothing left to settle")

    def test_a_touch_lights_nothing(self):
        before = self.w.of("Ana")
        self.assertFalse(self.w.touch("Ana"))
        self.assertFalse(self.w.touch("Nobody"))
        self.assertEqual(self.w.of("Ana"), before)
        execute(self.w, plan("pine campsite", *LIGHT, ("douse", "fire")))
        self.assertFalse(self.w.touch("Ana"))
        self.assertIsNone(fire(self.w.of("Ana")))

    def test_only_a_touch_looks_after_a_fire(self):
        execute(self.w, plan("pine campsite", *LIGHT))
        lit = self.w.named("pine campsite")["kindled"]
        with patch("time.time", return_value=lit + LOOSE_SECONDS - 1):
            for step in (("tint", "gold"), ("spark", "fire")): execute(self.w, plan("pine campsite", step))
        self.w.settle(lit + LOOSE_SECONDS)
        self.assertTrue(self.w.over())

    def test_a_new_fire_owes_nothing_to_the_care_of_the_last(self):
        execute(self.w, plan("pine campsite", *LIGHT))
        self.assertTrue(self.w.touch("Ana"))
        execute(self.w, plan("pine campsite", ("douse", "fire"), *LIGHT))
        self.assertNotIn("tended", self.w.of("Ana"))

    def test_the_first_fire_nobody_looks_after_ends_the_forest(self):
        start = self.w.of("Ana")["since"]
        for name, at in (("pine campsite", 0), ("birch campsite", 10)):
            with patch("time.time", return_value=start + at): execute(self.w, plan(name, *LIGHT))
        with patch("time.time", return_value=start + 20): self.w.touch("Ana")
        self.w.settle(start + 10 + LOOSE_SECONDS)
        self.assertEqual(self.w.over()["place"], "Bo")

    def test_a_fire_put_out_ends_nothing(self):
        execute(self.w, plan("pine campsite", *LIGHT))
        doused = plan("pine campsite", ("douse", "fire"))
        execute(self.w, doused)
        self.assertEqual(chronicle.passage(doused, actions.Change.recorded(doused)), "Someone put out the fire.")
        here = self.left("pine campsite", 9 * LOOSE_SECONDS)
        self.assertEqual((fire(here), self.w.over()), (None, None))

    def test_a_spark_is_all_a_fire_needs(self):
        execute(self.w, plan("pine campsite", *LIGHT))
        here = self.w.named("pine campsite")
        self.assertEqual((fire(here), here["things"]), ("burning", ["fire pit"]))

    def test_danger_builds_only_while_a_neglected_fire_heads_for_the_trees(self):
        execute(self.w, plan("pine campsite", *LIGHT))
        here = self.w.named("pine campsite")
        lit, span = here["kindled"], LOOSE_SECONDS - WILD_SECONDS
        self.assertEqual([danger(here, lit + t) for t in (60, WILD_SECONDS - 1)], [None, None])
        for share in (0, .5): self.assertAlmostEqual(danger(here, lit + WILD_SECONDS + share * span), share)
        self.assertAlmostEqual(danger(here, lit + LOOSE_SECONDS - 1), 1 - 1 / span)
        # Put out, it is safe at once.
        execute(self.w, plan("pine campsite", ("douse", "fire")))
        self.assertIsNone(danger(self.w.named("pine campsite"), lit + WILD_SECONDS + 60))

    def test_a_campsite_is_made_where_its_maker_pointed(self):
        self.assertEqual(self.w.join("Eve", [40.4, -120])["spot"], [40, -120])
        # A name already taken leads to the same place, wherever the newcomer points.
        self.assertEqual(self.w.join("eve", [0, 0])["spot"], [40, -120])
        for nowhere in ([999, 0], [1], "here", [float("nan"), 0], None):
            self.assertNotIn("spot", self.w.join(f"Far {nowhere}"[:20].replace("[", "").replace("]", "").replace(",", ""), nowhere))
        self.assertEqual(World(self.w.root).named(self.w.find("Eve")["name"])["spot"], [40, -120])

    def test_a_lost_forest_can_be_begun_again(self):
        issue = plan("pine campsite", *LIGHT)
        execute(self.w, issue)
        self.w.update(issue, stood=60.0, places=4)
        self.assertEqual(self.w.over()["places"], 4)
        self.w.regrow()
        self.assertFalse(self.w.over())
        self.assertEqual((self.w.campsites(), self.w.current()), ([], []))
        self.w.join("Ana")
        self.assertEqual([c["name"] for c in self.w.campsites()], ["pine campsite"])

    def test_a_campsite_keeps_its_first_name(self):
        here = self.w.join("  E\u0301toile   &  Pine ")
        self.assertEqual(here["title"], "Étoile & Pine")
        self.assertEqual(self.w.join("éTOILE & pine")["name"], here["name"])
        places = len(self.w.campsites())
        for name in ("", "x" * 29, "<svg>", "hi\u202e", "...."):
            with self.assertRaises(ValueError):
                self.w.join(name)
        self.assertFalse(self.w.failed)
        self.assertEqual(len(self.w.campsites()), places)
        self.assertFalse(execute(self.w, plan(here["name"], *LIGHT)))
        built = self.w.of(here["ref"])
        self.assertEqual(World(self.w.root).of(here["ref"]), built)
        self.assertEqual(built["title"], "Étoile & Pine")

    def test_title_belongs_to_one_forest(self):
        before = self.w.of("Ana")
        ending = plan("pine campsite", *LIGHT)
        execute(self.w, ending)
        self.w.update(ending, stood=60.0)
        self.w.regrow()
        self.assertEqual(self.w.join("Bo")["title"], "Bo")
        again = self.w.join("Ana")
        self.assertEqual((again["title"], again["things"]), ("Ana", []))
        self.assertNotEqual(again["generation"], before["generation"])

    def test_the_forest_can_change_during_a_build(self):
        issue = plan("birch campsite", *LIGHT)

        def join_during_build(issue, draft):
            self.w.join("Eli")
            return actions.apply(issue, draft)

        self.assertFalse(execute(self.w, issue, join_during_build))
        self.assertTrue(self.w.of("Eli"))

    def test_failed_draft_is_discarded(self):
        def interrupt(issue, draft):
            draft["things"].append("fire pit")
            raise RuntimeError("interrupted")

        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            execute(self.w, plan("pine campsite"), interrupt)
        self.assertEqual(self.w.named("pine campsite")["things"], [])

    def test_identity_change_and_stale_draft_are_refused(self):
        issue = self.w.add_issue(plan("pine campsite"))
        self.assertTrue(self.w.build(issue, lambda _, c: dict(c, name="birch campsite")))
        def overtaken(_, draft):
            self.w.keep(dict(self.w.of("Ana"), lichen="gold"))
            return dict(draft, things=["fire pit"])
        self.assertTrue(self.w.build(issue, overtaken))
        self.assertEqual((self.w.of("Ana")["things"], self.w.of("Ana")["lichen"]), ([], "gold"))
        self.assertEqual(self.w.named("birch campsite")["things"], [])

    def test_only_fire_is_made_here(self):
        prior = {"things": []}
        self.assertFalse(check(prior, dict(prior, things=["fire pit"])))
        for retired in ("sign", "log pile", "bench"):
            self.assertIn(f"unknown thing {retired!r}", check(prior, dict(prior, things=[retired])))
        self.assertTrue(check(prior, dict(prior, fed=2)))

    def test_the_forest_has_no_end(self):
        for n in range(100): self.w.join(f"p{n}")
        self.assertEqual(len({c["name"] for c in self.w.campsites()}), 104); self.assertTrue(self.w.free())

    def test_what_is_read_is_what_is_on_disk(self):
        self.w.join("Agent 1"); self.w.campsites()[0]["things"].append("fire pit")  # a reader's copy is its own
        self.assertEqual(World(self.w.root).campsites(), self.w.campsites()); self.assertNotIn("agent", self.w.of("Agent 1"))

    def test_a_day_of_fire(self):
        name, hour = "pine campsite", 3600
        execute(self.w, plan(name, *LIGHT))
        c = self.w.named(name)
        for hours, stage in [(0, "burning"), (17.9, "burning"), (18, "wild"), (23.9, "wild"), (24, None), (99, None)]:
            self.assertEqual(fire(c, c["kindled"] + hours * hour), stage)
        self.assertEqual(World(self.w.root).named(name), c)

    def test_the_spirits_colour_does_not_change_the_fire(self):
        name = "pine campsite"
        execute(self.w, plan(name, *LIGHT))
        before = self.w.named(name)
        issue = plan(name, ("tint", "gold"))
        self.assertFalse(execute(self.w, issue))
        self.assertEqual(World(self.w.root).named(name), dict(before, lichen="gold"))

    def test_the_skys_answer_lasts_an_hour(self):
        here = {"things": [], "northern": {"color": "rust", "until": 100 + AURORA_SECONDS}}
        self.assertEqual((aurora(here, 100), aurora(here, 100 + AURORA_SECONDS), aurora({"things": []}, 100)), ("rust", None, None))
        self.assertIn("aurora ripples", look({"terrain": "pines", **here, "northern": {"color": "rust", "until": 9e18}}))


class Names(unittest.TestCase):
    def test_a_refusal_says_which_name_it_means(self):
        # The two names are asked for on different screens, and only the forest's reply says which one to change.
        for name in ("★", "a\u200bb", "The Spirit"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "visitor name"):
                visitor_name(name)
        with self.assertRaises(ValueError) as refused:
            valid_title("★")
        self.assertNotIn("visitor", str(refused.exception))


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.w = World(self.root)
        self.w.join("Ana")

    def test_failed_queue_write_never_becomes_a_pending_turn(self):
        with patch.object(self.w, "_replace", side_effect=OSError), self.assertRaises(OSError):
            self.w.add_issue(dict(plan("pine campsite"), status="open"))
        self.assertEqual(self.w.current(), [])
        execute(self.w, plan("pine campsite", *LIGHT))
        self.assertEqual([(i["id"], i["status"]) for i in World(self.root).issues], [(1, "merged")])

    def test_crash_after_installing_campsite(self):
        issue = plan("pine campsite", *LIGHT)
        issue["status"] = "building"
        replace = self.w._replace
        def interrupt(path, value):
            if path.name == "issues.json" and self.w.journal.exists():
                raise OSError("interrupted between files")
            replace(path, value)
        with patch.object(self.w, "_replace", interrupt), self.assertRaises(OSError):
            execute(self.w, issue)
        self.assertTrue(self.w.failed)
        self.assertTrue(self.w.journal.exists())
        self.assertIn("fire pit", json.loads((self.root / "campsites/pine-campsite.json").read_text())["things"])
        for _ in range(2):
            reopened = World(self.root)
            self.assertEqual(len(reopened.issues), 1)
            restored = reopened.issues[0]
            self.assertEqual(restored["status"], "merged")
            self.assertEqual(restored["after"], ["fire pit"])
            self.assertIn("fire pit", reopened.of("Ana")["things"])
            self.assertFalse(reopened.journal.exists())

    def test_interrupted_worker_is_not_replayed(self):
        for status in ("open", "building"):
            self.w.add_issue(dict(plan("pine campsite", ("spark", "fire")), status=status))
        reopened = World(self.root)
        self.assertNotIn("kindled", reopened.of("Ana"))
        for i in reopened.current():
            self.assertEqual(i["status"], "refused")
            self.assertTrue(i["line"] and i["interrupted"])

    def test_regrowth_replaces_same_path(self):
        self.w.join("Bo")
        execute(self.w, plan("pine campsite", *LIGHT))
        with patch.object(self.w, "_finish", side_effect=OSError), self.assertRaises(OSError):
            with self.w.batch():
                self.w.regrow()
                self.w.join("Cy")
        reopened = World(self.root)
        self.assertEqual([c["ref"] for c in reopened.campsites()], ["Cy"])
        self.assertFalse(reopened.current())


class FreshStart(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.save = self.dir / "local"
        self.save.mkdir()
        (self.save / "issues.json").write_text("[]")
        self.roster = self.dir / "residents.json"
        self.roster.write_text("[]")

    def test_an_older_forest_is_archived_once_with_its_residents(self):
        archive = fresh_start(self.save, "2026-12-22", along=[self.roster])
        self.assertTrue((archive / "local" / "issues.json").exists())
        self.assertTrue((archive / "residents.json").exists())
        self.assertFalse(self.roster.exists())
        self.assertEqual([p.name for p in self.save.iterdir()], ["epoch"])
        (self.save / "issues.json").write_text("[]")
        self.assertIsNone(fresh_start(self.save, "2026-12-22", along=[self.roster]))
        self.assertTrue((self.save / "issues.json").exists())

    def test_a_rollback_never_empties_a_newer_forest(self):
        (self.save / "epoch").write_text("2027-01-01")
        self.assertIsNone(fresh_start(self.save, "2026-12-22"))
        self.assertTrue((self.save / "issues.json").exists())

    def test_an_empty_save_only_learns_its_epoch(self):
        empty = self.dir / "new"
        self.assertIsNone(fresh_start(empty, "2026-12-22"))
        self.assertEqual((empty / "epoch").read_text(), "2026-12-22")
        self.assertFalse((self.dir / "backups").exists())

    def test_a_save_another_server_holds_is_left_alone(self):
        lock = claim_save(self.save)
        try:
            with self.assertRaises(RuntimeError):
                fresh_start(self.save, "2026-12-22")
        finally:
            import os
            os.close(lock)
        self.assertTrue((self.save / "issues.json").exists())
