"""Campsite rules, isolated drafts and restart recovery."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import actions
import chronicle
from world import AURORA_SECONDS, COLD_SECONDS, EMBERS_SECONDS, ESCAPED, aurora, danger, filename, look, KINDLING_SECONDS, WOOD_SECONDS, CannotTend, World, check, claim_save, fire, fresh_start, logs
from fixtures import LIGHT, execute, plan


class Forest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = World(Path(tmp.name))
        for player in ("Ana", "Bo", "Cy", "Di"):
            self.w.join(player)

    def left(self, name, seconds=COLD_SECONDS):
        """The campsite as the next visitor finds it, this long after its fire was last fed."""
        self.w.settle(self.w.named(name)["fed"] + seconds)
        return self.w.named(name)

    def test_expiry_during_a_draft_prevents_installation(self):
        execute(self.w, plan("pine campsite", *LIGHT))
        end = self.w.of("Ana")["fed"] + COLD_SECONDS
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

    def test_untitled_legacy_fire_ends_once_under_its_public_name(self):
        execute(self.w, plan("pine campsite", *LIGHT))
        self.w.join("Pine Campsite")
        here = self.w.of("Ana")
        del here["title"], here["ref"]
        here["owner"] = "private account"
        self.w.keep(here)
        public = self.w.named(here["name"])
        self.assertNotEqual(public["ref"], "Pine Campsite")
        self.w.settle(here["fed"] + COLD_SECONDS)
        ending = self.w.over()
        self.assertEqual(ending["place"], public["ref"])
        self.assertEqual(ending["title"], public["title"])
        self.assertNotIn("private account", json.dumps(ending))
        reopened = World(self.w.root)
        reopened.settle(here["fed"] + 2 * COLD_SECONDS)
        self.assertEqual(reopened.over(), ending)
        self.assertEqual(sum("stood" in i for i in reopened.issues), 1)

    def test_dousing_and_relighting_on_the_same_tick(self):
        with patch("time.time", return_value=self.w.of("Ana")["since"]):
            execute(self.w, plan("pine campsite", *LIGHT))
            execute(self.w, plan("pine campsite", ("douse", "fire")))
            turn = plan("pine campsite", *LIGHT[:2])
            execute(self.w, turn)
            change = actions.Change.recorded(turn)
            self.assertTrue(change.rekindled)
            self.assertFalse(change.doused)
            here = self.w.of("Ana")
            self.assertEqual((fire(here), logs(here)), ("kindling", 2))
            self.assertNotIn("live", here)

    def test_a_fire_left_to_burn_out_ends_the_forest_at_once(self):
        execute(self.w, plan("pine campsite", *LIGHT, ("tint", "gold")))
        lit = self.w.named("pine campsite")["fed"]
        self.w.settle(lit + COLD_SECONDS - 1)
        self.assertFalse(self.w.over())
        here = self.left("pine campsite")
        ending = self.w.over()
        first = min(c["since"] for c in self.w.campsites())
        self.assertEqual((ending["caught"], ending["campsite"], ending["places"], ending["said"]), (ESCAPED.format("at Ana"), "pine campsite", 4, None))
        self.assertAlmostEqual(ending["stood"], lit + COLD_SECONDS - first)
        # Nothing in the campsite burns. The forest does.
        self.assertEqual((here["things"], here["lichen"]), (["fire pit"], "gold"))
        self.w.settle(lit + 99 * COLD_SECONDS)
        self.assertEqual(sum("stood" in i for i in self.w.issues), 1)

    def test_a_fire_fed_or_put_out_ends_nothing(self):
        execute(self.w, plan("pine campsite", *LIGHT))
        with patch("time.time", return_value=self.w.named("pine campsite")["fed"] + COLD_SECONDS - 1):
            execute(self.w, plan("pine campsite", ("add", "log")))
        self.left("pine campsite", COLD_SECONDS - 1)
        with patch("time.time", return_value=self.w.named("pine campsite")["fed"] + 60):
            doused = plan("pine campsite", ("douse", "fire"))
            execute(self.w, doused)
        self.assertEqual(chronicle.passage(doused, actions.Change.recorded(doused)), "Someone put out the fire.")
        here = self.left("pine campsite", 9 * COLD_SECONDS)
        self.assertEqual((fire(here, here["fed"] + COLD_SECONDS), self.w.over()), ("cold", None))

    def test_kindling_that_never_caught_is_no_fire(self):
        execute(self.w, plan("pine campsite", ("add", "kindling")))
        here = self.w.named("pine campsite")
        self.assertEqual((here["things"], here["laid"], fire(here)), (["fire pit"], True, None))

    def test_kindling_alone_burns_out_harmlessly(self):
        execute(self.w, plan("pine campsite", ("add", "kindling"), ("spark", "fire")))
        here = self.w.named("pine campsite")
        self.assertEqual((fire(here), logs(here), "live" in here), ("kindling", 3, False))
        self.assertEqual(fire(here, here["kindled"] + KINDLING_SECONDS), "cold")
        self.w.settle(here["kindled"] + 10 * COLD_SECONDS)
        self.assertFalse(self.w.over())
        # The kindling is spent: another fire needs more before a spark will catch.
        with self.assertRaisesRegex(CannotTend, "Nothing here to catch"):
            actions.resolve(here, plan("pine campsite", ("spark", "fire"))["steps"], here["kindled"] + KINDLING_SECONDS)

    def test_danger_builds_only_while_an_unfed_fire_heads_for_the_trees(self):
        execute(self.w, plan("pine campsite", ("add", "kindling"), ("spark", "fire"), ("add", "log")))
        here = self.w.named("pine campsite")
        fed, span = here["fed"], COLD_SECONDS - EMBERS_SECONDS
        self.assertEqual([danger(here, fed + t) for t in (60, EMBERS_SECONDS - 1)], [None, None])
        self.assertEqual([danger(here, fed + EMBERS_SECONDS + f * span) for f in (0, .5)], [0, .5])
        self.assertAlmostEqual(danger(here, fed + COLD_SECONDS - 1), 1 - 1 / span)
        # Put out, it is safe at once, though the same embers would have been dangerous.
        execute(self.w, plan("pine campsite", ("douse", "fire")))
        self.assertIsNone(danger(self.w.named("pine campsite"), fed + EMBERS_SECONDS + 60))

    def test_wood_falls_slower_than_a_fire_burns(self):
        # A new campsite has three logs lying around. Making fire burns one, and each log added another.
        execute(self.w, plan("pine campsite", *LIGHT, ("add", "log"), ("add", "log")))
        here = self.w.named("pine campsite")
        lit = here["fed"]
        self.assertEqual(logs(here, lit), 0)
        with self.assertRaisesRegex(CannotTend, "no dry wood"):
            actions.resolve(here, plan("pine campsite", ("add", "log"))["steps"], lit + 60)
        # One log falls in the time a fire burns twice over. Until then, a cold fire cannot be made again.
        make = plan("pine campsite", *LIGHT)["steps"]
        with self.assertRaisesRegex(CannotTend, "no dry wood"):
            actions.resolve(here, make, lit + WOOD_SECONDS - 1)
        again = actions.resolve(here, make, lit + WOOD_SECONDS)
        self.assertEqual((again["fed"], logs(again, lit + WOOD_SECONDS)), (lit + WOOD_SECONDS, 0))
        self.assertEqual(logs(here, lit + 9 * WOOD_SECONDS), 3)

    def test_older_saves_are_read_without_loose_fires_or_gifts(self):
        path = self.w.root / "campsites" / "pine-campsite.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text()), loose={"since": 1, "reached": 0},
                                        scorched={"at": 1, "took": ["tent"]}, quenched=1, delivery={"source": "Bo"},
                                        logs=2, sign={"to": "Bo"}, mist=True)))
        self.assertFalse({"loose", "scorched", "quenched", "delivery", "logs", "sign", "mist"} & World(self.w.root).named("pine campsite").keys())

    def test_a_campsite_is_made_where_its_maker_pointed(self):
        self.assertEqual(self.w.join("Eve", [40.4, -120])["spot"], [40, -120])
        # A name already taken leads to the same place, wherever the newcomer points.
        self.assertEqual(self.w.join("eve", [0, 0])["spot"], [40, -120])
        for nowhere in ([999, 0], [1], "here", [float("nan"), 0], None):
            self.assertNotIn("spot", self.w.join(f"Far {nowhere}"[:20].replace("[", "").replace("]", "").replace(",", ""), nowhere))
        self.assertEqual(World(self.w.root).named(self.w.find("Eve")["name"])["spot"], [40, -120])

    def test_a_fire_from_before_these_rules_takes_nothing(self):
        old = dict(self.w.named("pine campsite"), things=["fire pit"], fed=1.0)
        self.w.keep(old)
        self.w.settle()
        self.assertFalse(self.w.over())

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

    def test_campsites_from_older_forests_are_read_without_what_was_retired(self):
        self.assertEqual({tuple(c["things"]) for c in self.w.campsites()}, {()})
        issue = plan("pine campsite", *LIGHT)
        execute(self.w, issue)
        # An older save: the campsite and its turn still name brush, stones, a bench, a woodpile and a sign.
        path = self.w.root / "campsites" / "pine-campsite.json"
        older = ["brush", "stones", "bench", "log pile", "sign"]
        path.write_text(json.dumps(dict(json.loads(path.read_text()), things=[*older, "fire pit"])))
        issue.update(before=older, after=[*older, "fire pit"])
        self.w.save()
        reopened = World(self.w.root)
        self.assertEqual(reopened.named("pine campsite")["things"], ["fire pit"])
        self.assertTrue(reopened.undo(reopened.issues[-1]))
        self.assertEqual(reopened.named("pine campsite")["things"], [])

    def test_a_save_from_before_campsites_opens_where_it_left_off(self):
        issue = plan("pine campsite", *LIGHT)
        execute(self.w, issue)
        chronicle.remember(self.w, self.w.named("pine campsite"), "ember at {P}", "ember", "make fire", {}, None, False)
        root = self.w.root
        # The older layout: a clearings/ folder, and turns and lessons that name their "clearing".
        (root / "campsites").rename(root / "clearings")
        for name in ("issues.json", "lessons.json"):
            rows = json.loads((root / name).read_text())
            (root / name).write_text(json.dumps([{("clearing" if k == "campsite" else k): v for k, v in r.items()} for r in rows]))
        # A journal left by a crash names the old folder.
        cy = json.loads((root / "clearings" / "pine-campsite.json").read_text())
        (root / "pending.json").write_text(json.dumps({"clearings/pine-campsite.json": dict(cy, lichen="gold")}))
        reopened = World(root)
        self.assertFalse((root / "clearings").exists())
        self.assertEqual(reopened.named("pine campsite")["lichen"], "gold")
        self.assertEqual(reopened.issues[-1]["campsite"], "pine campsite")
        self.assertEqual(reopened.lessons[-1]["campsite"], "pine campsite")

    def test_campsite_title_survives_build_undo_and_restart(self):
        before = self.w.of("Ana")
        self.assertEqual(self.w.name_campsite("Ana", "  E\u0301toile   &  Pine "), "Étoile & Pine")
        for name in ("", "éTOILE & pine", "x" * 29, "<svg>", "hi\u202e", "...."):
            with self.assertRaises(ValueError):
                self.w.name_campsite("Bo", name)
        self.assertFalse(self.w.failed)
        self.assertEqual(self.w.of("Bo")["title"], "Bo")
        self.assertEqual(self.w.of("Ana"), dict(before, title="Étoile & Pine", aliases=["Ana"]))
        self.assertFalse(self.w.issues)
        issue = plan(before["name"], *LIGHT)
        self.assertFalse(execute(self.w, issue))
        self.w.name_campsite("Ana", "Star Hollow")
        self.w.undo(issue)
        self.assertEqual(World(self.w.root).of("Ana"), dict(before, title="Star Hollow", aliases=["Étoile & Pine", "Ana"]))
        self.assertEqual(self.w.of("Bo")["name"], "birch campsite")

    def test_title_belongs_to_one_forest(self):
        self.w.name_campsite("Ana", "Ash")
        ending = plan("pine campsite", *LIGHT)
        execute(self.w, ending)
        self.w.update(ending, stood=60.0)
        self.w.regrow()
        self.assertEqual(self.w.join("Bo")["title"], "Bo")
        self.assertEqual(self.w.name_campsite("Bo", "Ash"), "Ash")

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
        def rename(_, draft):
            self.w.name_campsite("Ana", "Auburn")
            return dict(draft, things=["fire pit"])
        self.assertTrue(self.w.build(issue, rename))
        self.assertEqual(self.w.find("Auburn")["things"], [])
        self.assertEqual(self.w.named("birch campsite")["things"], [])

    def test_only_fire_is_made_here(self):
        prior = {"things": []}
        self.assertFalse(check(prior, dict(prior, things=["fire pit"])))
        for retired in ("sign", "log pile", "bench"):
            self.assertIn(f"unknown thing {retired!r}", check(prior, dict(prior, things=[retired])))
        self.assertTrue(check(prior, dict(prior, logs=2)))

    def test_the_forest_has_no_end(self):
        for n in range(100): self.w.join(f"p{n}")
        self.assertEqual(len({c["name"] for c in self.w.campsites()}), 104); self.assertTrue(self.w.free())

    def test_what_is_read_is_what_is_on_disk(self):
        self.w.join("Agent 1"); self.w.campsites()[0]["things"].append("fire pit")  # a reader's copy is its own
        self.assertEqual(World(self.w.root).campsites(), self.w.campsites()); self.assertNotIn("agent", self.w.of("Agent 1"))

    def test_tending_and_return(self):
        name = "pine campsite"
        execute(self.w, plan(name, *LIGHT))
        c = self.w.named(name)
        for age, stage in [(0,"kindling"), (299,"kindling"), (300,"blazing"), (1799,"blazing"), (1800,"burning"),
                           (2699,"burning"), (2700,"embers"), (3599,"embers"), (3600,"cold"), (86400,"cold")]:
            self.assertEqual(fire(c, c["fed"] + age), stage)
        self.assertEqual(logs(c), 2)
        for left in (1, 0):
            issue = plan(name, ("add", "log"))
            before = self.w.named(name)
            self.assertFalse(execute(self.w, issue))
            after = self.w.named(name)
            self.assertEqual(after["tended"], 3 - left)  # the fire's first log, then these
            self.assertEqual(logs(after), left)
            # Feeding a new fire leaves it catching: kindling lasts from when it was lit.
            self.assertEqual(fire(after), "kindling")
            self.assertEqual(fire(after, after["kindled"] + 300), "blazing")
        self.w.undo(issue)
        self.assertEqual(self.w.named(name), before)
        self.assertEqual(World(self.w.root).named(name), before)

    def test_the_spirits_colour_does_not_change_the_fire(self):
        name = "pine campsite"
        execute(self.w, plan(name, *LIGHT, ("add", "log")))
        before = self.w.named(name)
        issue = plan(name, ("tint", "gold"))
        self.assertFalse(execute(self.w, issue))
        self.assertEqual(World(self.w.root).named(name), dict(before, lichen="gold"))
        self.w.undo(issue)
        self.assertEqual(self.w.named(name), before)

    def test_the_skys_answer_lasts_an_hour_and_an_older_aurora_is_gone(self):
        here = {"things": [], "northern": {"color": "rust", "until": 100 + AURORA_SECONDS}}
        self.assertEqual((aurora(here, 100), aurora(here, 100 + AURORA_SECONDS), aurora({"things": []}, 100)), ("rust", None, None))
        self.assertIn("aurora ripples", look({"terrain": "pines", **here, "northern": {"color": "rust", "until": 9e18}}))
        # A called aurora from an older forest is not carried into this one.
        name = "pine campsite"
        execute(self.w, plan(name, *LIGHT))
        path = self.w.root / "campsites" / filename(name)
        path.write_text(json.dumps(dict(json.loads(path.read_text()), aurora=True)))
        self.assertNotIn("aurora", World(self.w.root).named(name))

    def test_undo(self):
        issue = plan("birch campsite", *LIGHT)
        execute(self.w, issue)
        self.assertTrue(self.w.undo(issue))
        self.assertEqual(self.w.named("birch campsite")["things"], [])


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
        reopened.undo(restored)
        self.assertNotIn("aurora", World(self.root).of("Ana"))

    def test_interrupted_worker_is_not_replayed(self):
        for status in ("open", "building"):
            self.w.add_issue(dict(plan("pine campsite", ("build", "aurora")), status=status))
        reopened = World(self.root)
        self.assertNotIn("aurora", reopened.of("Ana"))
        for i in reopened.current():
            self.assertEqual(i["status"], "refused")
            self.assertTrue(i["line"] and i["interrupted"])

    def test_opening_an_old_place_requires_no_player_record(self):
        c = self.w.of("Ana")
        c.pop("ref")
        c.update(owner="Past keeper", title="Quiet Bend")
        self.w.keep(c)
        old = World(self.root)
        self.assertNotIn("owner", old.find("quiet bend"))
        old.name_campsite("Quiet Bend", "Moon Bend")
        self.assertEqual(World(self.root).find("quiet bend")["title"], "Moon Bend")
        self.assertFalse((self.root / "keys.json").exists())
        self.assertFalse((self.root / "players.json").exists())

    def test_unnamed_place_does_not_take_an_existing_title(self):
        c = self.w.of("Ana")
        c.pop("ref")
        c.pop("title")
        self.w.keep(dict(c, owner="A former keeper"))
        self.w.join("Birch")
        self.w.name_campsite("Birch", "Moon Bend")
        self.w.keep(dict(self.w.of("Birch"), aliases=["Pine Campsite"]))
        old = World(self.root)
        self.assertEqual(old.find("pine campsite")["name"], "birch campsite")
        self.assertEqual(old.find("pine campsite 2")["name"], "pine campsite")
        self.assertNotIn("owner", old.find("pine campsite 2"))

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
