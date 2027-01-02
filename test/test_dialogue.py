"""Lesson reviews and approval with a small offline vocabulary."""
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from world import LOOSE_SECONDS, World, fire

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
            "light a fire at {P}": {"tool": "spark", "thing": "fire"},
            "put out the fire at {P}": {"tool": "douse", "thing": "fire"},
            "turn silver at {P}": {"tool": "tint", "thing": "silver"},
        }
        lessons = {"spark at {P}": ["light a fire at {P}"]}

        def read(text, player, apply):
            form = game.portable(text, here)
            if form not in actions and form not in lessons:
                return {"status": "unread"}
            phrase = {"form": form, "by": player} if form in lessons else None
            def leaves(part): return [step for each in lessons[part] for step in leaves(each)] if part in lessons else [actions[part]]
            steps = [dict(step, place=here["name"]) for step in leaves(form)]
            return dict(status="steps", steps=steps, used=[form] if phrase else [], phrase=phrase)

        def confirm(form, body, player, *, verify):
            lessons[form] = body
            return verify(form)

        spark = Mock(read=read, confirm=confirm)
        spark.known.return_value = spark.words.return_value = []
        spark.validate.return_value = spark.rows.return_value = []
        spark.wary.return_value = None
        spark.ask.return_value = []
        spark.phrase = lambda form: {"form": form}
        self.enterContext(patch.object(game, "SPARK", spark, create=True))

    def move(self, action, **body):
        return game.Dialogue("Fern").respond(action, body)

    def test_entry_settles_before_returning_or_creating_a_campsite(self):
        for title in ("Fern", "Birch"):
            here = self.world.of("Fern")
            here.update(things=["fire pit"], kindled=here["since"])
            self.world.keep(here)
            with patch("time.time", return_value=here["kindled"] + LOOSE_SECONDS):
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
        other.update(things=["fire pit"], kindled=other["since"])
        self.world.keep(other)
        before = self.world.of("Fern")
        with patch.object(game, "start_action") as queue:
            self.move("say", text="spark")
        turn, = queue.call_args.args
        with patch("time.time", return_value=other["kindled"] + LOOSE_SECONDS):
            game.work(turn)
            self.assertEqual(self.world.over()["place"], "Birch")
            self.assertEqual(turn["status"], "refused")
            self.assertEqual(self.world.of("Fern"), before)

    def test_direct_lesson_waits_for_confirmation(self):
        review = self.move("say", text="silverveil means light a fire, then turn silver")
        self.assertTrue(review["confirm"])
        self.assertIn("light a fire, then turn silver", review["reply"])
        self.assertFalse(self.world.lessons)
        self.assertFalse(self.world.issues)
        self.assertTrue(self.move("confirm", **review)["learned"])
        self.assertEqual(self.world.of("Fern")["lichen"], "silver")
        self.assertEqual(game.last("Fern")["spoken"], "silverveil")

    def test_a_name_for_something_unseen_asks_what_it_should_do(self):
        self.move("say", text="spark")
        for words in ("Call that sparklet", "Let's call that sparklet"):
            self.enterContext(patch.object(game, "may_put_out", return_value=False))
            asked = self.move("say", text=words)
            self.assertTrue(asked["ask"], asked)
            self.assertEqual(asked["question"]["words"], "sparklet")
        self.assertFalse(self.world.lessons)
        self.assertEqual(len(self.world.issues), 1)

    def test_a_touch_settles_a_fire_and_leaves_no_trace(self):
        self.assertEqual(self.move("touch"), {"reply": "The fire is out."})
        self.move("say", text="spark")
        lit = self.world.of("Fern")["kindled"]
        with patch("time.time", return_value=lit + LOOSE_SECONDS - 1):
            before = game.forest("Fern")
            self.assertTrue(before["campsites"][0]["sparks"])
            # Nothing else at the fire looks after it.
            self.move("listen"); self.move("say", text="hello"); self.move("say", text="spark")
            self.assertIsNotNone(game.danger(self.world.of("Fern")))
            told = game.forest("Fern")["last"], len(self.world.issues)
            self.assertEqual(self.move("touch"), {"reply": "The fire settles."})
            after = game.forest("Fern")
            self.assertEqual((after["last"], len(self.world.issues)), told)
            self.assertEqual((after["campsites"][0]["fire"], after["urgencies"]), ("burning", [None]))
            self.assertNotIn("sparks", after["campsites"][0])

    def test_a_campsite_keeps_its_first_name(self):
        self.move("say", text="spark")
        for words in ("call this place Moss", "Rename our campsite", "name my place fern"):
            self.assertEqual(self.move("say", text=words), {"reply": "A place keeps its first name."})
        self.assertEqual(self.world.of("Fern")["title"], "Fern")

    def test_words_that_name_a_color_are_never_offered_as_putting_out(self):
        self.move("say", text="spark")
        for words in ("glow like a rose", "ember", "so much smoke"):
            with self.subTest(words):
                asked = self.move("say", text=words)
                self.assertEqual(asked.get("definition"), None if game.names_color(words) else "put out the fire")
        self.assertTrue(game.names_color("glow like a rose"))
        # “Make it silver” is a plain way to ask for a color, so it only wants a word.
        asked = self.move("say", text="make it silver")
        self.assertEqual((asked["definition"], asked["unnamed"]), ("turn silver", True))

    def test_a_visitor_may_go_by_any_name(self):
        def by(name, action, **body):
            return game.Dialogue("Fern", visitor=name).respond(action, body)
        for name in ("lichen spirit", "The Forest", "an agent", "Someone", " ", "x" * 29):
            self.assertTrue(by(name, "say", text="spark")["failed"], name)
        self.assertFalse(self.world.issues)
        by("  Wren  ", "say", text="spark")
        turn = game.last("Fern")
        self.assertEqual(turn["visitor"], "Wren")
        self.assertEqual(game.chronicle.passage(turn), "Wren sparked the fire.")
        review = by("Wren", "say", text="silverveil means spark, then turn silver")
        self.assertTrue(by("Wren", "confirm", **review)["learned"])
        self.assertEqual(self.world.lessons[-1]["visitor"], "Wren")
        # Nobody gave a name: the turn says so plainly, and the kernel hears a visitor to the place.
        self.move("confirm", **self.move("say", text="hush means put out the fire"), try_now=False)
        self.move("say", text="hush")
        anonymous = game.last("Fern")
        self.assertEqual(anonymous["steps"][0]["tool"], "douse")
        self.assertNotIn("visitor", anonymous)
        self.assertEqual(game.chronicle.who(anonymous, "a visitor to Fern"), "a visitor to Fern")
        self.assertEqual(game.chronicle.who(dict(anonymous, agent=True, visitor="Brook")), "Brook (an agent)")

    def test_the_spirit_never_makes_up_a_meaning(self):
        self.move("say", text="spark")
        # Beside a fire, new words are offered as ones that put it out. Without that question, they are only asked about.
        self.enterContext(patch.object(game, "may_put_out", return_value=False))
        with self.assertRaisesRegex(ValueError, "Unknown move"):
            self.move("guess")
        for words in ("make it rain", "tell me a story", "sit by the fire"):
            asked = self.move("say", text=words)
            self.assertTrue(asked["ask"])
            self.assertNotIn("definition", asked)
        self.assertFalse(self.world.lessons)

    def test_nobody_answers_while_the_fire_is_out(self):
        for words in ("hello", "moonrise", "turn silver", "What can I do?", "help", "where am I", "what do I do?"):
            self.assertEqual(self.move("say", text=words), {"reply": "One word is scratched into the bark: “spark”."})
        # The meaning of the first word leads to it.
        self.assertEqual(self.move("say", text="light a fire")["reply"], "There’s a word for that: “spark”.")
        # A fire brings the spirit out. When it goes out, nobody is there again.
        self.move("say", text="spark")
        self.assertIn("footsteps", self.move("say", text="hello")["reply"])
        self.move("confirm", **self.move("say", text="hush"))
        self.assertIsNone(fire(self.world.of("Fern")))
        self.assertEqual(self.move("say", text="hello"), {"reply": "One word is scratched into the bark: “spark”."})

    def test_a_meaning_waits_for_its_word(self):
        self.move("say", text="spark")
        turns = len(self.world.issues)
        asked = self.move("say", text="Turn silver.")
        self.assertTrue(asked["name_needed"] and asked["unnamed"])
        self.assertEqual(asked["definition"], "turn silver")
        # One part that is only a meaning leaves the whole request waiting.
        self.assertTrue(self.move("say", text="spark, then turn silver")["unnamed"])
        self.assertEqual(len(self.world.issues), turns)
        named = self.move("invent", text="moonrise")
        review = self.move("teach", question=named["question"], text=asked["definition"])
        self.assertTrue(self.move("confirm", **review)["learned"])
        self.assertEqual(self.world.of("Fern")["lichen"], "silver")
        self.assertEqual(self.move("say", text="turn silver")["reply"], "There’s a word for that: “moonrise”.")

    def test_the_first_word_stays_as_it_is(self):
        for lesson in ("spark means turn silver", "spark means put out the fire"):
            self.assertTrue(self.move("say", text=lesson)["name_needed"])
        self.assertFalse(self.world.lessons)
        self.move("say", text="spark")
        self.assertEqual(fire(self.world.of("Fern")), "burning")

    def test_a_lesson_can_light_a_fire_that_went_out(self):
        here = self.world.of("Fern")
        here.update(things=["fire pit"], kindled=here["since"], out=here["since"])
        self.world.keep(here)
        teacher = game.Dialogue("Fern")
        review = teacher.say("wake the coals means light a fire")
        self.assertTrue(review["confirm"])
        self.assertEqual(fire(self.world.of("Fern")), None)
        self.assertTrue(teacher.confirm(review["proposal"])["learned"])
        self.assertEqual(game.last("Fern")["outcome"], "changed")
        self.assertEqual(fire(self.world.of("Fern")), "burning")
