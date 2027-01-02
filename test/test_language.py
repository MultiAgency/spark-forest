"""Player language and the pinned kernel version."""
import runpy
import unittest
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from unittest.mock import patch
import language
import world


class Language(unittest.TestCase):
    meadow = {"terrain": "meadow", "name": "far meadow"}

    def test_a_hint_is_given_only_when_someone_asks(self):
        for words in ("Ideas", "Any ideas?", "What can we do?"):
            self.assertEqual(language.conversation(words), "You could try “spark”.")
        self.assertIn("spark means light a fire", language.conversation("How do I make a spell?"))
        self.assertIsNone(language.conversation("bright ideas"))

    def test_each_effect_has_one_plain_meaning(self):
        steps = [{"tool": "spark", "thing": "fire"}, {"tool": "douse", "thing": "fire"}, {"tool": "tint", "thing": "silver"}]
        self.assertEqual(language.describe(steps), "light a fire, then put out the fire, then turn silver")
        # Every other way to say it is left for someone to teach.
        for words in ("make a fire", "kill the fire", "feed the fire", "campfire", "firepit", "call the aurora"):
            self.assertEqual(language.heard(words), words)

    def test_asking_for_a_color_in_everyday_words(self):
        for words in ("make it silver", "Turn the lichen silver", "paint yourself silver", "colour it silver"):
            self.assertEqual(language.heard(words), "turn silver")
        self.assertEqual(language.heard("make it rain"), "make it rain")
        self.assertTrue(language.names_color("make the silver fire"))
        self.assertFalse(language.names_color("quicksilvery"))

    def test_someone_can_ask_who_made_a_word(self):
        for words in ("Who made moonrise?", "who invented the word moonrise", "Who taught you moonrise?"):
            self.assertEqual(language.command(words)[:2], ("teacher", "moonrise"))
        self.assertEqual(language.command("who made this fire")[:2], ("doer", "spark"))
        self.assertIsNone(language.command("who made this"))

    def test_hints_follow_the_fire(self):
        asking = "What word should put it out?"
        for words in ("What can we do?", "help", "what now?"):
            self.assertEqual(language.conversation(words, mine={"things": ["fire pit"]}, need=asking), asking)
        for words in ("who used moonrise?", "When did Moss first use dewbell?", "how many people used it", "what did Fern teach?"):
            self.assertIn("I don’t know.", language.conversation(words, mine={"things": ["fire pit"]}, need=asking))
        self.assertEqual(language.conversation("What can we do?", mine={"things": ["fire pit"]}), "You could try “spark”.")

    def test_unresolved_fire_questions_follow_the_hearth(self):
        empty = {"things":[]}
        pit = {"things":["fire pit"], "kindled":100}
        for words in ("Could you light a fire for us?", "How can we start a fire?",
                      "I'm cold. Can you start a fire?", "We’re cold, could you please light the fire?",
                      "Can you start a fire, please?"):
            for unlit in (empty, dict(empty)):
                self.assertIn("A spark would light one", language.conversation(words, mine=unlit))
            with patch("world.time.time", return_value=500):
                self.assertIn("The fire burns", language.conversation(words, mine=pit))
            with patch("world.time.time", return_value=100 + world.LOOSE_SECONDS):
                self.assertIn("A spark would light one", language.conversation(words, mine=pit))
        self.assertIsNone(language.conversation("light a fire", mine=empty))
        for words in ("Could you light a fire at the ridge?", "Could you light a candle?"):
            self.assertNotIn("fire pit", language.conversation(words, mine=empty))
        self.assertIsNone(language.request_question("please start a fire"))
        self.assertIsNone(language.request_question("I wonder if you can start a fire"))

    def test_local_words_travel_without_a_fixed_address(self):
        sentence = language.whole(language.heard("please turn gold"), self.meadow)
        self.assertEqual(sentence, "turn gold at the far meadow")
        form = language.portable(sentence, self.meadow)
        self.assertEqual(form, "turn gold at {P}")
        self.assertEqual(language.plain(form, self.meadow), "turn gold")

    def test_a_place_is_only_a_location_at_the_end_of_a_request(self):
        self.assertEqual(language.whole("meadow song", self.meadow), "meadow song at the far meadow")
        explicit = "turn gold at the ridge"
        self.assertEqual(language.whole(explicit, self.meadow), explicit)
        self.assertEqual(language.portable(explicit, self.meadow), explicit)

    def test_retired_things_are_not_words_the_spirit_knows(self):
        self.assertEqual(language.heard("turning leaves"), "turning leaves")
        self.assertEqual(language.heard("clear the dry leaves"), "clear the dry leaves")
        for retired in ("brush", "stones", "sign", "log pile", "aurora", "wood", "log", "kindling"):
            self.assertFalse(language.ordinary_word(retired))

    def test_compound_requests_split_into_their_parts(self):
        self.assertEqual(language.split("turn gold, then spark"), ["turn gold", "spark"])

    def test_inventions_and_definitions_are_different_inputs(self):
        self.assertEqual(language.phrase_name("  Wake   the Woods!  "), "wake the woods")
        self.assertIsNone(language.phrase_name("wake the woods, then turn gold"))
        self.assertIsNone(language.phrase_name("what does moon rise mean?"))
        for intro in ("I mean to", "Wake the woods means", ""):
            text = f"{intro} turn gold.".strip()
            self.assertEqual(language.definition(text, "wake the woods"), "turn gold")

    def test_only_complete_commands_reserve_names(self):
        for words in (
            "  TRACE   moon glow! ",
            "what does moon glow do", "what do moon glow mean", "who taught you moon glow",
            "where was moon glow invented", "where was moon glow first taught",
            "where has moon glow been used successfully", "where has moon glow worked",
            "how has the meaning of moon glow changed", "how has moon glow’s meaning changed",
            "what other expressions does moon glow use", "what words does moon glow use",
        ):
            with self.subTest(words=words):
                self.assertIsNone(language.phrase_name(words))
        for name in ("traces of spring", "trace", "bring flowers", "where the moss grows",
                     "bring starlight from afar", "not like that", "find the moon"):
            self.assertEqual(language.phrase_name(name), name)

    def test_asking_for_remembered_words_can_name_what_they_made(self):
        # Visitors ask about the thing they're looking at. The answer still
        # names the remembered change, so a mismatched object can't mislead.
        for text in (
            "What words did they use?", "What words did they use to make the fire?",
            "what words did they use for the aurora", "Which words did they use on the fire pit?",
            "What did they say to light the fire?", "What were the words for the aurora?",
            "What words made the fire?", "which spell lit this fire",
            "What spell did they cast here?", "what words made this",
        ):
            with self.subTest(text=text):
                self.assertEqual(language.command(text), language.Command("arrival"))
                self.assertIsNone(language.phrase_name(text))
        self.assertEqual(language.command("what words does moon glow use"), language.Command("parts", "moon glow"))
        for text in ("what words do you know", "what spell should I use", "what words did they use means make fire"):
            with self.subTest(text=text):
                self.assertNotEqual(getattr(language.command(text), "kind", None), "arrival")

    def test_return_questions_are_whole_commands(self):
        for words in ("What changed?", "What changed while I was away?", "What changed here?",
                      "What's new in this campsite?", "What’s changed since my last visit?",
                      "Has anything changed since I left?", "What happened here?", "What's happened?"):
            with self.subTest(words=words):
                self.assertEqual(language.command(words), language.Command("changes"))
        self.assertIsNone(language.command("what changed, then make fire"))
        self.assertEqual(language.command("how has mothlight changed?").kind, "history")

    def test_who_did_it_names_the_deed(self):
        for words, deed in (("Who lit the fire?", "spark"), ("who sparked our fire", "spark"),
                            ("Who put out the fire?", "douse"), ("who put the fire out", "douse"),
                            ("Who turned you gold?", "lichen gold"), ("who turned the lichen?", "lichen"),
                            ("who turned you sparkly", "lichen")):
            with self.subTest(words=words):
                self.assertEqual(language.command(words), language.Command("doer", deed))
        # A taught spell is still asked about by its words.
        self.assertEqual(language.command("who taught you dewbell?"), language.Command("teacher", "dewbell"))

    def test_steps_named_in_the_same_breath_are_a_definition(self):
        for words, name, steps in (
                ("make fire, then turn gold. Let's call that hearthen", "hearthen", "make fire, then turn gold"),
                ("Call the aurora and call it dewbell!", "dewbell", "Call the aurora"),
                ("turn silver, then turn gold; we’ll name this “moonlichen”.", "moonlichen",
                 "turn silver, then turn gold"),
                ("put out the fire, then call it lantern greeting", "lantern greeting", "put out the fire")):
            with self.subTest(words=words):
                self.assertEqual(language.command(words), language.Command("define", name, steps))
        # Naming alone, naming the place and an ordinary question keep their meanings.
        self.assertEqual(language.command("Let's call that hearthen"), language.Command("spell", "hearthen"))
        self.assertIsNone(language.command("call this place Fern Hollow"))
        self.assertEqual(language.conversation("call this place Fern Hollow"), "A place keeps its first name.")
        self.assertIsNone(language.command("what do you call that thing"))
        # Naming the place or ending the evening never names a spell.
        for words in ("turn gold. call this place Fern Hollow", "turn gold and call it a day",
                      "Let's call it a night"):
            with self.subTest(words=words):
                self.assertNotIn(getattr(language.command(words), "kind", None), ("define", "spell"))


class KernelVersion(unittest.TestCase):
    def test_refuse_other_versions_before_loading_a_forest(self):
        for installed in ("2.3.1", "2.4.1", "2.4.0rc1", None):
            with self.subTest(installed=installed), patch("importlib.metadata.version", return_value=installed) as version:
                if installed is None:
                    version.side_effect = PackageNotFoundError("memory-kernel")
                with self.assertRaisesRegex(RuntimeError, "requires Bonfires Memory Kernel 2[.]4[.]0"):
                    runpy.run_path(str(Path(__file__).resolve().parents[1] / "kernel_runtime.py"))
                version.assert_called_once_with("memory-kernel")
