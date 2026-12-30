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

    def test_inspiration_questions_point_to_ideas(self):
        for words in ("Ideas", "Any ideas?", "What can we do?", "How do I make a spell?"):
            self.assertIn("Ideas", language.conversation(words))
        self.assertIsNone(language.conversation("bright ideas"))

    def test_the_fire_has_four_sentences_and_everything_else_is_taught(self):
        for words in ("add kindling", "spark", "add log", "put out the fire"):
            self.assertEqual(language.heard(words), words)
        # Articles and a fire to put things on are the same sentence; the kernel would read "log to the fire".
        self.assertEqual(language.heard("add a log to the fire"), "add log")
        self.assertEqual(language.heard("add kindling to the fire"), "add kindling")
        for words in ("make fire", "light a fire", "douse the fire", "throw another log on the fire", "feed the fire",
                      "put the fire out", "gather wood", "put up a sign"):
            self.assertEqual(language.heard(words), words)
        # The aurora answers nobody's call. It is found, not asked for.
        for words in ("call the aurora", "build the aurora", "clear the aurora"):
            self.assertEqual(language.heard(words), words)
        self.assertEqual(language.FIRE_WORDS, ("add kindling", "spark", "add log", "put out the fire"))
        steps = [{"tool": "add", "thing": "kindling"}, {"tool": "spark", "thing": "fire"},
                 {"tool": "add", "thing": "logs"}, {"tool": "douse", "thing": "fire"}]
        self.assertEqual(language.describe(steps), "add kindling, then spark, then add log, then put out the fire")
        # Older forests' turns are told as they were.
        self.assertEqual(language.describe([{"tool": "build", "thing": "fire pit"}, {"tool": "feed", "thing": "log"}]),
                         "make fire, then add a log")

    def test_words_that_ask_for_a_fire_are_recognised(self):
        for words in ("light a fire", "Start the fire", "get a fire going", "make us a little fire"):
            self.assertTrue(language.lights_fire(words), words)
        for words in ("put out the fire", "sit round the fire", "it's cold out"):
            self.assertFalse(language.lights_fire(words), words)

    def test_asking_how_to_teach_gets_one_example(self):
        for words in ("How do I teach?", "How can we teach you?", "How do I teach a spell?",
                      "how can I teach you a new spell"):
            self.assertIn("dewbell means turn yellow", language.conversation(words))
        self.assertIsNone(language.conversation("dewbell means turn yellow"))

    def test_weaving_help_uses_a_lesson_example_only_with_a_topic(self):
        for words in ("How can I build on their spell?", "How do we weave those words?"):
            reply = language.conversation(words, about="mothlight")
            self.assertIn("silverwing means mothlight, then turn silver", reply)
            self.assertIn("The book will show that yours was woven from “mothlight”", reply)
            for topic in (None, "silverwing", "trace mothlight"):
                self.assertNotIn("silverwing means", language.conversation(words, about=topic))
        self.assertIsNone(language.conversation("weave their words"))

    def test_ideas_follow_the_fire(self):
        lit = {"things": ["fire pit"], "kindled": 100, "lichen": "gold"}
        with patch("world.time.time", return_value=150):
            for mine, step in (({"things": []}, "add kindling"), ({"things": ["fire pit"], "laid": True}, "spark"),
                               (lit, "turn silver"), (dict(lit, lichen="green"), "turn gold")):
                self.assertIn(f"Shall we {step}?", language.conversation("What can we do?", mine=mine))

    def test_unresolved_fire_questions_follow_the_hearth(self):
        empty = {"things":[]}
        pit = {"things":["fire pit"], "fed":100}
        for words in ("Could you light a little fire for us?", "How can we start a campfire?",
                      "I'm cold. Can you start a fire?", "We’re cold, could you please light the fire?",
                      "Can you start a fire, please?"):
            self.assertIn("add kindling", language.conversation(words, mine=empty))
            self.assertIn("spark", language.conversation(words, mine=dict(empty, laid=True)))
            with patch("world.time.time", return_value=101 + 300):
                self.assertIn("Flames", language.conversation(words, mine=pit))
            with patch("world.time.time", return_value=5000):
                self.assertIn("add kindling", language.conversation(words, mine=pit))
        self.assertIsNone(language.conversation("light a fire", mine=empty))
        for words in ("Could you light a fire at the ridge?", "Could you light a candle?"):
            self.assertNotIn("fire pit", language.conversation(words, mine=empty))
        self.assertIsNone(language.request_question("please start a fire"))
        self.assertIsNone(language.request_question("I wonder if you can start a fire"))

    def test_local_words_travel_without_a_fixed_address(self):
        sentence = language.whole(language.heard("please add a log to the fire"), self.meadow)
        self.assertEqual(sentence, "add log at the far meadow")
        form = language.portable(sentence, self.meadow)
        self.assertEqual(form, "add log at {P}")
        self.assertEqual(language.plain(form, self.meadow), "add log")

    def test_a_place_is_only_a_location_at_the_end_of_a_request(self):
        self.assertEqual(language.whole("meadow song", self.meadow), "meadow song at the far meadow")
        explicit = "add kindling at the ridge"
        self.assertEqual(language.whole(explicit, self.meadow), explicit)
        self.assertEqual(language.portable(explicit, self.meadow), explicit)

    def test_retired_things_are_not_words_the_spirit_knows(self):
        self.assertEqual(language.heard("turning leaves"), "turning leaves")
        self.assertEqual(language.heard("clear the dry leaves"), "clear the dry leaves")
        for retired in ("brush", "stones", "sign", "log pile", "aurora"):
            self.assertFalse(language.ordinary_word(retired))

    def test_compound_requests_carry_the_verb(self):
        self.assertEqual(language.split("add kindling, then a log"), ["add kindling", "add a log"])

    def test_inventions_and_definitions_are_different_inputs(self):
        self.assertEqual(language.phrase_name("  Wake   the Woods!  "), "wake the woods")
        self.assertIsNone(language.phrase_name("wake the woods, then add a log"))
        self.assertIsNone(language.phrase_name("what does moon rise mean?"))
        for intro in ("I mean to", "Wake the woods means", ""):
            text = f"{intro} add log.".strip()
            self.assertEqual(language.definition(text, "wake the woods"), "add log")

    def test_only_complete_commands_reserve_names(self):
        for words in (
            "  TRACE   moon glow! ",
            "what does moon glow do", "what do moon glow mean", "who taught you moon glow",
            "where was moon glow invented", "where was moon glow first taught",
            "where has moon glow been used successfully", "where has moon glow worked",
            "how has the meaning of moon glow changed", "how has moon glow’s meaning changed",
            "what other expressions does moon glow use", "what words does moon glow use",
            "rename this place", "call our campsite moss", "name my place fern",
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
                            ("who added a log?", "log"), ("Who fed the fire?", "log"), ("who added kindling", "kindling"),
                            ("Who turned you gold?", "lichen gold"), ("who turned the lichen?", "lichen"),
                            ("who turned you sparkly", "lichen")):
            with self.subTest(words=words):
                self.assertEqual(language.command(words), language.Command("doer", deed))
        # A taught spell is still asked about by its words.
        self.assertEqual(language.command("who taught you dewbell?"), language.Command("teacher", "dewbell"))

    def test_steps_named_in_the_same_breath_are_a_definition(self):
        for words, name, steps in (
                ("make fire, then add a log. Let's call that hearthen", "hearthen", "make fire, then add a log"),
                ("Call the aurora and call it dewbell!", "dewbell", "Call the aurora"),
                ("turn silver, then add a log; we’ll name this “moonlichen”.", "moonlichen",
                 "turn silver, then add a log"),
                ("put out the fire, then call it lantern greeting", "lantern greeting", "put out the fire")):
            with self.subTest(words=words):
                self.assertEqual(language.command(words), language.Command("define", name, steps))
        # Naming alone, renaming a campsite and an ordinary question keep their meanings.
        self.assertEqual(language.command("Let's call that hearthen"), language.Command("spell", "hearthen"))
        self.assertEqual(language.command("call this place Fern Hollow").kind, "rename")
        self.assertIsNone(language.command("what do you call that thing"))
        # Renaming a campsite or ending the evening never names a spell.
        for words in ("turn gold. call this place Fern Hollow", "turn gold and call it a day",
                      "Let's call it a night"):
            with self.subTest(words=words):
                self.assertNotIn(getattr(language.command(words), "kind", None), ("define", "spell"))

    def test_patterns_from_older_forests_still_read(self):
        form = "make a cozy {X} at {P}"
        self.assertEqual(language.plain(form, self.meadow), "make a cozy something")
        self.assertFalse(hasattr(language, "pattern_prefix"))

class KernelVersion(unittest.TestCase):
    def test_refuse_other_versions_before_loading_a_forest(self):
        for installed in ("2.3.1", "2.4.1", "2.4.0rc1", None):
            with self.subTest(installed=installed), patch("importlib.metadata.version", return_value=installed) as version:
                if installed is None:
                    version.side_effect = PackageNotFoundError("memory-kernel")
                with self.assertRaisesRegex(RuntimeError, "requires Bonfires Memory Kernel 2[.]4[.]0"):
                    runpy.run_path(str(Path(__file__).resolve().parents[1] / "kernel_runtime.py"))
                version.assert_called_once_with("memory-kernel")
