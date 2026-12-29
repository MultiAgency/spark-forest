"""Lesson reviews and approval with a small offline vocabulary."""
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from world import COLD_SECONDS, World, fire, logs

# Keep the kernel-free import local to these tests. The integration suite
# imports game with the real Spark engine in the same Python process.
with patch.dict(sys.modules, spark=Mock()):
    import game


class Teaching(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.world = World(Path(root))
        self.enterContext(patch.object(game, "WORLD", self.world))
        self.enterContext(patch.object(game, "start_action", game.work))
        game.enter("Fern")
        here = self.world.of("Fern")

        # Only the kernel's reads and publication are simulated. Dialogue
        # still splits the steps, checks the reading and commits the trial.
        actions = {
            "add kindling at {P}": {"tool": "add", "thing": "kindling"},
            "spark at {P}": {"tool": "spark", "thing": "fire"},
            "add log at {P}": {"tool": "add", "thing": "log"},
            "turn silver at {P}": {"tool": "tint", "thing": "silver"},
        }
        lessons = {}

        def read(text, player, apply):
            form = game.portable(text, here)
            if form not in actions and form not in lessons:
                return {"status": "unread"}
            phrase = {"form": form, "by": player} if form in lessons else None
            steps = [dict(actions[part], place=here["name"]) for part in lessons.get(form, [form])]
            return dict(status="steps", steps=steps, used=[form] if phrase else [], phrase=phrase)

        def confirm(form, body, player, *, verify):
            lessons[form] = body
            return verify(form)

        spark = Mock(read=read, confirm=confirm)
        spark.known.return_value = []
        spark.validate.return_value = []
        spark.wary.return_value = None
        self.enterContext(patch.object(game, "SPARK", spark, create=True))

    def move(self, action, **body):
        return game.Dialogue("Fern").respond(action, body)

    def test_entry_settles_before_returning_or_creating_a_campsite(self):
        for title in ("Fern", "Birch"):
            here = self.world.of("Fern")
            here.update(things=["fire pit"], fed=here["since"], live=True)
            self.world.keep(here)
            with patch("time.time", return_value=here["fed"] + COLD_SECONDS):
                entry = game.enter(title)
                self.assertTrue(entry["created"])
                self.assertIsNone(self.world.over())
                self.assertEqual([c["title"] for c in self.world.campsites()], [title])
                self.assertEqual(self.world.of(title)["things"], [])
                again = game.enter(title)
                self.assertFalse(again["created"])
                self.assertEqual(again["mark"], entry["mark"])
        self.assertEqual(sum(bool(i.get("regrown")) for i in self.world.issues), 2)

    def test_queued_turn_cannot_merge_after_another_campsite_expires(self):
        other = self.world.join("Birch")
        other.update(things=["fire pit"], fed=other["since"], live=True)
        self.world.keep(other)
        before = self.world.of("Fern")
        with patch.object(game, "start_action") as queue:
            self.move("say", text="add kindling")
        turn, = queue.call_args.args
        with patch("time.time", return_value=other["fed"] + COLD_SECONDS):
            game.work(turn)
            self.assertEqual(self.world.over()["place"], "Birch")
            self.assertEqual(turn["status"], "refused")
            self.assertEqual(self.world.of("Fern"), before)

    def check_expired_undo(self, tool, thing):
        here = self.world.of("Fern")
        here.update(things=["fire pit"], fed=here["since"], live=True)
        self.world.keep(here)
        end = here["fed"] + COLD_SECONDS
        talk = game.Dialogue("Fern")
        with patch("time.time", return_value=end - 1) as clock:
            got = dict(steps=[dict(tool=tool, thing=thing)], parts=[tool], phrase=None, used=[])
            answer = talk._submit(here, tool, "input", got)
            turn = game.last("Fern")
            self.assertEqual(game.forest("Fern")["last"]["undoable"], answer["issue"])
            after = self.world.of("Fern")
            clock.return_value = end
            self.assertIsNone(game.forest("Fern")["last"]["undoable"])
            self.assertTrue(talk.undo(answer["issue"], answer["undo"])["stale"])
            self.assertFalse(self.world.undo(turn))
            reopened = World(self.world.root)
            self.assertEqual(reopened.of("Fern"), after)
            self.assertIsNone(reopened.over())

    def test_undo_a_log_cannot_restore_an_expired_fire(self):
        self.check_expired_undo("add", "log")

    def test_undo_douse_cannot_restore_an_expired_fire(self):
        self.check_expired_undo("douse", "fire")

    def test_direct_lesson_waits_for_confirmation(self):
        review = self.move("say", text="silverveil means add kindling, then spark, then turn silver")
        self.assertTrue(review["confirm"])
        self.assertIn("add kindling, then spark, then turn silver", review["reply"])
        self.assertFalse(self.world.lessons)
        self.assertFalse(self.world.issues)
        self.assertTrue(self.move("confirm", **review)["learned"])
        self.assertEqual(self.world.of("Fern")["lichen"], "silver")
        self.assertEqual(game.last("Fern")["spoken"], "silverveil")

    def test_naming_recent_actions_remembers_without_replaying(self):
        for words in ("add kindling", "spark", "turn silver"):
            self.move("say", text=words)
        review = self.move("say", text="Call that sparklet")
        self.assertTrue(review["confirm"])
        self.assertEqual(review["definition"], "add kindling, then spark, then turn silver")
        self.assertEqual(review["question"]["memory"], 3)
        self.assertTrue(self.move("confirm", **review)["learned"])
        self.assertEqual(self.world.lessons[0]["words"], "sparklet")
        self.assertEqual(len(self.world.issues), 3)

    def test_a_visitor_may_go_by_any_name(self):
        def by(name, action, **body):
            return game.Dialogue("Fern", visitor=name).respond(action, body)
        for name in ("lichen spirit", "The Forest", "an agent", "Someone", " ", "x" * 29):
            self.assertTrue(by(name, "say", text="add kindling")["failed"], name)
        self.assertFalse(self.world.issues)
        by("  Wren  ", "say", text="add kindling")
        turn = game.last("Fern")
        self.assertEqual(turn["visitor"], "Wren")
        self.assertEqual(game.chronicle.passage(turn), "Wren added kindling.")
        review = by("Wren", "say", text="silverveil means spark, then turn silver")
        self.assertTrue(by("Wren", "confirm", **review)["learned"])
        self.assertEqual(self.world.lessons[-1]["visitor"], "Wren")
        # Nobody gave a name: the turn says so plainly, and the kernel hears a visitor to the place.
        self.move("say", text="add log")
        anonymous = game.last("Fern")
        self.assertEqual(anonymous["steps"][0]["tool"], "add")
        self.assertNotIn("visitor", anonymous)
        self.assertEqual(game.chronicle.who(anonymous, "a visitor to Fern"), "a visitor to Fern")
        self.assertEqual(game.chronicle.who(dict(anonymous, agent=True, visitor="Brook")), "Brook (an agent)")

    def test_no_undo_is_offered_for_things_older_forests_had(self):
        here = self.world.of("Fern")
        issue = self.world.add_issue({"campsite": here["name"], "steps": [{"tool": "clear", "thing": "tent"}], "status": "merged",
                                      "before": ["tent"], "after": [], "hearth_before": {}, "hearth_after": {}, "at": here["since"]})
        self.assertTrue(game.Change.recorded(issue))
        self.assertIsNone(game.forest("Fern")["last"]["undoable"])

    def test_turning_down_a_name_for_recent_steps_guesses_instead(self):
        for words in ("add kindling", "spark"):
            self.move("say", text=words)
        offer = self.move("say", text="glimmerwick")
        self.assertEqual((offer["definition"], offer["question"]["memory"]), ("add kindling, then spark", 2))
        guess = self.move("guess", question=offer["question"], tried=[])
        self.assertTrue(guess["confirm"])
        self.assertNotIn("memory", guess["question"])
        self.assertIn("try it here", guess["reply"])

    def test_guess_only_lights_the_fire_after_confirmation(self):
        # "light a fire" is no built-in sentence: the first thing anyone teaches is how.
        question = self.move("say", text="light a fire")
        review = self.move("guess", question=question["question"])
        self.assertTrue(review["guess"])
        self.assertTrue(review["confirm"])
        self.assertEqual(review["definition"], "add kindling, then spark")
        self.assertFalse(self.world.issues)
        self.assertFalse(self.world.lessons)
        self.assertTrue(self.move("confirm", **review)["learned"])
        self.assertEqual(game.last("Fern")["outcome"], "changed")
        here = self.world.of("Fern")
        # Kindling and a spark cost no wood.
        self.assertEqual((fire(here), logs(here)), ("kindling", 3))

    def test_a_guess_never_spends_wood(self):
        here = self.world.of("Fern")
        with patch("world.time.time", return_value=here["since"] + 10):
            here.update(things=["fire pit"], kindled=here["since"])
            for words in ("logwhisper", "warm the log", "glimmerwick"):
                tried = game.guesses(words, here, [])
                self.assertTrue(tried)
                self.assertNotIn("add log", tried)

    def test_discovery_lesson_relights_a_cold_pit(self):
        here = self.world.of("Fern")
        here.update(things=["fire pit"], fed=here["since"] - COLD_SECONDS)
        self.world.keep(here)
        teacher = game.Dialogue("Fern")
        self.assertTrue(teacher.say("wake the coals")["ask"])
        review = teacher.teach("add kindling, then spark")
        self.assertTrue(review["confirm"])
        self.assertEqual(fire(self.world.of("Fern")), "cold")
        self.assertTrue(teacher.confirm(review["proposal"])["learned"])
        self.assertEqual(game.last("Fern")["outcome"], "changed")
        self.assertEqual(fire(self.world.of("Fern")), "kindling")
