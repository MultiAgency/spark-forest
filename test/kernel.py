"""Integration tests sharing one kernel process with a fresh world per test."""
import json
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch
import actions
import chronicle
from world import FIRELIGHT, LOOSE_SECONDS, TERRAIN, WILD_SECONDS, World, fire


def setUpModule():
    global game
    root = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(root.cleanup)
    import game
    game.start(World(Path(root.name)))
    unittest.addModuleCleanup(game.stop)


class FirstWords(unittest.TestCase):
    """The rule itself: the forest starts with one word, and only words act."""
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        game.WORLD = World(Path(root.name))
        self.grammar = game.WORLD.root / "grammar.json"
        game.SPARK.load_grammar(self.grammar)
        self.enterContext(patch.object(game, "start_action", game.work))
        self.addCleanup(game.PENDING.join)
        for name in ("Ann", "Bo"): game.enter(name)

    def move(self, who, action, **body): return game.Dialogue(who).respond(action, body)

    def say(self, who, text): return self.move(who, "say", text=text)

    def name(self, who, meaning, word):
        """Say a meaning, and give it a word."""
        asked = self.say(who, meaning)
        self.assertTrue(asked["name_needed"] and asked["unnamed"], asked)
        named = self.move(who, "invent", text=word)
        review = self.move(who, "teach", question=named["question"], text=asked["definition"])
        return self.move(who, "confirm", **review)

    def test_the_forest_starts_with_one_word_and_saves_nothing_for_it(self):
        self.assertFalse(self.grammar.exists(), "opening a forest writes nothing")
        self.assertEqual([row["form"] for row in game.SPARK.words()], ["spark at {P}"])
        self.assertFalse(game.SPARK.known())
        self.assertEqual([(w["words"], w["meaning"]) for w in game.book("Ann")["words"]], [("spark", "light a fire")])
        self.assertIn("issue", self.say("Ann", "spark"))
        self.assertEqual(fire(game.WORLD.of("Ann")), "burning")
        game.SPARK.load_grammar(self.grammar)
        self.assertEqual(len(game.SPARK.words()), 1, "the first word is planted once")

    def test_a_meaning_never_acts(self):
        self.assertEqual(self.say("Ann", "light a fire")["reply"], "There’s a word for that: “spark”.")
        self.assertIsNone(fire(game.WORLD.of("Ann")))
        self.say("Ann", "spark")
        turns = len(game.WORLD.issues)
        for meaning in ("put out the fire", "turn silver", "make it silver", "spark, then turn silver"):
            with self.subTest(meaning):
                self.assertTrue(self.say("Ann", meaning)["unnamed"])
        self.assertEqual(len(game.WORLD.issues), turns)

    def test_a_named_meaning_works_for_everyone_and_after_a_restart(self):
        self.say("Ann", "spark")
        self.assertTrue(self.name("Ann", "Turn silver.", "moonrise")["learned"])
        self.assertEqual(game.WORLD.of("Ann")["lichen"], "silver")
        self.assertEqual(self.say("Ann", "turn silver")["reply"], "There’s a word for that: “moonrise”.")
        game.WORLD = World(game.WORLD.root)
        game.SPARK.load_grammar(self.grammar)
        self.say("Bo", "spark")
        self.assertIn("issue", self.say("Bo", "moonrise"))
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "silver")

    def test_words_are_made_of_words(self):
        self.say("Ann", "spark")
        self.name("Ann", "turn silver", "moonrise")
        review = self.say("Ann", "campfire means spark, then moonrise")
        self.assertTrue(review["confirm"], review)
        self.assertTrue(self.move("Ann", "confirm", **review, try_now=False)["learned"])
        self.assertIn("issue", self.say("Bo", "campfire"))
        self.assertEqual((fire(game.WORLD.of("Bo")), game.WORLD.of("Bo")["lichen"]), ("burning", "silver"))

    def test_the_map_remembers_what_was_made_before_how_it_was_put_out(self):
        self.say("Ann", "spark")
        for words in ("moonrise means turn silver", "hush means put out the fire"):
            self.move("Ann", "confirm", **self.say("Ann", words))
        self.assertEqual(fire(game.WORLD.of("Ann")), None)
        self.assertEqual(game.forest("Bo", find="Ann")["memory"]["words"], "moonrise")
        # When that is all anyone said there, it is still worth hearing.
        self.say("Bo", "spark"); self.say("Bo", "hush")
        self.assertEqual(game.forest("Ann", find="Bo")["memory"]["words"], "hush")

    def test_nobody_can_change_the_first_word(self):
        self.say("Ann", "spark")
        for lesson in ("spark means turn silver", "spark means put out the fire"):
            self.assertNotIn("confirm", self.say("Ann", lesson))
        self.assertFalse(game.SPARK.known())
        self.assertIn("issue", self.say("Bo", "spark"))

    def test_a_lit_fire_says_so_when_sparked_again(self):
        self.say("Ann", "spark")
        lit = game.WORLD.of("Ann")
        self.say("Ann", "spark")
        self.assertEqual(game.WORLD.of("Ann"), lit, "saying it again looks after nothing")
        self.assertEqual((game.last("Ann")["outcome"], game.last("Ann")["line"]), ("unchanged", "The fire is already lit."))
        self.move("Ann", "confirm", **self.say("Ann", "honey means turn gold"))
        self.say("Ann", "honey")
        self.assertEqual(game.last("Ann")["line"], "It's like that already.")

    def test_the_dark_shows_the_first_word(self):
        for words in ("hello", "add a log", "make a fire", "what do I do?", "what words are there?", "help", "trace moonrise"):
            with self.subTest(words):
                self.assertEqual(self.say("Ann", words), {"reply": "One word is scratched into the bark: “spark”."})

    def test_a_fire_asks_for_a_word_that_puts_it_out(self):
        asking = "What word should put it out?"
        self.assertEqual(self.receipt("Ann", "spark"), asking)
        for words in ("what now?", "help", "how do we put it out?", "what can we do?"):
            self.assertEqual(self.say("Ann", words)["reply"], asking)
        # Whatever is said next is offered as that word. Nobody has to find the meaning.
        for words in ("put the fire out", "extinguish", "water", "no more fire please"):
            with self.subTest(words):
                review = self.say("Ann", words)
                self.assertTrue(review["confirm"], review)
                self.assertEqual(review["definition"], "put out the fire")
        self.assertEqual(self.say("Ann", "hush")["reply"], "Shall “hush” put out fires for everyone?")
        self.assertFalse(game.SPARK.known(), "an offer teaches nothing")
        self.move("Ann", "confirm", **self.say("Ann", "hush"))
        self.assertEqual(fire(game.WORLD.of("Ann")), None)

    def test_many_words_can_put_a_fire_out(self):
        asking = "What word should put it out?"
        self.say("Ann", "spark")
        self.move("Ann", "confirm", **self.say("Ann", "hush"))
        # Everyone is asked, and told what the forest knows. They can use that, or teach another.
        self.assertEqual(self.receipt("Bo", "spark"), f"{asking} The forest knows “hush”.")
        self.move("Bo", "confirm", **self.say("Bo", "put the fire out"))
        self.assertEqual(self.receipt("Ann", "spark"), f"{asking} The forest knows “put the fire out” and “hush”.")
        self.receipt("Ann", "put the fire out")
        self.say("Bo", "spark")
        self.receipt("Bo", "hush")
        for who in ("Ann", "Bo"): self.assertEqual(fire(game.WORLD.of(who)), None)

    def receipt(self, who, words):
        self.assertIn("issue", self.say(who, words))
        return game.last(who)["line"]


class Spirit(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        # Reuse the engine process, never another test's taught words.
        game.WORLD = World(Path(root.name))
        game.SPARK.load_grammar(game.WORLD.root / "grammar.json")
        # Most tests inspect the result immediately. Only the queue test needs a worker.
        self.enqueue = game.start_action
        self.enterContext(patch.object(game, "start_action", game.work))
        self.addCleanup(game.PENDING.join)
        # Most of these are about what words do once they act, and speak in plain meanings to get there. FirstWords keeps
        # the rule that only a word acts, and the dark before the first fire.
        self.enterContext(patch.object(game, "unnamed", return_value=False))
        self.enterContext(patch.object(game, "come_out", return_value=True))
        self.enterContext(patch.object(game, "may_put_out", return_value=False))
        self.enterContext(patch.object(game, "putting_out", return_value=""))
        self.talks = {}
        for name in ("Ann", "Bo", "Cy"):
            game.enter(name)

    def firelight(self, *players):
        """The spirit's own magic needs a fire. Light one without playing a turn."""
        for player in players:
            here = game.WORLD.of(player)
            if "fire pit" not in here["things"]: here["things"].append("fire pit")
            for key in ("out", "tended"): here.pop(key, None)
            here.update(kindled=time.time())
            game.WORLD.keep(here)

    def by_firelight(self):
        """The spirit's own magic needs a fire. Light one in every campsite, now and as each is made."""
        self.firelight(*(c["ref"] for c in game.WORLD.campsites()))
        join = World.join
        def kindled(world, title, spot=None):
            fresh = not world.find(title)
            here = join(world, title, spot)
            if fresh:
                here["things"].append("fire pit")
                here.update(kindled=time.time())
                world.keep(here)
            return here
        self.enterContext(patch.object(World, "join", kindled))

    def neglect(self, player):
        """End the forest the only way it ends: a fire left alone for a day."""
        here = game.WORLD.of(player)
        if "fire pit" not in here["things"]: here["things"].append("fire pit")
        for key in ("tended", "out"): here.pop(key, None)
        here.update(kindled=time.time() - LOOSE_SECONDS - 1)
        game.WORLD.keep(here)
        game.WORLD.settle()
        self.assertTrue(game.WORLD.over())

    def seen(self, player):
        """What a visitor sees, less the forest's age, which grows by itself."""
        view = game.forest(player)
        del view["age"], view["standing"]
        return view

    def words(self, player):
        """The words visitors have made, as the Chronicle tells them. The first word is in every book."""
        first, *taught = game.book(player)["words"]
        self.assertEqual((first["words"], first["meaning"]), ("spark", "light a fire"))
        return taught

    def at(self, name):
        return self.talks.setdefault(name, game.Dialogue(name))

    def confirm(self, player):
        talk = self.at(player)
        review = talk.export(talk.question.review(), game.WORLD.of(player)) if talk.question else {}
        fresh = game.Dialogue(player, agent=talk.agent)
        answer = fresh.respond("confirm", review)
        talk.question = fresh.question
        return answer

    def repair(self, player):
        # Seed a failing phrase to exercise revisions.
        turn = game.last(player)
        target = turn["used"][0]
        for _ in range(max(1, game.SPARK.phrase(target)["ok"])):
            game.SPARK.record([target], "failed", player)
        self.assertTrue(self.at(player).say(turn["said"])["ask"])

    def test_offline_retirement_follows_successors_and_reteaching(self):
        self.by_firelight()
        from stewardship import snapshot, prepare, commit
        ann = self.at("Ann")
        def teach(name, definition):
            self.assertTrue(ann.invent(name)["ask"])
            self.assertTrue(ann.teach(definition)["confirm"])
            self.assertTrue(ann.confirm(ann.question.version, try_now=False)["learned"])
        teach("moonbeam", "turn silver")
        teach("glowtime", "moonbeam, then turn teal")
        teach("duskgarden", "glowtime, then light a fire")
        teach("riversong", "turn gold")
        ann.say("moonbeam")
        self.repair("Ann")
        ann.teach("turn copper")
        self.assertTrue(self.confirm("Ann")["learned"])
        self.at("Bo").say("duskgarden")
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "teal")
        root = game.WORLD.root
        before = snapshot(root)
        preview = []
        after, counts, _ = prepare(before, "forget", "Moonbeam", preview=preview.append)
        self.assertEqual(len(preview), 2)
        self.assertIn("glowtime", " ".join(preview))
        self.assertIn("duskgarden", " ".join(preview))
        self.assertNotIn("moonbeam", " ".join(preview).lower())
        self.assertEqual(counts["dependent spells"], 2)
        self.assertEqual(game.forest("Bo")["arrival_memory"]["words"], "duskgarden")
        self.assertEqual(snapshot(root), before)
        commit(root, before, after)
        game.WORLD = World(root)
        game.SPARK.load_grammar(root / "grammar.json")
        self.assertEqual(len(game.SPARK.known()), 1)
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "teal")
        self.assertNotIn("duskgarden", json.dumps(game.book("Bo")))
        self.assertFalse(game.forest("Bo")["phrases"])
        self.assertIsNone(game.forest("Bo")["arrival_memory"])
        self.assertIn("issue", self.at("Cy").say("riversong"))
        teach("moonbeam", "turn teal")
        self.assertIsNone(chronicle.lessons(game.WORLD)[-1]["previous"])
        self.assertNotIn("issue", self.at("Cy").say("duskgarden"))
        self.assertEqual(game.WORLD.of("Cy")["lichen"], "gold")
        # Erasure also covers retired records from a previous operation.
        original = snapshot(root)
        clean, _, _ = prepare(original, "erase", "moonbeam")
        self.assertNotIn("moonbeam", json.dumps(clean).lower())

    def test_offline_erasure_includes_aliases_and_nested_uses(self):
        self.by_firelight()
        from stewardship import snapshot, prepare, commit
        game.enter("Azurequill")
        d = self.at("Azurequill")
        for word, meaning in (("azurequill","turn copper"), ("morningdew","turn teal, then azurequill"),
                              ("softglow","turn gold")):
            d.invent(word)
            self.assertTrue(d.teach(meaning)["confirm"])
            self.assertTrue(d.confirm(d.question.version, try_now=False)["learned"])
        d.say("morningdew")
        root = game.WORLD.root
        before = snapshot(root)
        after, counts, _ = prepare(before,"erase","AZUREQUILL")
        self.assertEqual(counts["dependent spells"],1)
        self.assertNotIn("azurequill",json.dumps(after).lower())
        commit(root,before,after)
        game.WORLD = World(root)
        game.SPARK.load_grammar(root / "grammar.json")
        self.assertIsNone(game.WORLD.find("Azurequill"))
        here, = (c for c in game.WORLD.campsites() if c["ref"] not in ("Ann", "Bo", "Cy"))
        self.assertEqual(here["lichen"],"copper")
        self.assertEqual(game.SPARK.known()[0]["by"],here["ref"])
        self.assertIn("softglow",game.forest(here["ref"])["phrases"])
        self.assertIn("issue",self.at("Bo").say("softglow"))
        self.assertNotIn("azurequill",json.dumps(game.book(here["ref"])).lower())

    def test_overlong_moves_never_run_a_prefix(self):
        d = self.at("Ann")
        first = "turn silver, then turn vermilion, then turn ultramarine, then light a fire, then turn strawberry, then turn periwinkle, then turn gold, then turn vermilion, then turn strawberry, then put out the fire"
        self.assertEqual(len(first), 200)
        for tail in ("!", ", then turn plum"):
            self.assertTrue(d.respond("say", {"text": first + tail})["failed"])
        q = d.respond("invent", {"text": "first light"})["question"]
        self.assertTrue(d.respond("teach", dict(question=q, text=first + "!"))["failed"])
        self.assertTrue(d.respond("confirm", dict(question=q, definition=first + "!"))["failed"])
        self.assertFalse(game.WORLD.issues)
        self.assertFalse(game.SPARK.known())
        for length in (199, 200):
            self.assertIn("issue", d.respond("say", {"text":"light" + " "*(length-11) + "a fire"}))

    def test_no_wild_growth_from_actions_or_lessons(self):
        ann = self.at("Ann")
        ann.say("make a cozy fire pit")
        ann.teach("light a fire, then turn gold, then turn teal")
        self.assertTrue(self.confirm("Ann")["learned"])
        bo = self.at("Bo")
        bo.say("light a fire, then turn gold")
        before = game.WORLD.of("Bo")
        for item in ("hay", "brush", "branches", "stones", "sign", "log pile", "mist"):
            for text in ("build the " + item, "make a cozy " + item):
                self.assertNotIn("reading", bo.preview(text))
                self.assertNotIn("issue", bo.say(text))
        self.assertEqual(game.WORLD.of("Bo"), before)
        self.assertFalse(game.WORLD.over())
        self.assertIn("issue", bo.say("make a cozy fire pit"))

    def test_poll_reuses_geography_and_lessons_but_recomputes_fire(self):
        ann = self.at("Ann")
        self.assertFalse(game.forest("Ann")["remembers"])
        ann.say("first glow")
        ann.teach("light a fire, then turn gold")
        first = self.confirm("Ann")
        view = game.forest("Ann")
        self.assertNotIn("familiar", view)
        # Any taught words, wherever they were taught, and even for a visitor with no campsite.
        self.assertTrue(view["remembers"] and game.forest()["remembers"])
        view["campsites"][0]["things"].clear()
        fed = game.WORLD.of("Ann")["kindled"]
        game.WORLD.map_places()
        with patch.object(Path, "read_text", side_effect=AssertionError("poll read disk")), \
                patch.object(game.WORLD, "campsites", side_effect=AssertionError("map rebuilt")), \
                patch("time.time", return_value=fed + WILD_SECONDS + 3 * 3600):
            dying = game.forest(mark=view["mark"], issue=first["issue"])
            self.assertEqual(dying["fires"], 1)
            self.assertEqual(dying["campsites"][0]["fire"], "wild")
            # Left alone, it is heading for the trees: three of the six hours before it escapes.
            self.assertEqual((dying["campsites"][0]["sparks"], dying["campsites"][0]["urgency"]), (True, .5))
            self.assertEqual(dying["phrases"], ["first glow"])
            self.assertEqual(dying["receipt"]["line"], "I sparked the fire. The lichen turned gold.")
            self.assertIsNotNone(dying["receipt"]["sprig"])
            self.assertEqual(game.forest("Bo", find="Ann")["memory"]["words"], "first glow")
        self.assertEqual(World(game.WORLD.root).lessons, game.WORLD.lessons)

    def test_failure_logs_omit_drafts_and_exception_messages(self):
        output = StringIO()
        private = "unpublished words"
        ann = self.at("Ann")
        with redirect_stdout(output), redirect_stderr(output):
            self.assertTrue(ann.say(private)["ask"])
            with patch.object(game.SPARK, "validate", return_value=[private]):
                self.assertTrue(ann.teach("light a fire, then turn gold")["ask"])
            self.assertEqual(output.getvalue(), "")
            with patch.object(game.WORLD, "build", side_effect=ValueError(private)):
                self.at("Bo").say("light a fire, then turn gold")
        self.assertEqual(game.last("Bo")["status"], "refused")
        self.assertIn("ValueError", output.getvalue())
        self.assertIn("work:", output.getvalue())
        self.assertNotIn(private, output.getvalue())
        self.assertNotIn(private, json.dumps(game.WORLD.issues))

    def test_private_demonstration_uses_the_complete_reviewed_meaning(self):
        def review(request, meaning, visual=True):
            question = game.Dialogue("Ann").respond("say", {"text": request})["question"]
            result = game.Dialogue("Ann").respond("teach", dict(text=meaning, question=question, visual=visual))
            self.assertTrue(result.get("confirm"), result)
            return result

        original = game.WORLD.of("Ann")
        words = "moonlichen"
        definition = "turn teal, then turn silver"
        plain = review(words, definition, False)
        shown = review(words, definition)
        self.assertEqual(shown.pop("demonstration"), {"lichen": "silver"})
        self.assertEqual(shown, plain)
        # Only the spirit's own magic can be pictured. Any of the fire's steps means telling it instead.
        self.assertEqual(review(words, "turn plum, then turn copper")["demonstration"], {"lichen": "copper"})
        self.assertNotIn("demonstration", review(words, "turn copper, then light a fire"))
        self.assertNotIn("demonstration", review(words, "light a fire, then turn gold, then turn teal"))
        self.assertNotIn("demonstration", review("light a fire, then turn gold, then moonlichen", definition))
        self.assertEqual(game.WORLD.of("Ann"), original)
        self.assertFalse(game.WORLD.issues)
        self.assertFalse(game.SPARK.known())
        self.assertFalse(self.words("Ann"))
        saved = game.Dialogue("Ann").respond("confirm", dict(shown, source="save", demonstration={"fire":"burning"}))
        self.assertTrue(saved.get("learned"), saved)
        self.assertEqual(saved["sprig"], game.book("Ann")["sprigs"][words])
        self.assertEqual(saved["sprig"], self.at("Bo").preview(words)["sprig"])
        self.assertEqual(game.WORLD.of("Ann"), original)
        standing = game.SPARK.known()
        woven = review("moon veil", "moonlichen, then turn plum, then turn gold")
        self.assertEqual(woven["demonstration"], {"lichen":"gold"})
        self.assertEqual(game.SPARK.known(), standing)
        self.assertFalse(game.WORLD.issues)

    def test_launch_retries_only_a_missing_engine_identity(self):
        import kernel_runtime as runtime
        engine = self.enterContext(patch.object(runtime, "RuntimeEngine")).return_value
        native = self.enterContext(patch.object(runtime.pipeline, "proc_identity", return_value=None))
        translated = self.enterContext(patch.object(runtime, "_rosetta_child"))
        self.enterContext(patch.object(runtime, "runtime_binary", return_value=Path("/fcg")))
        self.enterContext(patch.object(runtime.time, "sleep"))
        observed = []
        engine.start.side_effect = lambda: observed.append(runtime.pipeline.proc_identity(123))

        translated.side_effect = [None, {"pid": 123}]
        runtime.start_engine(None)
        self.assertIs(runtime.pipeline.proc_identity, native)
        translated.side_effect = None
        translated.return_value = None
        runtime.start_engine(None)
        translated.reset_mock()
        native.return_value = {"pid": 999}
        runtime.start_engine(None)
        translated.assert_not_called()
        self.assertEqual(observed, [{"pid": 123}, None, {"pid": 999}])

    def test_unreadable_lesson_preserves_the_definition_and_old_grammar(self):
        confirm = game.SPARK.confirm
        def unreadable(form, body, player, *, verify=None):
            # As if the kernel accepted the construction but could not read the words back.
            return confirm(form, body, player, verify=lambda _: False)
        for source in ("save", "input"):
            ask = game.Dialogue("Ann").respond("invent", {"text": "hearth ring"})
            review = game.Dialogue("Ann").respond("teach", dict(question=ask["question"], text="light a fire, then turn gold"))
            with patch.object(game.SPARK, "confirm", unreadable):
                reply = game.Dialogue("Ann").respond("confirm", dict(review, source=source))
            self.assertTrue(reply.get("name_needed"), reply)
            self.assertNotIn("learned", reply)
            self.assertFalse(game.chronicle.lessons(game.WORLD))
            self.assertFalse(game.SPARK.known())
            self.assertFalse(game.WORLD.issues)
        self.at("Ann").invent("dawn ring")
        self.at("Ann").teach(review["definition"])
        self.assertTrue(self.confirm("Ann")["learned"])
        self.assertIn("reading", self.at("Bo").preview("dawn ring"))
        before = game.SPARK.known()
        self.assertFalse(game.SPARK.confirm("dawn ring at {P}", ["douse fire at {P}"], "Bo",
                                            verify=lambda _: False))
        self.assertEqual(game.SPARK.known(), before)
        self.assertIn("light a fire, then turn gold", self.at("Bo").preview("dawn ring")["reply"])

    def test_independent_clauses_cannot_discredit_or_promote_a_lesson(self):
        self.by_firelight()
        self.at("Ann").invent("evening bells")
        self.at("Ann").teach("turn teal")
        self.confirm("Ann")
        before = game.SPARK.known()
        self.at("Bo").say("turn teal")
        self.at("Bo").say("evening bells, then turn copper")
        self.assertEqual(game.SPARK.known(), before)
        self.at("Bo").say("evening bells, then put out the fire")
        self.neglect("Bo")
        self.assertEqual(game.SPARK.known(), before)
        game.enter("Cy")
        game.enter("Ann")
        self.assertIsNone(self.at("Cy").preview("evening bells")["origin"])
        self.assertIn("issue", self.at("Cy").say("evening bells"))
        self.assertEqual(game.WORLD.of("Cy")["lichen"], "teal")

    def test_polite_use_is_the_same_event_everywhere(self):
        self.at("Ann").invent("evening bells")
        self.at("Ann").teach("light a fire, then turn gold")
        self.confirm("Ann")
        self.at("Bo").say("please evening bells")
        self.assertEqual(game.book("Bo")["pages"][0]["words"], "evening bells")
        self.assertEqual(game.forest("Ann", find="Bo")["memory"]["words"], "evening bells")
        self.assertIn("Bo", self.at("Ann").say("where was evening bells used?")["reply"])
        self.assertIn("evening bells", game.forest("Ann", since=0)["echoes"][0][1])
        before = game.SPARK.known()[0]
        self.at("Bo").invent("dawn ring")
        review = self.at("Bo").teach("evening bells, then turn gold")
        self.assertIn("evening bells", review["reply"])
        self.confirm("Bo")
        self.assertIn(before, game.SPARK.known())

    def test_courtesy_comma_survives_teaching_and_attribution(self):
        self.by_firelight()
        ask = game.Dialogue("Ann").respond("say", dict(text="Please, moonlichen"))
        review = game.Dialogue("Ann").respond("teach", dict(question=ask["question"], text="turn silver"))
        self.assertTrue(review.get("confirm"), review)
        saved = game.Dialogue("Ann").respond("confirm", dict(review, source="save"))
        self.assertTrue(saved.get("learned"), saved)
        self.assertFalse(game.WORLD.issues)

        bo = self.at("Bo")
        preview = bo.preview("Could you, Moonlichen?")
        bo.respond("say", dict(text="Please, moonlichen", reading=preview["reading"]))
        self.assertEqual(game.last("Bo")["spoken"], "moonlichen")
        self.assertEqual(game.forest("Ann", find="Bo")["memory"]["words"], "moonlichen")
        self.assertIn("Bo", chronicle.last_telling(game.WORLD, "moonlichen"))
        child = bo.respond("say", dict(text="silverfall means moonlichen"))
        self.assertEqual(child["definition"], "moonlichen")
        self.assertIn("is woven from", child["reply"])
        self.assertNotIn("reading", bo.preview("Please, moonlichen, then light a fire, then turn gold"))

    def test_grammar_and_standing_belong_to_one_save(self):
        words = "silver sunset"
        self.at("Ann").say(words)
        self.at("Ann").teach("turn silver")
        self.assertTrue(self.confirm("Ann")["learned"])
        saved = game.SPARK.known()
        reading = self.at("Bo").preview(words)["reading"]

        game.SPARK.load_grammar(game.WORLD.root / "empty.json")
        self.assertEqual(game.SPARK.known(), [])
        self.assertNotIn("reading", self.at("Bo").preview(words))

        game.SPARK.load_grammar(game.WORLD.root / "grammar.json")
        self.assertEqual(game.SPARK.known(), saved)
        self.assertEqual(self.at("Bo").preview(words)["reading"], reading)

    def test_commands_never_become_lessons_even_from_a_restored_question(self):
        talk = self.at("Ann")
        mark = game.forest("Ann")["mark"]
        for words in ("trace moon glow", "where was mist invented"):
            with self.subTest(words=words):
                self.assertTrue(talk.invent(words)["name_needed"])
                self.assertIsNone(talk.question)
                for inventing in (True, False):
                    question = dict(words=words, request=words, mark=mark, inventing=inventing)
                    for move in ("teach", "confirm"):
                        answer = game.Dialogue("Ann").respond(move, {
                            "question": question, "text": "light a fire, then turn gold",
                            "definition": "light a fire, then turn gold", "proposal": "old",
                        })
                        self.assertTrue(answer.get("name_needed") or answer.get("stale"), answer)
                        self.assertNotIn("confirm", answer)
        self.assertFalse(game.SPARK.known())
        self.assertFalse(game.WORLD.issues)
        self.assertEqual(game.WORLD.of("Ann")["things"], [])
        self.assertFalse(chronicle.lessons(game.WORLD))

    def test_old_command_names_require_a_choice_and_preserve_the_reviewed_effect(self):
        teacher = self.at("Bo")
        teacher.say("moon glow")
        teacher.teach("turn silver")
        self.confirm("Bo")
        # Simulate lessons saved before these commands existed, then reopen the grammar.
        for name in ("trace moon glow", "trace that"):
            self.assertTrue(game.SPARK.confirm(name+" at {P}", ["light a fire at {P}", "turn gold at {P}"], "Bo"))
        game.SPARK.load_grammar(game.WORLD.root / "grammar.json")

        def visit(move, words, **extra):
            return game.Dialogue("Ann").respond(move, dict(text=words, **extra))

        before = game.WORLD.of("Ann")
        for words, form in (("TRACE   Moon Glow!", "trace moon glow at {P}"),):
            preview = visit("preview", words)
            self.assertIn("light a fire, then turn gold", preview["reply"])
            choice = visit("say", words)
            self.assertTrue(choice["command"])
            self.assertEqual(choice["reading"], preview["reading"])
            self.assertNotIn("issue", choice)
            self.assertNotIn("issue", visit("say", words, reading="expired"))
            self.assertEqual(game.WORLD.of("Ann"), before)
            result = visit("say", words, reading=choice["reading"])
            self.assertIn("issue", result)
            self.assertEqual(game.WORLD.of("Ann")["things"], ["fire pit"])
            self.assertEqual(game.last("Ann")["phrase"]["form"], form)
            self.at("Ann").say("put out the fire")
            before = game.WORLD.of("Ann")

        follow_up = visit("say", "trace that", about="moon glow")
        self.assertEqual(follow_up["command"], "Trace expression")
        self.assertEqual(follow_up["about"], "moon glow")
        self.assertIn("turn silver", visit("command", "trace that", about=follow_up["about"])["reply"])
        self.assertIn("provenance", visit("command", "trace moon glow"))
        self.assertTrue(visit("command", "moon glow")["failed"])
        self.assertEqual(game.WORLD.of("Ann"), before)

    def test_revisiting_a_failed_legacy_lesson_can_repair_only_that_lesson(self):
        words = "trace moon glow"
        self.assertTrue(game.SPARK.confirm(words+" at {P}", ["light a fire at {P}", "turn gold at {P}"], "Bo"))

        def visit(move, **body):
            return game.Dialogue("Ann").respond(move, body)

        choice = visit("say", text="Trace\u00a0moon glow")
        self.assertIn("command", choice)
        visit("say", text=words, reading=choice["reading"])
        spoken = game.last("Ann")["used"]
        self.assertFalse(game.SPARK.wary(spoken))
        for _ in range(max(1, game.SPARK.phrase(spoken[0])["ok"])): game.SPARK.record(spoken, "failed", "Ann")
        retry = visit("say", text=words, reading=choice["reading"])
        review = visit("teach", question=retry["question"], text="light a fire, then turn gold, then turn teal")
        self.assertTrue(review.get("confirm"), review)
        self.assertTrue(visit("confirm", **review)["learned"])
        self.assertEqual(game.WORLD.of("Ann")["things"], ["fire pit"])
        self.assertEqual(game.WORLD.of("Ann")["lichen"], "teal")
        stale = visit("say", text=words, reading=choice["reading"])
        self.assertNotIn("issue", stale)
        self.assertIn("turn teal", stale["reply"])
        self.assertNotEqual(stale["reading"], choice["reading"])

    def test_a_previewed_color_still_needs_its_fire(self):
        self.at("Ann").say("light a fire")
        self.at("Ann").say("kindle night means turn gold")
        self.confirm("Ann")
        preview = self.at("Ann").preview("kindle night")
        self.at("Ann").say("turn teal, then put out the fire")
        before = game.WORLD.of("Ann")
        game.Dialogue("Ann").respond("say", dict(preview, text="kindle night"))
        self.assertEqual(game.last("Ann")["status"], "refused")
        self.assertIn(FIRELIGHT, game.last("Ann")["line"])
        self.assertEqual(game.WORLD.of("Ann"), before)

    def test_loading_a_forest_preserves_fire_spells_and_their_dependents(self):
        ann = self.at("Ann")
        for words, meaning in (("first glow", "light a fire"), ("summer dusk", "first glow then turn gold")):
            ann.invent(words)
            proposal = ann.teach(meaning)["proposal"]
            self.assertTrue(ann.confirm(proposal, try_now=False)["learned"])
        ann.say("summer dusk")
        self.assertEqual(game.WORLD.of("Ann")["lichen"], "gold")
        grammar = game.WORLD.root / "grammar.json"
        saved = grammar.read_bytes()
        known = game.SPARK.known()
        lessons = game.WORLD.lessons.copy()
        game.WORLD = World(game.WORLD.root)
        game.SPARK.load_grammar(grammar)
        self.assertEqual(grammar.read_bytes(), saved)
        self.assertEqual(game.SPARK.known(), known)
        self.assertEqual(game.WORLD.lessons, lessons)
        self.at("Bo").say("summer dusk")
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "gold")
        self.assertEqual(fire(game.WORLD.of("Bo")), "burning")

    def test_putting_out_a_fire_keeps_the_hearth(self):
        ann = self.at("Ann")
        ann.say("light a fire")
        turn = ann.say("put out the fire")
        self.assertEqual(game.look("Ann", issue=turn["issue"])["receipt"]["line"],
                         "Fireflies rise from the ashes.")
        here = game.WORLD.of("Ann")
        self.assertEqual((here["things"], fire(here)), (["fire pit"], None))
        # One sitting at the fire is one line of the Chronicle.
        self.assertEqual([page["line"] for page in game.book("Ann")["pages"]],
                         ["Someone lit the fire and put it out."])

    def test_the_chronicle_tells_a_sitting_at_the_fire_as_one_line(self):
        start = time.time()
        wren, fern = game.Dialogue("Ann", visitor="Wren"), game.Dialogue("Ann", visitor="Fern")
        for at, talk, words in [(60, wren, "light a fire"), (120, wren, "put out the fire"),
                                (180, fern, "light a fire"), (200, wren, "turn gold"), (240, wren, "put out the fire"),
                                (240 + game.chronicle.SITTING + 1, wren, "light a fire")]:
            with patch("time.time", return_value=start + at):
                talk.say(words)
        # Newest first. A colour, another visitor or a long pause each begins a new line.
        self.assertEqual([page["line"] for page in game.book("Ann")["pages"]], [
            "Wren lit the fire.", "Wren put out the fire.", "The lichen turned gold.",
            "Fern lit the fire.", "Wren lit the fire and put it out."])

    def test_the_spirit_remembers_who_did_it_here(self):
        start = time.time()
        wren, fern = game.Dialogue("Ann", visitor="Wren"), game.Dialogue("Ann", visitor="Fern")
        stranger = game.Dialogue("Ann")
        with patch("time.time", return_value=start):
            self.assertEqual(wren.say("who lit the fire?")["reply"], "Nobody has lit a fire here yet.")
            wren.say("light a fire")
        with patch("time.time", return_value=start + 120):
            wren.invent("sunwake")
            self.assertTrue(wren.confirm(wren.teach("turn gold")["proposal"])["learned"])
        with patch("time.time", return_value=start + 1300):
            stranger.say("put out the fire")
        with patch("time.time", return_value=start + 1320):
            self.assertEqual(fern.say("Who lit the fire?")["reply"], "Wren did, 22 minutes ago.")
            self.assertEqual(wren.say("who lit the fire")["reply"], "You did, 22 minutes ago.")
            self.assertEqual(wren.say("who turned you gold?")["reply"], "You turned me gold, with “sunwake”, 20 minutes ago.")
            self.assertEqual(fern.say("who turned you teal?")["reply"], "Nobody has turned me teal here.")
            self.assertEqual(wren.say("who put out the fire?")["reply"], "A visitor to Ann did, just now.")
        # Another campsite keeps its own memory.
        self.assertEqual(game.Dialogue("Bo").say("who lit the fire?")["reply"], "Nobody has lit a fire here yet.")

    def test_the_kernel_answers_who_taught_and_used_a_word_from_the_forests_history(self):
        self.by_firelight()
        self.taught("Ann", "dewbell means turn gold", name="Wren")
        self.taught("Bo", "silver dusk means turn silver", name="Moss")
        for place, name in (("Ann", "Moss"), ("Bo", None)):
            game.Dialogue(place, visitor=name).say("dewbell")
            game.PENDING.join()
        scout = game.Dialogue("Ann", agent=True)
        scout.say("silver dusk")
        game.PENDING.join()
        issues = len(game.WORLD.issues)
        def ask(question, name=None, about=None):
            answer = game.Dialogue("Ann", visitor=name).respond("say", {"text": question, "about": about})
            return answer["reply"], answer.get("about")
        used = "Moss and a visitor to Bo have used “dewbell”."
        self.assertEqual(ask("who used dewbell?"), (used, "dewbell"))
        self.assertEqual(ask("who used it?", about="dewbell"), (used, "dewbell"))
        self.assertEqual(ask("Who said “dewbell”?", "Moss")[0], "You and a visitor to Bo have used “dewbell”.")
        self.assertEqual(ask("what did Moss teach?"), ("Moss taught me “silver dusk”.", "silver dusk"))
        self.assertEqual(ask("what did I teach?", "Wren")[0], "You taught me “dewbell”.")
        self.assertEqual(ask("who used silver dusk?")[0], "An agent has used “silver dusk”.")
        # Nothing on record, and questions this sentence would not answer.
        for question in ("who used moonrise?", "what did Fern teach?", "when did Moss teach?", "who used spark at night?"):
            self.assertIn("I don’t know.", ask(question)[0], question)
        self.assertEqual(len(game.WORLD.issues), issues)
        self.assertIsNone(game.SPARK.memory.history)

    def test_a_spell_can_put_out_the_fire_after_review(self):
        ann = self.at("Ann")
        ann.say("light a fire, then turn gold")
        ann.invent("close the day")
        review = ann.teach("put out the fire")
        self.assertTrue(ann.confirm(review["proposal"], try_now=False)["learned"])
        preview = game.Dialogue("Bo", agent=True).respond("preview", {"text": "close the day"})
        self.assertEqual(preview["steps"], [{"tool": "douse", "thing": "fire"}])
        self.assertIn("means put out the fire", ann.preview("close the day")["reply"])
        ann.say("close the day")
        here = game.WORLD.of("Ann")
        # The pit stays when its fire is out.
        self.assertEqual((fire(here), "fire pit" in here["things"]), (None, True))

    def test_color_then_put_out_reports_the_final_hearth(self):
        self.at("Bo").say("light a fire")
        turn = self.at("Bo").say("turn teal, then put out the fire")
        receipt = game.look("Bo", issue=turn["issue"])["receipt"]
        self.assertIsNone(fire(game.WORLD.of("Bo")))
        # A color keeps the turn on a line of its own in the Chronicle.
        self.assertEqual([page["line"] for page in game.book("Bo")["pages"]],
                         ["Someone put out the fire. The lichen turned teal.", "Someone lit the fire."])
        self.assertIn("The lichen turned teal.", receipt["line"])
        # The pit has no other way out of the campsite.
        self.assertNotIn("issue", self.at("Bo").say("remove the fire pit"))
        self.assertIn("fire pit", game.WORLD.of("Bo")["things"])

    def test_poll_reads_one_consistent_snapshot(self):
        mark = game.forest("Ann")["mark"]
        world = game.WORLD
        with patch.object(world, "campsites", wraps=world.campsites) as places, patch.object(
            world, "current", wraps=world.current
        ) as turns:
            self.assertTrue(game.forest(mark=mark, since=1, find="Birch")["you"])
            places.assert_not_called()
            turns.assert_called_once()
            game.enter("Birch")
            renamed = game.forest(mark=mark, find="Birch")
            self.assertEqual(next(c["title"] for c in renamed["campsites"] if c["ref"] == "Birch"), "Birch")

    def test_a_name_is_a_path_until_the_forest_regrows(self):
        # A path nobody has taken makes its campsite at once.
        first = game.enter("  Fir ")
        self.assertIs(first["created"], True)
        self.assertNotIn("key", first)
        for name in ("fir", "FIR", " Fir"):
            again = game.enter(name)
            self.assertEqual((again["mark"], again["title"], again["created"]), (first["mark"], "Fir", False))
        self.assertEqual(len(game.WORLD.campsites()), 4)
        game.WORLD = World(game.WORLD.root)
        self.assertEqual(game.enter("Fir")["mark"], first["mark"])
        self.neglect("Ann")
        regrown = game.enter("Fir")
        self.assertIsNone(game.WORLD.over())
        self.assertIs(regrown["created"], True)
        self.assertNotEqual(regrown["mark"], first["mark"])
        self.assertFalse(game.at(first["mark"]))

    def test_trial_needs_a_boolean_and_a_blocked_cast_keeps_the_lesson(self):
        visit = lambda move, **body: game.Dialogue("Ann").respond(move, body)
        for words, trial in [("dewbell", False), ("dewdrop", "false")]:
            review = visit("say", text=f"{words} means light a fire, then turn gold")
            saved = visit("confirm", **review, try_now=trial)
            self.assertTrue(saved["learned"])
            self.assertNotIn("issue", saved)
        review = visit("say", text="ashfall means turn gold, then turn teal")
        trial = visit("confirm", **review, try_now=True)
        receipt = game.forest("Ann", issue=trial["issue"])["receipt"]
        self.assertEqual(receipt["status"], "refused")
        self.assertIn("I learned “ashfall”.", receipt["line"])
        self.assertIn("too dark to see it here", receipt["line"])
        self.assertNotIn("changed", receipt)
        self.assertIn("reading", self.at("Bo").preview("ashfall"))

    def test_two_visits_share_work_but_never_a_pending_lesson(self):
        visit = lambda move, **body: game.Dialogue("Ann").respond(move, body)
        q = visit("say", text="early bird")["question"]
        review = visit("teach", text="put out the fire", question=q)
        self.assertNotIn("question", visit("listen"))
        self.assertNotIn("definition", visit("listen"))
        self.assertTrue(game.Dialogue("Cy").respond("teach", {"question": q})["stale"])
        other = visit("say", text="light a fire, then turn gold")
        confirm = visit("confirm", **review)
        self.assertTrue(confirm["learned"])
        here = game.WORLD.of("Ann")
        self.assertEqual((here["things"], fire(here)), (["fire pit"], None))
        seen = game.forest("Ann", issue=other["issue"])
        self.assertEqual(seen["last"]["id"], confirm["issue"])
        self.assertEqual(seen["receipt"]["id"], other["issue"])
        self.assertNotEqual(seen["last"]["line"], seen["receipt"]["line"])
        self.assertTrue(seen["receipt"]["line"].startswith("I sparked the fire."), seen["receipt"]["line"])
        self.assertNotIn("spell", seen["receipt"])
        result = game.forest("Ann", issue=confirm["issue"])["receipt"]
        self.assertEqual(result["spell"], "early bird")
        self.assertTrue(result["learned"])
        self.assertIn("Fireflies rise from the ashes.", result["line"])
        self.assertIsNone(game.look("Bo", issue=other["issue"])["receipt"])
        self.assertNotIn("issue", visit("confirm", **review))
        self.assertEqual(len(game.book("Ann")["pages"]), 2)
        self.assertFalse((game.WORLD.root / "keys.json").exists())

    def test_a_lesson_can_be_varied_elsewhere(self):
        self.by_firelight()
        visit = lambda move, **body: game.Dialogue("Ann").respond(move, body)
        question = visit("say", text="please turn teal, then evening star")["question"]
        review = visit("teach", text="turn gold", question=question)
        visit("confirm", **review)

        game.SPARK.load_grammar(game.WORLD.root / "grammar.json")
        peer = self.at("Bo")
        self.assertIn("turn gold", peer.preview("evening star")["reply"])
        peer.invent("copper evening")
        self.assertTrue(peer.teach("evening star, then turn copper")["confirm"])
        self.assertIsNone(game.last("Bo"))
        self.assertTrue(self.confirm("Bo")["learned"])
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "copper")
        self.assertIn("issue", visit("say", text="evening star"))
        self.assertEqual(game.WORLD.of("Ann")["lichen"], "gold")
        self.assertNotIn("aurora", game.WORLD.of("Ann"))

    def test_settling_a_ridge_does_not_change_words(self):
        self.by_firelight()
        self.at("Ann").say("bridge song")
        self.at("Ann").teach("turn silver")
        self.confirm("Ann")
        before = self.at("Bo").preview("bridge song")
        for name in ("Dee", "Eli", "Fay"):
            game.enter(name)
        self.assertEqual(game.WORLD.of("Fay")["name"], "ridge")
        self.assertEqual(self.at("Bo").preview("bridge song")["reading"], before["reading"])
        self.at("Bo").say("bridge song")
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "silver")
        self.assertIn("Open that campsite", self.at("Ann").say("turn teal at the ridge")["reply"])
        self.assertNotIn("aurora", game.WORLD.of("Fay"))
        self.assertIn("issue", self.at("Fay").say("turn teal at my campsite"))

    def test_only_the_reviewed_proposal_can_be_published(self):
        self.at("Bo").say("blue dawn")
        first = self.at("Bo").teach("light a fire, then turn gold")
        self.at("Bo").say("after dark")
        second = self.at("Bo").teach("put out the fire")
        for proposal in (None, first["proposal"]):
            stale = self.at("Bo").confirm(proposal)
            self.assertEqual(stale["proposal"], second["proposal"])
            self.assertIn("after dark", stale["reply"])
            self.assertFalse(game.chronicle.lessons(game.WORLD))
            self.assertIsNone(game.last("Bo"))
        self.assertTrue(self.at("Bo").confirm(second["proposal"])["learned"])
        self.assertNotIn("learned", self.at("Bo").confirm(second["proposal"]))
        self.assertEqual(len(game.WORLD.issues), 1)

    def test_edit_and_cancel_are_bound_to_one_question(self):
        # Each request starts with a fresh dialogue, just as it does over HTTP.
        def visit(action, **fields):
            return game.Dialogue("Bo").respond(action, fields)

        question = visit("say", text="blue dawn")["question"]
        review = visit("teach", question=question, text="light a fire, then turn gold")
        self.assertTrue(review["confirm"])
        for invalid in (None, review["proposal"], dict(question, mark="another place")):
            self.assertTrue(visit("teach", question=invalid, text="turn silver")["stale"])
        retry = visit("teach", question=question, text="sing starlight")
        self.assertTrue(retry["ask"])
        self.assertNotIn("proposal", retry)
        edited = visit("teach", question=retry["question"], text="turn silver")
        self.assertNotEqual(review["proposal"], edited["proposal"])
        stale = visit("confirm", **dict(edited, proposal=review["proposal"]))
        self.assertEqual(stale["proposal"], edited["proposal"])
        self.assertNotIn("learned", stale)
        self.assertNotIn("question", visit("cancel", question=question))
        self.assertNotIn("question", visit("listen"))
        self.assertFalse(game.chronicle.lessons(game.WORLD))
        self.assertIsNone(game.last("Bo"))

    def test_preview_reports_only_public_actions_without_acting(self):
        talk = self.at("Ann")
        talk.say("evening rest")
        review = talk.teach("light a fire, then turn gold, then put out the fire")
        talk.confirm(review["proposal"], try_now=False)
        preview = game.Dialogue("Bo", agent=True).respond("preview", {"text":"evening rest"})
        self.assertEqual(preview["steps"], [{"tool":"spark", "thing":"fire"},
                                            {"tool":"tint", "thing":"gold"}, {"tool":"douse", "thing":"fire"}])
        self.assertTrue(preview["reading"])
        self.assertIsNone(game.last("Bo"))

    def test_saving_a_lesson_without_trying_it_leaves_the_campsite_alone(self):
        game.enter("Pine Hollow")
        before = game.WORLD.campsites()
        words = "first glow"
        question = game.Dialogue("Pine Hollow").respond("say", {"text": words})["question"]
        review = game.Dialogue("Pine Hollow").respond("teach", dict(question=question, text="light a fire, then turn gold"))
        self.assertTrue(review["reply"].endswith("Shall I remember it for the whole forest and try it here?"))
        self.assertNotIn("warning", review)
        self.assertFalse(chronicle.lessons(game.WORLD))
        self.assertFalse(game.WORLD.issues)
        saved = game.Dialogue("Pine Hollow").respond("confirm", dict(review, source="save"))
        self.assertTrue(saved["learned"])
        self.assertNotIn("issue", saved)
        self.assertFalse(game.WORLD.issues)
        self.assertEqual(game.WORLD.campsites(), before)
        self.assertEqual(self.at("Pine Hollow").preview(words)["reply"], "“first glow” means light a fire, then turn gold. I learned those words at Pine Hollow.")

    def test_a_preview_changes_nothing_anywhere(self):
        ann = self.at("Ann")
        meaning = "light a fire, then turn gold, then turn teal, then turn silver, then turn teal"
        ann.invent("emberveil")
        review = ann.teach(meaning)
        self.assertTrue(ann.confirm(review["proposal"], try_now=False)["learned"])
        for title in ("Glen", "Reed", "Fern", "Willow"):
            game.enter(title)
        self.assertEqual(game.SPARK.known()[0]["ok"], 0)
        before = game.WORLD.campsites()
        with patch.object(game.WORLD, "put", wraps=game.WORLD.put) as write:
            here = self.at("Bo").preview("emberveil")
            there = self.at("Willow").respond("preview", {"text": "emberveil"})
            write.assert_not_called()
        self.assertEqual(game.WORLD.campsites(), before)
        self.assertFalse(game.WORLD.issues)
        self.assertEqual(here["sprig"], there["sprig"])
        self.assertEqual(here["reply"], f"“emberveil” means {meaning}. I learned those words at Ann.")
        self.assertEqual(there["reply"], here["reply"])
        self.assertIn("issue", self.at("Willow").respond("say", dict(there, text="emberveil")))
        self.assertEqual(game.WORLD.of("Willow")["lichen"], "teal")
        self.assertEqual(fire(game.WORLD.of("Willow")), "burning")
        self.assertEqual(game.SPARK.known()[0]["ok"], 1)

    def test_steps_named_in_one_line_are_reviewed_like_a_definition(self):
        ann = self.at("Ann")
        before = self.seen("Ann")
        review = ann.say("light a fire, then turn gold, then turn teal. Let's call that hearthen")
        self.assertTrue(review.get("confirm"), review)
        self.assertEqual(review["definition"], "light a fire, then turn gold, then turn teal")
        self.assertTrue(review["reply"].startswith("“hearthen” means light a fire, then turn gold, then turn teal."), review["reply"])
        self.assertEqual(self.seen("Ann"), before)
        self.assertTrue(ann.confirm(review["proposal"])["learned"])
        self.assertIn("hearthen", game.forest("Ann")["phrases"])
        self.assertEqual((game.WORLD.of("Ann")["things"], game.WORLD.of("Ann")["lichen"]), (["fire pit"], "teal"))

    def test_confirmation_rechecks_the_other_clauses(self):
        self.by_firelight()
        self.at("Ann").say("quiet evening")
        self.at("Ann").teach("turn copper")
        self.confirm("Ann")
        self.at("Bo").say("quiet evening, then flowers bloom")
        review = self.at("Bo").teach("put out the fire")
        self.assertIn("turn copper", review["reply"])
        self.repair("Ann")
        self.at("Ann").teach("turn teal")
        self.confirm("Ann")
        revised = self.at("Bo").confirm(review["proposal"])
        self.assertIn("turn teal", revised["reply"])
        self.assertNotEqual(revised["proposal"], review["proposal"])
        self.assertNotIn("flowers bloom", game.forest("Bo")["phrases"])
        self.assertIsNone(game.last("Bo"))
        self.assertTrue(self.at("Bo").confirm(revised["proposal"])["learned"])
        bo = game.WORLD.of("Bo")
        self.assertEqual((bo.get("lichen"), fire(bo)), ("teal", None))
        self.assertEqual(game.chronicle.lessons(game.WORLD)[-1]["woven_from"], [])
        self.assertIn("I learned “flowers bloom”", game.last("Bo")["line"])
        self.assertFalse(game.forest("Bo")["last"]["composed"])
        self.at("Cy").say("flowers bloom")
        self.assertNotIn("lichen", game.WORLD.of("Cy"))

    def test_a_compound_lesson_keeps_every_word(self):
        self.by_firelight()
        self.at("Ann").say("evening bells")
        self.at("Ann").teach("turn teal")
        self.confirm("Ann")
        self.at("Bo").say("evening bells, then autumn garden")
        self.at("Bo").teach("turn gold")
        learned = self.confirm("Bo")
        self.assertNotIn("taught_by", learned)
        self.assertIn("evening bells", game.forest("Ann", since=0)["echoes"][0][1])
        self.at("Cy").say("evening bells, then autumn garden")
        self.assertEqual(game.WORLD.of("Cy").get("lichen"), "gold")

    def test_map_requires_exact_names_and_keeps_discoveries_local(self):
        game.enter("Mosslight")
        game.enter("Étoile du Soir")
        self.assertFalse(game.forest("")["campsites"])
        self.assertEqual([c["ref"] for c in game.forest("Mosslight")["campsites"]], ["Mosslight"])
        for query in ("birch campsite", "Étoile", "meadow", ""):
            unseen = game.forest("", find=query)
            self.assertIsNone(unseen["match"])
            self.assertFalse(unseen["campsites"])
        found = game.forest("", find="  e\u0301toile  DU soir ")
        place, = found["campsites"]
        self.assertEqual(found["match"], place["name"])
        self.assertEqual(place["title"], "Étoile du Soir")
        trail = [place["mark"]]
        self.assertEqual(len(game.forest("Mosslight", known=trail)["campsites"]), 2)
        self.assertEqual(len(game.forest("Mosslight")["campsites"]), 1)
        self.assertFalse(game.WORLD.issues)
        self.assertEqual(game.forest("", known=trail)["campsites"][0]["title"], "Étoile du Soir")
        # Looking from a campsite shows the other one only when it is named.
        self.assertEqual([c["title"] for c in game.look("Mosslight", find="Étoile du Soir")["neighbours"]], ["Étoile du Soir"])
        self.assertFalse(game.look("Mosslight", find="Étoile")["neighbours"])

    def test_map_does_not_reveal_a_new_forest_or_the_end_of_an_unknown_place(self):
        game.enter("Mosslight")
        known = [game.forest("", find="Mosslight")["campsites"][0]["mark"]]
        self.at("Mosslight").say("light a fire, then turn gold")
        self.assertEqual(game.forest("Bo")["fires"], 1)
        self.assertNotIn("news", game.forest("Bo"))
        self.assertTrue(game.forest("", known=known)["campsites"][0]["lit"])
        self.neglect("Bo")
        self.assertFalse(game.forest("", find="Mosslight")["campsites"])
        self.assertEqual(len(game.forest("", known=known)["campsites"]), 1)
        game.enter("Mosslight")
        self.assertFalse(game.forest("", known=known)["campsites"])

    def fade(self, name):
        """Let the ten minutes pass that fireflies stay over a fire put out."""
        here = game.WORLD.of(name)
        for moment in {"kindled", "tended", "out"} & here.keys(): here[moment] -= game.FIREFLY_SECONDS
        game.WORLD.keep(here)

    def test_a_light_leads_where_its_name_would_and_makes_nothing(self):
        from stewardship import snapshot
        game.enter("Mosslight")
        self.at("Mosslight").say("light a fire")
        seen = game.forest("")
        token, = filter(None, seen["lights"])
        self.assertTrue(seen["glades"][seen["lights"].index(token)])
        saved = snapshot(game.WORLD.root), game.WORLD.campsites(), len(game.WORLD.issues)
        arrived = game.follow(token)
        self.assertEqual(arrived, {"title": "Mosslight", "mark": game.forest("Mosslight")["mark"],
                                   "campsite": game.WORLD.of("Mosslight")["name"], "created": False})
        self.assertEqual(arrived, game.enter("Mosslight"))
        self.assertEqual(arrived, game.follow(token, "Fern"))
        self.assertEqual(saved, (snapshot(game.WORLD.root), game.WORLD.campsites(), len(game.WORLD.issues)))
        # The one who followed is where the one who knew the name is, and can tend the fire or put it out.
        self.assertEqual(game.at(arrived["mark"]), "Mosslight")
        follower = game.Dialogue(game.at(arrived["mark"]))
        self.assertEqual(follower.say("turn gold")["reply"], "Watch.")
        self.assertEqual(fire(game.WORLD.of("Mosslight")), "burning")
        self.assertTrue(game.WORLD.of("Mosslight").get("kindled"))
        self.assertEqual(follower.say("put out the fire")["reply"], "Watch.")
        self.assertEqual(fire(game.WORLD.of("Mosslight")), None)
        # The fireflies over it lead there too, until they have gone. Its name always does.
        self.assertEqual(game.forest("")["lights"], seen["lights"])
        self.assertEqual(game.follow(token), arrived)
        self.fade("Mosslight")
        self.assertEqual(game.forest("")["lights"], [None] * 4)
        self.assertEqual(game.follow(token), {"reply": game.GONE})
        self.assertEqual(game.enter("Mosslight"), arrived)
        self.assertEqual(len(game.WORLD.campsites()), 4)

    def test_a_light_tells_nothing_but_the_way(self):
        game.enter("Mosslight")
        ann = self.at("Mosslight")
        dark = game.forest("")
        self.assertEqual(dark["lights"], [None] * 4)
        # A word taught in the dark shows nothing from above.
        ann.invent("early lace"); ann.teach("light a fire"); ann.confirm(ann.question.version, try_now=False)
        self.assertEqual(game.forest("")["lights"], [None] * 4)
        self.assertFalse(any(game.forest("")["glades"]))
        ann.say("spark")
        self.by_firelight()
        ann.invent("evening lace"); ann.teach("turn teal"); self.confirm("Mosslight")
        ann.say("evening lace")
        mark = game.forest("Mosslight")["mark"]
        for viewer in ("", "Bo"):
            seen = game.forest(viewer)
            self.assertEqual(len(seen["lights"]), len(seen["glades"]))
            self.assertEqual([bool(t) for t in seen["lights"]], seen["glades"])
            token = seen["lights"][[c["ref"] for c in game.WORLD.campsites()].index("Mosslight")]
            told = json.dumps(seen)
            for hidden in ("Mosslight", mark, "evening lace"):
                self.assertNotIn(hidden, told)
            self.assertNotIn("Mosslight", [c["ref"] for c in seen["campsites"]])
            self.assertIsNone(seen["memory"])
            # It is not a bookmark. It opens no poll, selects no place and stands in for no mark.
            self.assertEqual(len(game.forest(viewer, known=[token], focus=token)["campsites"]), len(seen["campsites"]))
            self.assertEqual(game.at(token), "")
            self.assertFalse(game.forest(mark=token)["you"])
            self.assertIsNone(game.forest(viewer, find=token)["match"])
        self.assertNotEqual(token, mark)
        # Arriving by a light is arriving, no more: the same words wait there as for one who came by name.
        self.assertEqual(sorted(game.follow(token)), ["campsite", "created", "mark", "title"])
        def arrival(entry):
            view = game.forest(mark=entry["mark"])
            del view["age"], view["standing"]
            return view
        self.assertEqual(arrival(game.follow(token)), arrival(game.enter("Mosslight")))

    def test_the_forest_shows_anyone_how_each_fire_burns_and_nothing_of_the_rest(self):
        index = [c["ref"] for c in game.WORLD.campsites()].index("Ann")
        def shown():
            views = [game.forest(viewer) for viewer in ("", "Ann", "Bo")]
            seen = [[view[key] for key in ("glades", "stages", "urgencies")] for view in views]
            self.assertEqual(seen[0], seen[1]); self.assertEqual(seen[0], seen[2])
            glades, stages, urgencies = seen[0]
            self.assertEqual(glades, [stage is not None for stage in stages])
            self.assertEqual(len(urgencies), len(stages))
            # No other campsite is given away: its place in each list says nothing.
            for values in (stages, urgencies):
                self.assertFalse(any(v is not None for i, v in enumerate(values) if i != index))
            return stages[index], urgencies[index]
        self.assertEqual(shown(), (None, None))
        self.at("Ann").say("light a fire")
        now = game.time.time()
        def left(seconds):
            ann = game.WORLD.of("Ann")
            ann.update(kindled=now - seconds)
            game.WORLD.keep(ann)
        with patch.object(game.time, "time", return_value=now):
            hour = 3600
            for seconds, stage, near in ((60, "burning", None), (17 * hour, "burning", None), (18 * hour, "wild", 0), (21 * hour, "wild", .5),
                                         (21.2 * hour, "wild", .55), (22.8 * hour, "wild", .8), (24 * hour - 1, "wild", 1)):
                left(seconds)
                self.assertEqual(shown(), (stage, near), seconds)
            left(21 * hour)
            self.at("Ann").say("put out the fire")
            self.assertEqual(shown(), (None, None), "a fire put out burns no longer")
            self.assertTrue(game.forest("")["doused"][index])

    def test_a_light_that_has_gone_leads_nowhere_and_never_makes_a_campsite(self):
        game.enter("Mosslight")
        ann = self.at("Mosslight")
        ann.say("light a fire")
        token, = filter(None, game.forest("")["lights"])
        def nowhere(light, visitor=None):
            places = game.WORLD.campsites()
            self.assertEqual(game.follow(light, visitor), {"reply": game.GONE})
            self.assertEqual(game.WORLD.campsites(), places)
        for light in (None, "", 7, [token], {"light": token}, token[:-1], token + "0", "Mosslight", game.forest("Mosslight")["mark"]):
            nowhere(light)
        self.assertIn("mark", game.follow(token))
        self.assertNotIn("mark", game.follow(token, "the spirit"))
        # Put out between seeing the light and choosing it: fireflies stay over it a while, and then nothing does.
        ann.say("put out the fire")
        seen = game.forest("")
        self.assertEqual([bool(t) for t in seen["lights"]], seen["doused"])
        self.assertFalse(any(seen["glades"]))
        self.assertEqual(game.follow(token)["title"], "Mosslight")
        self.fade("Mosslight")
        nowhere(token)
        # Lit again, it leads there again.
        ann.say("light a fire")
        self.assertEqual(game.follow(token)["title"], "Mosslight")
        # A forest lost to fire has no lights. The one grown after it gives each fire another.
        self.neglect("Bo")
        over = game.forest("")
        self.assertEqual(over["lights"], [None] * 4)
        self.assertEqual(game.follow(token), {"reply": over["over"]["line"]})
        self.assertTrue(game.WORLD.over())
        game.enter("Mosslight")
        self.assertEqual(len(game.WORLD.campsites()), 1)
        nowhere(token)
        self.at("Mosslight").say("light a fire")
        again, = filter(None, game.forest("")["lights"])
        self.assertNotEqual(again, token)
        nowhere(token)
        self.assertEqual(game.follow(again)["title"], "Mosslight")
        self.assertEqual(len(game.WORLD.campsites()), 1)

    def test_fires_on_one_spot_are_followed_apart_by_many_at_once(self):
        for name in ("Dee", "Eve"):
            self.assertTrue(game.enter(name, [40, -30])["created"])
            self.at(name).say("light a fire")
        seen = game.forest("")
        self.assertEqual(seen["spots"].count([40, -30]), 2)
        tokens = [t for t in seen["lights"] if t]
        self.assertEqual(len(set(tokens)), 2)
        self.assertEqual({game.follow(t)["title"] for t in tokens}, {"Dee", "Eve"})
        arrivals = []
        def arrive(token):
            arrivals.append((token, game.follow(token)["title"]))
        crowd = [threading.Thread(target=arrive, args=(tokens[n % 2],)) for n in range(16)]
        for visitor in crowd: visitor.start()
        for visitor in crowd: visitor.join()
        self.assertEqual(len(arrivals), 16)
        self.assertEqual(len({title for _, title in arrivals}), 2)
        self.assertEqual(len({token: title for token, title in arrivals}), 2)
        self.assertEqual(len(game.WORLD.campsites()), 5)

    def test_arrival_remembers_only_a_witnessed_effect_here(self):
        self.by_firelight()
        ann, bo = self.at("Ann"), self.at("Bo")
        self.assertIsNone(game.forest("Ann")["arrival_memory"])
        self.assertTrue(ann.invent("moonbeam")["ask"])
        review = ann.teach("turn silver, then turn teal")
        learned = ann.confirm(review["proposal"], try_now=False)
        self.assertTrue(learned["learned"])
        self.assertIn("moonbeam", game.forest("Ann")["phrases"])
        self.assertIsNone(game.forest("Ann")["arrival_memory"])
        bo.say("turn silver")
        use = bo.say("moonbeam")
        visit = game.forest("Bo")
        self.assertEqual(visit["arrival_memory"], {
            "mark": visit["mark"], "words": "moonbeam", "trace": f"{use['issue']}:lichen", "who": "Someone",
            "change": "Someone turned my lichen teal.", "sprig": learned["sprig"],
            "conditions": game.FIRE_TEXT["burning"],
        })
        self.assertIsNone(visit["memory"])
        self.assertIsNone(game.forest("Ann", find="Bo")["arrival_memory"])
        ask = {"text": "What words did they use?", "observed": visit["last"]["id"]}
        answer = game.Dialogue("Bo").respond("say", ask)
        self.assertEqual(answer, {"reply": "Someone turned my lichen teal. They said “moonbeam”.", "about": "moonbeam",
                                  "arrival": visit["arrival_memory"]["trace"], "sprig": learned["sprig"]})
        self.assertEqual(game.Dialogue("Bo").respond("say", {**ask, "text": "What words did they use to turn teal?"}), answer)
        self.assertNotIn("about", game.Dialogue("Ann").respond("say", ask))
        bo.say("turn silver")
        self.assertIsNone(game.forest("Bo")["arrival_memory"])
        self.assertNotIn("moonbeam", game.Dialogue("Bo").respond("say", ask)["reply"])
        bo.say("moonbeam, then light a fire")
        bo.say("moonbeam")  # The direct attempt changed nothing.
        self.assertIsNone(game.forest("Bo")["arrival_memory"])

    def test_return_names_a_surviving_weaving(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.say("mothlight means turn teal and turn gold")
        first = self.confirm("Ann")["issue"]
        before = game.forest("Ann")["arrival_memory"]
        self.assertNotIn("woven", before)
        ann.say("silverwing means mothlight, then turn silver")
        cast = self.confirm("Ann")
        visit = game.forest("Ann", after=first)
        memory = visit["arrival_memory"]
        self.assertEqual(memory["woven"], "Someone wove “mothlight” into “silverwing” and turned my lichen silver.")
        ask = dict(text="What changed while I was away?", after=first, observed=cast["issue"], arrival=memory["trace"])
        answer = game.Dialogue("Ann").respond("say", ask)
        self.assertEqual(answer["reply"], memory["woven"])
        self.assertEqual(answer["about"], "silverwing")
        self.assertEqual(game.last("Ann")["id"], cast["issue"])
        self.assertNotIn("woven", game.forest("Ann", after=cast["issue"])["arrival_memory"])
        self.assertIn("Nothing has changed", ann.say("What changed?", after=cast["issue"])["reply"])

    def test_a_greeting_goes_stale_when_what_it_described_fades(self):
        ann = self.at("Ann")
        ann.say("amber hush means light a fire, then turn gold")
        cast = self.confirm("Ann")["issue"]
        greeting = game.forest("Ann")["arrival_memory"]
        self.assertEqual(greeting["trace"], f"{cast}:fire pit")
        ask = dict(text="What words did they use?", observed=cast, arrival=greeting["trace"])
        self.assertIn("amber hush", game.Dialogue("Ann").respond("say", ask)["reply"])
        out = ann.say("put out the fire")["issue"]
        # The lichen is what is left to tell of, and the old greeting no longer answers for the fire.
        self.assertEqual(game.forest("Ann")["arrival_memory"]["trace"], f"{cast}:lichen")
        self.assertEqual(game.Dialogue("Ann")._arrival_reply(False, out, greeting["trace"], None),
                         {"reply": "I can’t tell which words they used here."})

    def test_return_questions_only_recount_local_changes(self):
        self.by_firelight()
        ann = self.at("Ann")
        self.assertIn("Nothing has changed", ann.say("What changed?")["reply"])
        ann.say("moonbeam means turn teal")
        first = self.confirm("Ann")["issue"]
        self.at("Bo").say("turn teal")
        self.assertIn("Nothing has changed", ann.say("What changed?", after=first)["reply"])
        ann.say("turn gold")
        self.assertEqual(ann.say("What changed?", after=first)["reply"], "The lichen turned gold.")
        ann.say("turn green")
        self.assertNotIn("moonbeam", ann.say("What changed?", after=first)["reply"])

    def test_arrival_does_not_credit_replaced_or_vanished_details(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.say("put out the fire")
        ann.invent("gold garden")
        ann.teach("light a fire, then turn gold")
        self.confirm("Ann")
        self.assertEqual(game.forest("Ann")["arrival_memory"]["change"], "Someone sparked the fire here.")
        ann.say("put out the fire, then light a fire")
        self.assertEqual(game.forest("Ann")["arrival_memory"]["change"], "Someone turned my lichen gold.")
        ann.say("turn green")
        self.assertIsNone(game.forest("Ann")["arrival_memory"])
        self.assertEqual(game.forest("", find="Ann")["memory"]["words"], "gold garden")
        ann.say("turn gold")
        self.assertIsNone(game.forest("Ann")["arrival_memory"])

    def test_arrival_question_does_not_switch_to_a_newer_spell(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.say("mothlight means turn teal")
        first = self.confirm("Ann")
        ann.say("moonbeam means turn silver")
        self.confirm("Ann")
        visitor = game.Dialogue("Ann")
        stale = visitor.respond("say", {"text": "What did they say?", "observed": first["issue"]})
        self.assertNotIn("about", stale)
        self.assertNotIn("moonbeam", stale["reply"])
        self.assertEqual(visitor.respond("say", {"text": "What words?"})["about"], "moonbeam")

    def test_arrival_needs_a_live_hearth_and_the_words_that_lit_it(self):
        ann = self.at("Ann")
        def greeting(): return (game.forest("Ann")["arrival_memory"] or {}).get("change")
        def touched(): self.assertEqual(ann.respond("touch", {}), {"reply": "The fire settles."})
        ann.say("light a fire")
        self.assertIsNone(greeting())
        touched()
        self.assertIsNone(greeting(), "a touch earns no words any credit")
        ann.say("put out the fire")
        ann.invent("wake the coals")
        ann.teach("light a fire")
        self.confirm("Ann")
        with patch("time.time", return_value=game.WORLD.of("Ann")["kindled"] + WILD_SECONDS):
            self.assertEqual(greeting(), "Someone sparked the fire here.")
            touched()
            self.assertEqual(greeting(), "Someone sparked the fire here.", "nor takes it away")
            ann.say("put out the fire")
            self.assertIsNone(greeting())
            self.assertEqual(game.forest("", find="Ann")["memory"]["words"], "wake the coals")
            ann.say("light a fire")
            self.assertTrue(game.lit(game.WORLD.of("Ann")))
            self.assertIsNone(greeting())

    def test_arrival_and_inspection_leave_the_saved_forest_untouched(self):
        self.by_firelight()
        from stewardship import snapshot
        ann = self.at("Ann")
        ann.invent("evening lace")
        ann.teach("turn teal")
        self.confirm("Ann")
        def saved():
            return snapshot(game.WORLD.root), game.WORLD.of("Ann"), game.SPARK.known(), game.book("Ann")
        initial = saved()
        for _ in range(2):
            mark = game.enter("Ann")["mark"]
            self.assertEqual(game.forest(mark=mark)["arrival_memory"]["words"], "evening lace")
            visitor = game.Dialogue("Ann")
            self.assertEqual(visitor.respond("book", {}), initial[-1])
            self.assertEqual(visitor.respond("say", {"text": "Which spell did they cast?"})["about"], "evening lace")
            self.assertIn("reading", visitor.respond("preview", {"text": "evening lace"}))
            visitor.respond("cancel", {})
        self.assertEqual(initial, saved())

    def test_map_memory_follows_visible_changes_without_playing_a_turn(self):
        self.by_firelight()
        game.enter("Ember Vale")
        self.at("Ember Vale").say("put out the fire")
        for phrase, meaning in [("wake the coals", "light a fire"), ("evening lace", "turn teal")]:
            self.at("Ember Vale").invent(phrase)
            self.at("Ember Vale").teach(meaning)
            self.confirm("Ember Vale")
        home = game.WORLD.of("Ember Vale")
        before = (len(game.WORLD.issues), game.SPARK.known())
        place = game.forest("", find="Ember Vale")["campsites"][0]
        mark = place["mark"]
        self.assertIsNone(game.forest("", focus=mark)["memory"])
        self.assertIsNone(game.forest("", known=[mark])["memory"])
        # The other campsites were lit a moment earlier. Stay inside the first fire's day, or the forest is gone.
        first = min(c["kindled"] for c in game.WORLD.campsites())
        for elapsed in (1, WILD_SECONDS, LOOSE_SECONDS - 1 - (home["kindled"] - first)):
            with patch("time.time", return_value=home["kindled"] + elapsed):
                memory = game.forest("", known=[mark], focus=mark)["memory"]
                self.assertEqual(memory["words"], "wake the coals")
                # A greeting recalls the newest change instead.
                self.assertEqual(game.forest("Ember Vale")["arrival_memory"]["words"], "evening lace")
                self.assertEqual(memory["mark"], mark)
                self.assertEqual(len(memory["sprig"]), 2)
        # Reading the forest plays no turn, however late it is.
        self.assertEqual(game.WORLD.of("Ember Vale"), home)
        self.assertEqual((len(game.WORLD.issues), game.SPARK.known()), before)
        self.assertIsNone(game.last("Bo"))
        self.at("Ember Vale").say("put out the fire")
        self.assertEqual(game.forest("", known=[mark], focus=mark)["memory"]["words"], "evening lace")
        self.assertEqual(game.forest("", find="Ember Vale")["memory"]["words"], "evening lace")

    def test_return_by_name_does_not_recommend_remote_spells(self):
        game.enter("Cinder Vale"); game.enter("Night Pines")
        for player in ("Night Pines", "Bo", "Cinder Vale"):
            self.at(player).say("light a fire, then turn gold")
        for player, words, meaning in [("Night Pines", "wake the coals", "turn teal"),
                                       ("Bo", "welcome home", "wake the coals, then turn gold")]:
            self.at(player).invent(words)
            self.at(player).teach(meaning)
            self.assertTrue(self.confirm(player)["learned"])
        before = (len(game.WORLD.issues), game.SPARK.known(), self.at("Cinder Vale").about, game.WORLD.campsites())
        self.assertFalse(game.forest("", find="Cinder")["campsites"])
        visit = game.forest("", find="Cinder Vale")
        self.assertIsNone(visit["you"])
        self.assertIsNone(visit["memory"])  # Neither expression has been used here.
        self.assertNotIn("fire_words", visit["campsites"][0])
        for words in ("wake the coals", "welcome home"):
            self.assertNotIn(words, json.dumps(visit))
            self.assertNotIn(words, json.dumps(game.forest("Cinder Vale")))
        self.assertEqual(before, (len(game.WORLD.issues), game.SPARK.known(), self.at("Cinder Vale").about, game.WORLD.campsites()))

    def test_map_shows_the_same_partial_change_as_the_chronicle(self):
        self.by_firelight()
        self.at("Ann").invent("hearthside gathering")
        self.at("Ann").teach("light a fire, then turn gold")
        self.confirm("Ann")
        self.at("Bo").say("turn gold")
        self.at("Bo").say("put out the fire")
        self.at("Bo").say("hearthside gathering")
        memory = game.forest("Cy", find="Bo")["memory"]
        self.assertIn("gold", memory["meaning"])
        self.assertEqual(memory["change"], "Someone sparked the fire.")
        self.assertEqual(memory["change"], game.book("Bo")["pages"][0]["line"])
        moments = self.words("Ann")[0]["memory"]["moments"]
        self.assertIn("gold", moments[0]["change"])
        self.assertEqual(moments[-1]["change"], memory["change"])

    def test_spell_story_survives_regrowth_and_shows_partial_uses(self):
        self.by_firelight()
        words = "hearthside gathering"
        game.enter("Vale")
        ann = self.at("Vale")
        ann.invent(words)
        ann.teach("light a fire, then turn gold")
        self.assertTrue(ann.confirm(ann.question.version, try_now=False)["learned"])
        self.neglect("Bo")
        for name in ("Brook", "Dale", "Grove"):
            game.enter(name)
            if name != "Grove": self.at(name).say("turn gold, then put out the fire")
            self.at(name).say(words)
        book = game.book("Grove")
        story = book["words"][1]
        self.assertEqual(story["origin"]["where"], "at Vale")
        self.assertEqual(story["origin"]["forest"], 1)
        scenes = story["memory"]["moments"]
        self.assertEqual([m["title"] for m in scenes], ["Brook", "Dale", "Grove"])
        self.assertTrue(all(m["meaning"] == story["origin"]["meaning"] for m in scenes))
        self.assertTrue(all(m["forest"] == 2 and m["taught"] == "at Vale" for m in scenes))
        self.assertEqual(scenes[1]["change"], "Someone sparked the fire.")
        self.assertIn("gold", scenes[2]["change"])
        self.assertEqual(game.book("Grove"), book)
        game.enter("Vale")
        self.assertIsNone(game.book("Vale")["chapters"][0]["words"][0]["memory"])

    def test_spell_story_keeps_endpoints_and_a_weaving_among_many_visits(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.invent("river veil")
        ann.teach("turn teal")
        self.confirm("Ann")
        ann.invent("pale morning")
        ann.teach("river veil, then turn silver")
        ann.confirm(ann.question.version, try_now=False)
        for i in range(9):
            place = f"Leaf {i}"
            game.enter(place)
            self.at(place).say("pale morning" if i == 7 else "river veil")
        memory = self.words("Ann")[0]["memory"]
        self.assertEqual(memory["places"], 10)
        scenes = memory["moments"]
        self.assertEqual(len(scenes), 6)
        self.assertEqual([scenes[0]["title"], scenes[-1]["title"]], ["Ann", "Leaf 8"])
        nested, = [m for m in scenes if m["nested"]]
        self.assertEqual(nested["words"], "pale morning")
        self.assertEqual(nested["meaning"], "turn teal, then turn silver")
        self.assertIn("silver", nested["change"])

    def test_map_only_quotes_live_exact_and_effective_uses(self):
        self.by_firelight()
        game.enter("Stillwater")
        self.at("Ann").invent("sunthread")
        self.at("Ann").teach("turn teal")
        self.confirm("Ann")
        def memory(): return game.forest("", find="Stillwater")["memory"]
        self.at("Stillwater").say("turn gold, then sunthread")
        self.assertIsNone(memory())
        self.at("Stillwater").say("sunthread")  # unchanged
        self.assertIsNone(memory())
        self.at("Stillwater").say("turn plum")
        self.at("Stillwater").say("sunthread")
        self.assertEqual(memory()["meaning"], "turn teal")
        self.repair("Stillwater")
        self.at("Stillwater").teach("turn silver")
        self.confirm("Stillwater")
        self.assertEqual(memory()["meaning"], "turn silver")

    def test_everyday_clauses_are_reviewed_on_both_sides_of_a_lesson(self):
        self.by_firelight()
        lichen = lambda c: c.get("lichen")
        for name, request, plan, effect, after in (
            ("Ann", "Turn teal, then moonlichen", "turn teal, then turn silver", lichen, "silver"),
            ("Bo", "Mistbloom, then put out the fire", "turn silver, then put out the fire", fire, None),
        ):
            talk = self.at(name)
            self.assertTrue(talk.say(request).get("ask"))
            review = talk.teach("turn silver")
            self.assertIn(f"For the whole request I'll {plan}.", review["reply"])
            self.assertNotEqual(effect(game.WORLD.of(name)), after)
            self.assertIn("issue", self.confirm(name))
            self.assertEqual(effect(game.WORLD.of(name)), after)
            self.assertEqual(game.WORLD.of(name)["lichen"], "silver")

    def test_everyday_definitions_can_be_reviewed_corrected_and_composed(self):
        ann = self.at("Ann")
        review = ann.respond("say", dict(text="Nightfall means turn gold, then turn teal"))
        self.assertTrue(review.get("confirm"), review)
        self.assertIn("turn gold, then turn teal", review["reply"])
        edit = game.Dialogue("Ann").respond("teach", dict(review, text="just teal"))
        self.assertEqual(edit["definition"], "turn teal")
        review = game.Dialogue("Ann").respond("teach", dict(edit, text="turn gold"))
        self.assertTrue(game.Dialogue("Ann").respond("confirm", dict(review, source="save"))["learned"])
        child = ann.respond("say", dict(text="Daybreak means light a fire, then turn silver, then nightfall"))
        self.assertTrue(child.get("confirm"), child)
        self.assertTrue(game.Dialogue("Ann").respond("confirm", dict(child, source="save"))["learned"])
        self.assertFalse(game.WORLD.issues)
        parent, descendant = chronicle.lessons(game.WORLD)
        self.assertEqual(descendant["woven_from"], [parent["revision"]])
        self.assertIn("issue", self.at("Bo").say("daybreak"))
        self.assertEqual(game.last("Bo")["spoken"], "daybreak")
        self.assertEqual((game.WORLD.of("Bo")["things"], game.WORLD.of("Bo")["lichen"]), (["fire pit"], "gold"))

    def test_courtesy_and_conditions_never_turn_into_a_simpler_request(self):
        for request in ("turn gold beyond the hedge", "put out the fire for the next visitors"):
            for prefix in ("", "Please ", "Please, ", "Could you ", "Could you, ", "Can you ", "Can you please "):
                reply = self.at("Ann").say(prefix + request)
                self.assertNotIn("issue", reply)
                # A plain request is asked about whole. A question is only answered.
                if not prefix.startswith("C"): self.assertIn(f"“{request}” is new to me.", reply["reply"])
                self.at("Ann").cancel()
        self.assertFalse(game.WORLD.issues)

    def test_courtesy_comma_and_equivalent_action_lists(self):
        talk = self.at("Ann")
        self.assertIn("issue", talk.say("Please, light a fire, then turn gold."))
        self.assertEqual(game.WORLD.of("Ann")["things"], ["fire pit"])
        for link in (" and ", ", then ", ", "):
            talk = self.at("Bo")
            request = link.join(("light a fire, then turn gold", "turn gold", "moonlichen"))
            self.assertTrue(talk.say(request).get("ask"))
            review = talk.teach("turn silver")
            self.assertIn("light a fire, then turn gold, then turn gold, then turn silver", review["reply"])
            talk.cancel()
            self.assertIsNone(game.last("Bo"))
            unclear = link.join(("light a fire, then turn gold", "turn gold", "lead the way home"))
            self.assertEqual(set(talk.say(unclear)), {"reply"})
            self.assertIsNone(talk.question)
        self.assertEqual(set(talk.say("First, light a fire, then turn gold beyond the hedge, then turn gold.")), {"reply"})
        self.assertIsNone(talk.question)
        self.assertIsNone(game.last("Bo"))

    def test_clarification_neither_acts_nor_starts_a_lesson(self):
        for agent in (True, False):
            talk = game.Dialogue("Bo", agent=agent)
            for words in ("Light a fire, then turn gold, then lead the way home.",
                          "Turn gold beside the fire on the ridge, then light a fire, then turn gold."):
                reply = talk.respond("say", dict(text=words))
                self.assertEqual(set(reply), {"reply"}, reply)
                self.assertIsNone(talk.question)
                self.assertFalse(game.WORLD.issues)
            self.assertTrue(talk.say("silver dusk").get("ask"))
        self.assertIn("issue", self.at("Bo").say("Light a fire, then turn gold."))

    def test_ordinary_wording_keeps_the_entire_request_and_local_conditions(self):
        for name in ("Dale", "Eve", "Fay", "Glen"):
            game.enter(name)
        words = "Light a fire, then turn gold, then turn teal."
        self.assertIn("issue", self.at("Ann").say(words))
        self.assertFalse(game.WORLD.over())
        self.assertEqual(game.WORLD.of("Ann")["lichen"], "teal")
        self.assertIn("issue", self.at("Glen").say(words))
        self.assertEqual(game.last("Glen")["outcome"], "changed")
        self.assertIsNone(game.WORLD.over())
        self.assertFalse(chronicle.lessons(game.WORLD))

    def test_conversation_leaves_the_forest_alone_and_spells_take_priority(self):
        self.by_firelight()
        ann = self.at("Ann")
        for words in ("Hello!", "Are you lonely?", "Thank you", "How do we survive?", "What can you do?",
                      "Can you hear me", "I gather more wood, then turn gold to keep the hearth blazing.",
                      "Last time a fire pit went up among resin-heavy low branches, the whole forest went with it."):
            self.assertEqual(set(ann.say(words)), {"reply"})
            self.assertIsNone(ann.question)
        self.assertFalse(game.WORLD.issues)
        self.assertTrue(ann.say("moonlichen").get("ask"))
        self.assertTrue(ann.invent("hello").get("ask"))
        self.assertTrue(ann.teach("turn silver").get("confirm"))
        self.assertTrue(ann.confirm(ann.question.version, try_now=False)["learned"])
        self.assertIn("issue", self.at("Bo").say("hello"))
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "silver")
        self.assertIn("issue", ann.say("Can you put out the fire?"))

    def test_question_about_a_shared_spell_waits_for_a_cast(self):
        def ask(text, **extra):
            return game.Dialogue("Bo").respond("say", dict(text=text, **extra))

        questions = ("Can you wake the hearth?", "I'm cold. Can you wake the hearth?",
                     "Could you, please wake the hearth?", "Can you wake the hearth, please?")
        for text in questions:
            self.assertNotIn("issue", ask(text))
        ann = self.at("Ann")
        review = ann.say("wake the hearth means light a fire, then turn gold")
        ann.confirm(review["proposal"], try_now=False)
        before = game.WORLD.campsites(), game.SPARK.known()
        self.assertEqual(set(ask("How do I wake the hearth?")), {"reply"})
        for text in questions:
            preview = ask(text)
            self.assertEqual(preview["words"], "wake the hearth")
            self.assertEqual(preview["origin"], "Ann")
            self.assertIn("turn gold", preview["reply"])
            self.assertIn("reading", preview)
        self.assertNotIn("issue", ask("Could you wake the hearth, then turn gold?"))
        self.assertFalse(game.WORLD.issues)
        self.assertEqual((game.WORLD.campsites(), game.SPARK.known()), before)
        cast = ask(preview["words"], reading=preview["reading"])
        self.assertIn("issue", cast)
        self.assertEqual(len(game.WORLD.issues), 1)
        self.assertEqual(game.last("Bo")["spoken"], "wake the hearth")
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "gold")
        self.assertIn("issue", self.at("Cy").say("wake the hearth"))

    def test_questions_lead_from_a_trace_to_a_private_lesson(self):
        def say(text, **context):
            return game.Dialogue("Ann").respond("say", dict(text=text, **context))

        self.assertIn("A spark would light one", say("How do I light a fire?")["reply"])
        self.assertTrue(say("wake the hearth")["ask"])
        self.assertIn("spark means", say("how do I teach?")["reply"])
        self.assertFalse(game.WORLD.issues)
        self.assertFalse(game.SPARK.known())
        self.by_firelight()
        review = say("mothlight means turn teal and turn gold")
        game.Dialogue("Ann").respond("confirm", dict(review, try_now=True))
        before = self.seen("Ann")
        words = say("What words did they use?")["about"]
        help_line = say("How can I build on their spell?", about=words)
        self.assertEqual(set(help_line), {"reply"})
        self.assertIn("silverwing means mothlight, then turn silver", help_line["reply"])
        example = say("silverwing means mothlight, then turn silver")
        self.assertTrue(example.get("confirm"), example)
        self.assertIn("is woven from “mothlight”", example["reply"])
        self.assertEqual(self.seen("Ann"), before)
        self.assertNotIn("silverwing", say("trace mothlight")["reply"])

    def test_tracing_a_parent_distinguishes_words_from_effects(self):
        self.by_firelight()
        ann = self.at("Ann")
        # The second is only remembered: words woven from others have changed nothing yet.
        for words, try_now in (("mothlight means turn teal and turn gold", True),
                               ("silverwing means mothlight and turn silver", False)):
            review = ann.respond("say", {"text": words})
            ann.respond("confirm", dict(review, try_now=try_now))
        before = self.seen("Ann")
        trace = ann.say("trace mothlight")
        self.assertEqual(trace["reply"].count("Ann (Forest 1)"), 1)
        self.assertIn("I hear those words in “silverwing”", trace["reply"])
        self.assertIn("turn teal, then turn gold", trace["reply"])
        self.assertEqual(len(trace["provenance"]["uses"]), 1)
        child = ann.say("trace silverwing")
        self.assertIn("“mothlight”", child["reply"])
        self.assertFalse(child["provenance"]["uses"])
        self.assertNotIn("change that campsite", child["reply"])
        self.assertEqual(self.seen("Ann"), before)

    def test_a_greeting_can_be_named_borrowed_and_woven_by_talking(self):
        def say(place, text):
            return game.Dialogue(place).respond("say", {"text": text})

        self.assertNotIn("ask", say("Ann", "Hello!"))
        say("Ann", "light a fire")
        self.assertNotIn("confirm", say("Ann", "Wildrose"))
        self.assertNotIn("confirm", say("Ann", "hello"))
        review = say("Ann", "Hello means light a fire")
        self.assertEqual(review["definition"], "light a fire")
        self.assertFalse(game.SPARK.known())
        self.assertTrue(game.Dialogue("Ann").respond("confirm", dict(review, source="save"))["learned"])
        self.assertEqual(len(game.WORLD.issues), 1)
        hello = say("Bo", "Hello!")
        self.assertIn("fire pit", game.WORLD.of("Bo")["things"])
        why = game.Dialogue("Bo").respond("say", dict(text="Why did you do that?", about=hello["about"]))
        self.assertIn("light a fire", why["reply"])
        review = say("Bo", "Welcome home means hello, then turn gold")
        self.assertEqual(review["definition"], "hello, then turn gold")
        self.assertTrue(game.Dialogue("Bo").respond("confirm", dict(review, source="save"))["learned"])
        self.assertEqual(len(game.WORLD.issues), 2)
        self.assertIn("welcome home", say("Ann", "What other spells use hello?")["reply"])
        say("Cy", "Welcome home!")
        self.assertEqual(game.last("Cy")["inside"][0]["form"], "hello at {P}")
        self.assertEqual(fire(game.WORLD.of("Cy")), "burning")
        self.assertIn("Bo", say("Cy", "What happened the last time someone said hello?")["reply"])
        self.assertNotIn("issue", say("Ann", "Call that hello"))
        self.assertEqual(len(game.WORLD.issues), 3)

    def test_definition_by_speaking_needs_review_and_keeps_references(self):
        self.by_firelight()
        ann = self.at("Ann")
        draft = ann.respond("say", {"text":"Dawn means turn silver, then turn teal."})
        revised = ann.respond("teach", dict(draft, text="Just teal."))
        self.assertEqual(revised["definition"], "turn teal")
        self.assertNotEqual(draft["proposal"], revised["proposal"])
        # A word that does not read back must keep the correction and leave no half-taught phrase.
        with patch.object(game, "STAND_IN", "the campsite"):  # there the kernel takes "dawn" for a verb
            self.assertTrue(ann.respond("confirm", dict(revised, source="save"))["name_needed"])
        self.assertFalse(game.SPARK.known())
        retry = ann.respond("invent", {"text":"dawn fog"})
        renamed = ann.respond("teach", dict(retry, text=revised["definition"]))
        self.assertTrue(ann.respond("confirm", dict(renamed, source="save"))["learned"])
        self.assertFalse(game.WORLD.issues)
        child = ann.respond("say", {"text":"Silver dawn means dawn fog, then turn silver"})
        self.assertIn("is woven from", child["reply"])
        self.assertTrue(ann.respond("confirm", dict(child, source="save"))["learned"])
        change = ann.respond("say", {"text":"Dawn fog means turn gold"})
        self.assertTrue(change["confirm"])
        self.assertIn("This would also change “silver dawn”", change["reply"])
        self.assertEqual(change["definition"], "turn gold")
        self.assertFalse(game.WORLD.issues)
        self.at("Bo").say("silver dawn")
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "silver")

    def taught(self, who, words, *, name=None):
        """Say something new and agree to it, without trying it."""
        talk = game.Dialogue(who, visitor=name)
        review = talk.respond("say", {"text": words})
        self.assertTrue(review.get("confirm"), review)
        self.assertTrue(talk.respond("confirm", dict(review, source="save"))["learned"])
        return review["reply"]

    def meaning(self, who, words):
        return [s["thing"] for s in game.read(words, who, game.WORLD.of(who))["steps"]]

    def test_a_spell_said_with_another_color_opens_into_a_pattern(self):
        self.taught("Ann", "moonglow means light a fire, then turn silver")
        self.assertIn("like “moonglow”, but teal?", self.taught("Ann", "moonglow teal"))
        for color in ("teal", "rust", "violet"):
            self.assertEqual(self.meaning("Bo", f"moonglow {color}"), ["fire", color])
        self.assertEqual(self.meaning("Bo", "moonglow")[-1], "silver")
        entry = next(row for row in self.words("Ann") if row["words"] == "moonglow teal")
        self.assertEqual(entry["meaning"], "light a fire, then turn any color")
        self.assertEqual(game.read("moonglow elephant", "Bo", game.WORLD.of("Bo")), {"lost": "moonglow elephant"})
        self.taught("Bo", "sunset means moonglow gold, then put out the fire")
        self.assertEqual(self.meaning("Cy", "sunset"), ["fire", "gold", "fire"])

    def test_a_new_meaning_reaches_every_spell_woven_from_it_and_the_book_says_who_changed_it(self):
        self.taught("Ann", "moonglow means turn silver", name="Blake")
        self.taught("Ann", "dusk means moonglow, then turn gold")
        self.taught("Ann", "night means dusk")
        self.taught("Ann", "hush means turn blue")
        asked = self.taught("Bo", "moonglow means turn copper", name="Skyler")
        self.assertIn("Now “moonglow” means turn silver. This would also change “dusk”, “night”.", asked)
        self.assertEqual(self.meaning("Cy", "night"), ["copper", "gold"])
        self.assertEqual(self.meaning("Cy", "hush"), ["blue"])
        words = {row["words"]: row["changes"] for row in self.words("Ann")}
        self.assertEqual([(c["who"], c["was"], c["meaning"], c["through"], c["woven"]) for c in words["moonglow"]],
                         [("Skyler", "turn silver", "turn copper", None, ["dusk", "night"])])
        self.assertEqual([(c["who"], c["was"], c["meaning"], c["through"]) for c in words["night"]],
                         [("Skyler", "turn silver, then turn gold", "turn copper, then turn gold", "moonglow")])
        self.assertEqual(words["hush"], [])

    def test_a_lesson_tried_in_the_dark_says_what_it_changed_and_what_is_missing(self):
        def tried(words):
            talk = game.Dialogue("Ann")
            answer = talk.respond("confirm", dict(talk.respond("say", {"text": words}), try_now=True))
            game.PENDING.join()
            return game.forest("Ann", issue=answer["issue"])["receipt"]["line"]
        dark = "It’s too dark to see it here. A fire would help."
        self.assertEqual(tried("moonglow means turn silver"), f"I learned “moonglow”. {dark}")
        self.assertEqual(tried("moonglow means turn copper"), f"Now “moonglow” means turn copper, everywhere. {dark}")
        self.assertEqual(self.meaning("Bo", "moonglow"), ["copper"])

    def test_a_new_meaning_built_on_another_spell_is_asked_about_plainly(self):
        for lesson in ("dewbell means light a fire", "moonbeam means dewbell, then turn gold", "duskgarden means turn silver"):
            self.taught("Ann", lesson)
        review = game.Dialogue("Ann").respond("say", {"text": "duskgarden means dewbell, then turn gold"})
        self.assertTrue(review["confirm"])
        self.assertTrue(review["reply"].endswith(
            "The new meaning is woven from “dewbell”. "
            "Shall it mean light a fire, then turn gold instead, for the whole forest? I’ll try it here."), review["reply"])
        same = game.Dialogue("Ann").respond("say", {"text": "moonbeam means moonbeam"})
        self.assertFalse(same.get("confirm"), same["reply"])
        self.assertIn("what I do already", same["reply"])

    def test_the_same_lesson_is_no_new_one_after_a_word_inside_it_has_changed(self):
        """Saying again what a spell is woven from offers nothing and loses nothing, whoever says it."""
        self.taught("Ann", "duskgarden means light a fire")
        self.taught("Ann", "dewbell means duskgarden, then turn gold")
        self.taught("Ann", "duskgarden means turn copper")
        known = game.SPARK.known()
        for who in ("Ann", "Bo"):
            with self.subTest(who=who):
                same = game.Dialogue(who).respond("say", {"text": "dewbell means duskgarden, then turn gold"})
                self.assertFalse(same.get("confirm"), same["reply"])
                self.assertIn("what I do already", same["reply"])
                self.assertEqual(game.SPARK.known(), known)
                self.assertEqual(self.meaning("Cy", "dewbell"), ["copper", "gold"])
        # Another meaning is still a new one, and the word keeps its own until somebody says yes.
        other = game.Dialogue("Bo").respond("say", {"text": "dewbell means duskgarden, then turn silver"})
        self.assertTrue(other.get("confirm"), other["reply"])
        self.assertEqual(self.meaning("Cy", "dewbell"), ["copper", "gold"])

    def test_only_taught_words_change_and_a_stale_yes_changes_nothing(self):
        self.taught("Ann", "hush means turn blue")
        for words in ("turn gold means turn blue", "turn gold means turn blue"):
            self.assertTrue(self.at("Ann").say(words)["name_needed"])
        late = game.Dialogue("Bo")
        review = late.respond("say", {"text": "hush means turn rust"})
        self.taught("Cy", "storm means hush, then turn gold")
        again = late.respond("confirm", dict(review, source="save"))
        self.assertTrue(again["confirm"])
        self.assertIn("This would also change “storm”", again["reply"])
        self.assertEqual(self.meaning("Ann", "hush"), ["blue"])
        self.taught("Ann", "moonglow means turn silver")
        self.taught("Ann", "moonglow teal")
        self.assertIn("Only these words would change", self.taught("Bo", "moonglow teal means turn violet"))
        self.assertEqual([self.meaning("Cy", w) for w in ("moonglow teal", "moonglow gold", "moonglow")],
                         [["violet"], ["gold"], ["silver"]])

    def test_and_belongs_to_a_name_until_a_part_of_it_means_something(self):
        mine = game.WORLD.of("Ann")
        def lost(words): return game.read(words, "Ann", mine).get("lost")
        self.assertIn("“safe and warm” is new to me", self.at("Ann").say("safe and warm")["reply"])
        self.assertEqual(lost("light a fire and safe and warm"), "safe and warm")
        self.assertEqual(lost("safe and warm, then turn teal"), "safe and warm")
        # A real action on either side is still a step, so the name is not free.
        for words, new in (("turn teal and dance", "dance"), ("dance and turn teal", "dance")):
            self.assertEqual(lost(words), new)
            self.assertTrue(self.at("Bo").say(f"{words} means turn gold")["name_needed"])
        self.taught("Ann", "safe and warm means turn gold")
        self.taught("Ann", "you and me and the moon means safe and warm, then turn teal")
        self.assertEqual(self.meaning("Cy", "you and me and the moon"), ["gold", "teal"])
        for words in ("safe and warm and turn teal", "turn teal and safe and warm", "safe and warm, then turn teal"):
            self.assertEqual(sorted(self.meaning("Cy", words)), ["gold", "teal"])
        # A later lesson for one part leaves the whole name alone, and joined lessons are two steps.
        self.taught("Bo", "safe means turn blue")
        self.taught("Bo", "sound means turn rust")
        self.assertEqual(self.meaning("Cy", "safe and warm"), ["gold"])
        self.assertEqual(self.meaning("Cy", "safe and sound"), ["blue", "rust"])
        self.assertTrue(self.at("Cy").say("safe and sound means turn gold")["name_needed"])
        self.assertEqual(self.meaning("Cy", "light a fire"), ["fire"])

    def test_yes_no_and_help_can_be_spells_without_answering_a_question_for_anyone(self):
        for words, color in (("yes", "gold"), ("no", "blue"), ("help", "rust")):
            self.assertNotIn("issue", self.at("Ann").say(words))
            self.taught("Ann", f"{words} means turn {color}")
            self.assertEqual(self.meaning("Bo", words), [color])
        # Approving a lesson carries the lesson that was shown. The spell “yes” takes no part in it.
        self.taught("Bo", "moonglow means turn silver")
        self.assertEqual(self.meaning("Cy", "moonglow"), ["silver"])
        self.assertEqual(self.meaning("Cy", "yes"), ["gold"])
        self.assertFalse(game.WORLD.issues)

    def test_a_word_is_heard_as_it_was_learned_on_any_terrain(self):
        self.taught("Ann", "dawn means turn gold")
        mine = game.WORLD.of("Ann")
        for terrain, (name, _) in TERRAIN.items():
            got = game.read("dawn", "Ann", dict(mine, name=name, terrain=terrain))
            self.assertEqual([(s["thing"], s["place"]) for s in got["steps"]], [("gold", name)])

    def test_recollection_contrasts_the_same_spell_across_forests_without_replaying_it(self):
        ann = self.at("Ann")
        ann.invent("first glow")
        ann.teach("light a fire")
        ann.confirm(ann.question.version, try_now=False)
        self.at("Bo").say("first glow")
        for title in ("Glen", "Reed", "Fern", "Willow"):
            game.enter(title)
        self.at("Willow").say("first glow")
        self.neglect("Willow")
        game.enter("Ash")
        ash = self.at("Ash")
        ash.say("first glow")
        # The words change meaning in the new forest. The spirit recalls both.
        self.repair("Ash")
        ash.teach("light a fire, then turn gold, then turn teal")
        self.confirm("Ash")
        before = game.book("Ash"), game.SPARK.known(), len(game.WORLD.issues)
        reply = ash.say("Do you remember first glow?")["reply"]
        self.assertIn("Back then at Willow in an earlier forest, the words meant light a fire.", reply)
        self.assertIn("A fire came to life", reply)
        self.assertIn("At Ash", reply)
        self.assertNotIn("Bo", reply)
        self.assertNotIn("Willow", ash.say("What happened last time?")["reply"])
        self.assertEqual((game.book("Ash"), game.SPARK.known(), len(game.WORLD.issues)), before)
        # Willow's fire was lit well. It was leaving it that ended the forest.
        self.assertIn("Willow (Forest 1)", ash.say("Where has first glow worked?")["reply"])

    def test_recollection_chooses_related_starting_scenes_and_omits_duplicate_results(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.say("put out the fire")
        ann.invent("hearthside gathering")
        ann.teach("light a fire, then turn gold")
        self.confirm("Ann")
        for place in ("Bo", "Cy"):
            self.at(place).say("turn gold, then put out the fire")
            self.at(place).say("hearthside gathering")
        for title in ("Fern", "Vale", "Reed", "Brook"):
            game.enter(title)
        # Brook and Ann are both pines. A more recent full cast happened at Fern.
        self.at("Fern").say("put out the fire")
        self.at("Fern").say("hearthside gathering")
        answer = self.at("Brook").say("Do you remember hearthside gathering?")["reply"]
        self.assertIn("At Ann, someone sparked the fire. The lichen turned gold.", answer)
        self.assertIn("At Cy, a fire came to life.", answer)
        self.assertNotIn("At Fern", answer)
        self.assertNotIn("At Bo", answer)
        self.assertIn("at Fern", self.at("Brook").say("What happened last time?")["reply"])

    def test_recollection_excludes_mixed_nested_and_retired_casts(self):
        self.by_firelight()
        ann = self.at("Ann")
        for name, body in (("moonlichen", "turn silver"), ("silver dusk", "moonlichen, then turn teal")):
            ann.invent(name)
            ann.teach(body)
            self.assertTrue(ann.confirm(ann.question.version, try_now=False)["learned"])
        self.at("Bo").say("silver dusk")
        self.at("Cy").say("moonlichen, then turn teal")
        self.assertIn("no memory", ann.say("Do you remember moonlichen?")["reply"])
        ann.say("moonlichen")
        self.assertIn("At Ann", ann.say("Do you remember moonlichen?")["reply"])
        game.last("Ann")["retired"] = True
        self.assertIn("no memory", ann.say("Do you remember moonlichen?")["reply"])

    def test_recall_uses_the_historical_effect(self):
        self.by_firelight()
        ann, bo = self.at("Ann"), self.at("Bo")
        draft = ann.respond("say", {"text":"River veil means turn teal"})
        ann.respond("confirm", dict(draft, source="save"))
        self.assertIn("no memory", bo.say("Do you remember river veil?")["reply"])
        bo.say("river veil")
        self.assertIn("The lichen turned teal", bo.say("What happened last time?")["reply"])
        self.repair("Bo")
        bo.teach("turn copper")
        bo.confirm(bo.question.version, try_now=False)
        answer = ann.say("Do you remember river veil?")["reply"]
        self.assertIn("turn copper", answer)
        self.assertIn("The lichen turned teal", answer)
        ann.say("river veil")
        contrast = ann.say("Do you remember river veil?")["reply"]
        self.assertIn("Back then at Bo, the words meant turn teal", contrast)
        self.assertIn("lichen turned copper", contrast)
        ann.say("river veil")
        self.assertIn("Nothing changed", ann.say("What happened last time?")["reply"])
        self.assertEqual(game.SPARK.rows()[0].standing.uses_ok, 1)

    def test_naming_what_just_happened_asks_what_the_name_should_do(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.say("turn silver")
        for words in ("Thanks!", "What can you do?"):
            self.assertEqual(set(ann.respond("say", {"text":words})), {"reply"})
        for words in ("Moonlichen.", "Call that moonlichen", "Let’s call it moonlichen",
                      "Remember that as moonlichen", "I'll name it moonlichen"):
            asked = ann.respond("say", {"text":words})
            self.assertTrue(asked.get("ask"), asked)
            self.assertIn("moonlichen", asked["reply"].casefold())
            self.assertNotIn("definition", asked)
        self.assertFalse(game.SPARK.known())
        review = ann.teach("turn teal")
        saved = ann.confirm(review["proposal"], try_now=False)
        self.assertTrue(saved.get("learned"), saved)
        self.assertEqual(len(game.WORLD.issues), 1)
        self.assertIn("issue", self.at("Bo").say("Moonlichen."))
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "teal")
        # A name already taken is not asked about again.
        self.assertNotIn("issue", ann.say("Call that Moonlichen"))
        self.assertEqual(len(game.WORLD.issues), 2)

    def test_remote_spell_takes_precedence_over_map_shortcut(self):
        self.by_firelight()
        words = "find starlight"
        lookup = {"text": words, "source": "lookup"}
        self.assertTrue(self.at("Bo").respond("say", lookup)["lookup"])
        self.assertIsNone(game.last("Bo"))
        self.assertTrue(self.at("Ann").invent(words)["ask"])
        self.at("Ann").teach("turn teal")
        self.assertTrue(self.confirm("Ann")["learned"])
        self.assertNotIn(words, game.forest("Bo")["phrases"])
        self.assertIn("issue", self.at("Bo").respond("say", lookup))
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "teal")

    def test_shared_execution_without_a_directory(self):
        words = "sparkwhisper"
        self.assertTrue(self.at("Ann").invent(words)["ask"])
        self.at("Ann").teach("light a fire, then turn gold")
        self.assertTrue(self.confirm("Ann")["learned"])
        before = game.SPARK.known()
        for view in (game.forest("Bo"), game.look("Bo"), game.book("Bo"), self.at("Bo").listen()):
            self.assertNotIn(words, json.dumps(view))
        self.assertIn(words, game.book("Ann")["sprigs"])
        preview = self.at("Bo").preview(words)
        self.assertEqual(before, game.SPARK.known())
        self.assertIsNone(game.last("Bo"))
        self.at("Bo").say(words, "book", preview["reading"])
        self.assertEqual((game.WORLD.of("Bo")["things"], game.WORLD.of("Bo")["lichen"]), (["fire pit"], "gold"))
        self.assertIn(words, game.book("Bo")["sprigs"])
        self.assertNotIn(words, json.dumps(game.book("Cy")))

    def test_invent_borrow_and_weave(self):
        self.by_firelight()
        self.assertTrue(self.at("Ann").invent("moonlichen")["ask"])
        self.assertTrue(self.at("Ann").teach("turn silver")["confirm"])
        self.assertNotIn("moonlichen", game.forest("Bo")["phrases"])
        self.assertTrue(self.confirm("Ann")["learned"])
        self.assertNotIn("moonlichen", game.forest("Bo")["phrases"])
        self.assertEqual(game.WORLD.of("Ann")["lichen"], "silver")
        self.assertIn("silver", game.book("Ann")["pages"][0]["line"])
        before = game.SPARK.known()
        preview = self.at("Bo").preview("moonlichen")
        self.assertIn("turn silver", preview["reply"])
        self.assertIn("at Ann", preview["reply"])
        self.assertNotIn("sprig", self.at("Bo").listen())
        self.assertEqual(game.book("Ann")["sprigs"]["moonlichen"], preview["sprig"])
        self.assertIsNone(game.last("Bo"))
        self.assertFalse(game.forest("Ann", since=0)["echoes"])
        self.assertEqual(before, game.SPARK.known())
        self.at("Bo").say("moonlichen", "book", preview["reading"])
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "silver")
        self.assertFalse(game.forest("Bo")["last"]["composed"])
        self.assertEqual(len(game.forest("Ann", since=0)["echoes"]), 1)
        # From another colour, so the woven spell visibly changes Bo.
        self.at("Bo").say("turn gold")
        self.assertTrue(self.at("Bo").invent("silver dusk")["ask"])
        proposal = self.at("Bo").teach("turn teal, then moonlichen")
        self.assertIn("turn silver", proposal["reply"])
        self.assertTrue(self.confirm("Bo")["learned"])
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "silver")
        echo = game.forest("Ann", 0)["echoes"][-1]
        self.assertIn("At Bo, someone wove “moonlichen” into “silver dusk”", echo[1])
        self.assertEqual(echo[2], "silver dusk")
        unseen = game.WORLD.of("Ann")
        self.assertIn("turn teal", self.at("Ann").preview(echo[2])["reply"])
        self.assertEqual(game.WORLD.of("Ann"), unseen)
        child = next(e for e in self.words("Bo") if e["words"] == "silver dusk")
        self.assertEqual(child["sprig"][0], preview["sprig"][0])
        self.assertNotEqual(child["sprig"][1], preview["sprig"][1])
        self.assertIn("Woven from “moonlichen”, taught at Ann", " ".join(child["notes"]))
        self.assertEqual(child["origin"]["parents"], [dict(words="moonlichen", sprig=preview["sprig"])])
        self.at("Cy").say("silver dusk")
        self.assertEqual(game.WORLD.of("Cy")["lichen"], "silver")
        self.assertTrue(game.forest("Cy")["last"]["composed"])
        self.assertIn("silver dusk", self.words("Ann")[0]["memory"]["woven"])
        visitor = self.at("Cy")
        count = len(game.WORLD.issues)
        self.assertIn("I hear those words in “silver dusk”", visitor.say("trace moonlichen")["reply"])
        child_trace = visitor.say("trace silver dusk")["reply"]
        self.assertIn("First taught at Bo (Forest 1)", child_trace)
        self.assertIn("It changed Bo (Forest 1), Cy (Forest 1)", child_trace)
        self.assertIn("is woven from “moonlichen” from Ann (Forest 1)", child_trace)
        self.assertIn("Bo", visitor.say("where was silver dusk invented?")["reply"])
        self.assertIn("moonlichen", visitor.say("what other expressions does it use?")["reply"])
        self.assertIn("Cy", visitor.say("where has silver dusk been used successfully?")["reply"])
        self.assertEqual(len(game.WORLD.issues), count)
        base = next(p for p in game.SPARK.known() if p["form"] == "moonlichen at {P}")
        self.assertEqual(base["wrong"], 0)
        preview = self.at("Cy").preview("silver dusk")
        self.repair("Ann")
        self.at("Ann").teach("turn copper")
        self.confirm("Ann")
        reply = self.at("Cy").say("silver dusk", "book", preview["reading"])
        self.assertIn("turn copper", reply["reply"])
        self.assertNotIn("issue", reply)
        self.assertNotEqual(game.WORLD.of("Cy")["lichen"], "copper")
        self.at("Cy").say("silver dusk", "book", reply["reading"])
        self.assertEqual(game.WORLD.of("Cy")["lichen"], "copper")
        history = " ".join(next(e for e in self.words("Bo") if e["words"] == "silver dusk")["notes"])
        self.assertIn("taught at Ann", history)
        self.assertIn("turn silver", history)
        self.assertIn("turn copper", history)
        trace = self.at("Cy").say("how has the meaning of silver dusk changed?")
        self.assertIn("turn silver", trace["reply"])
        self.assertIn("turn copper", trace["reply"])
        self.assertEqual(trace["provenance"]["dependencies"][0]["words"], "moonlichen")
        self.at("Cy").say("silver dusk")
        self.assertEqual(game.last("Cy")["outcome"], "unchanged")
        self.assertFalse(game.forest("Cy")["last"]["composed"])

    def test_invent_does_not_execute_or_replace_a_name(self):
        self.assertTrue(self.at("Bo").invent("turn copper")["name_needed"])
        self.assertIsNone(game.last("Bo"))
        for player in ("Ann", "Bo"):
            self.assertTrue(self.at(player).invent("amber veil")["ask"])
            self.assertTrue(self.at(player).teach("turn copper" if player == "Ann" else "turn silver")["confirm"])
        self.assertTrue(self.confirm("Ann")["learned"])
        self.assertTrue(self.confirm("Bo")["name_needed"])
        self.assertIsNone(game.last("Bo"))
        self.assertIn("turn copper", self.at("Bo").preview("amber veil")["reply"])
        self.at("Bo").invent("dawn bell")
        self.assertTrue(self.at("Bo").teach("turn silver")["confirm"])
        self.at("Bo").cancel()
        self.assertNotIn("learned", self.confirm("Bo"))
        self.assertNotIn("dawn bell", game.forest("Bo")["phrases"])

    def test_an_unanswered_question_cannot_replace_words_that_now_work(self):
        def visit(move, **body):
            return game.Dialogue("Bo").respond(move, body)

        question = visit("say", text="evening hush")["question"]
        review = visit("teach", question=question, text="turn silver")
        self.at("Ann").say("evening hush")
        self.at("Ann").teach("light a fire, then turn gold")
        self.assertTrue(self.confirm("Ann")["learned"])
        self.assertTrue(visit("confirm", **review).get("name_needed"))
        self.assertTrue(visit("teach", question=question, text="turn copper").get("name_needed"))
        native = dict(question, words="light a fire", request="light a fire")
        self.assertTrue(visit("teach", question=native, text="turn copper").get("name_needed"))
        self.assertIsNone(game.last("Bo"))
        self.assertIn("light a fire, then turn gold", visit("preview", text="evening hush")["reply"])
        self.assertEqual(len(chronicle.lessons(game.WORLD)), 1)

    def test_changed_dependency_needs_a_new_confirmation(self):
        self.by_firelight()
        self.at("Ann").say("hold the dawn")
        self.at("Ann").teach("turn copper")
        self.confirm("Ann")
        self.at("Bo").say("greet the hills")
        self.assertTrue(self.at("Bo").teach("turn teal, then hold the dawn")["confirm"])
        self.repair("Ann")
        self.at("Ann").teach("turn gold")
        self.confirm("Ann")
        before = game.WORLD.of("Bo")
        reply = self.confirm("Bo")
        self.assertTrue(reply["confirm"])
        self.assertIn("gold", reply["reply"])
        self.assertEqual(before, game.WORLD.of("Bo"))
        self.assertIsNone(game.last("Bo"))
        self.assertEqual(len(game.chronicle.lessons(game.WORLD)), 2)
        self.assertTrue(self.confirm("Bo")["learned"])
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "gold")
        self.assertIn("gold", game.chronicle.lessons(game.WORLD)[-1]["meaning"])

    def test_review_expires_even_when_a_nested_meaning_changes_back(self):
        self.by_firelight()
        def visit(move, **body):
            return game.Dialogue("Cy").respond(move, body)

        self.at("Ann").say("dew drop")
        self.at("Ann").teach("turn silver")
        self.assertTrue(self.confirm("Ann")["learned"])
        self.at("Bo").say("morning dew")
        self.at("Bo").teach("turn teal, then dew drop")
        self.assertTrue(self.confirm("Bo")["learned"])
        question = visit("invent", text="morning garden")["question"]
        review = visit("teach", question=question, text="morning dew, then turn gold")
        for color in ("copper", "silver"):
            self.repair("Ann")
            self.at("Ann").teach("turn " + color)
            self.assertTrue(self.confirm("Ann")["learned"])

        revised = visit("confirm", **review)
        self.assertTrue(revised["confirm"])
        self.assertNotEqual(revised["proposal"], review["proposal"])
        self.assertIn("turn teal, then turn silver, then turn gold", revised["reply"])
        self.assertIsNone(game.last("Cy"))
        self.assertNotIn("morning garden", game.forest("Cy")["phrases"])
        self.assertTrue(visit("confirm", **revised)["learned"])
        self.assertEqual(game.WORLD.of("Cy")["lichen"], "gold")

    def test_unrelated_lesson_does_not_invalidate_confirmation(self):
        self.at("Bo").say("morning chorus")
        self.assertTrue(self.at("Bo").teach("light a fire, then turn gold")["confirm"])
        self.at("Ann").say("quiet campsite")
        self.assertTrue(self.at("Ann").teach("put out the fire")["confirm"])
        self.assertTrue(self.confirm("Ann")["learned"])
        self.assertTrue(self.confirm("Bo")["learned"])
        self.assertIn("fire pit", game.WORLD.of("Bo")["things"])

    def test_poll_cannot_mix_a_new_reply_with_the_old_campsite(self):
        self.by_firelight()
        queued = []
        with patch.object(game, "start_action", queued.append):
            self.at("Ann").say("turn silver")
        world = game.WORLD
        read = world.campsites
        attempted = threading.Event()

        def finish():
            # If the read still owns the lock, let it finish first.
            if not world.lock.acquire(blocking=False):
                attempted.set()
                game.work(queued[0])
                return
            try:
                game.work(queued[0])
            finally:
                world.lock.release()
                attempted.set()

        worker = threading.Thread(target=finish)
        def interrupted_read():
            places = read()
            if worker.ident is None:
                worker.start()
                self.assertTrue(attempted.wait(5))
            return places

        with patch.object(world, "campsites", interrupted_read):
            view = game.forest("Ann")
        worker.join(5)
        self.assertFalse(worker.is_alive())
        home = next(c for c in view["campsites"] if c["name"] == view["you"])
        self.assertEqual(view["last"]["status"] == "merged", home.get("lichen") == "silver")
        self.assertEqual(world.of("Ann")["lichen"], "silver")

    def test_one_worker_preserves_submission_order(self):
        started, release = threading.Event(), threading.Event()
        order = []
        original = actions.apply
        def pause_first(issue, draft):
            order.append(issue["id"])
            if len(order) == 1:
                started.set()
                release.wait(10)
            return original(issue, draft)
        with patch.object(game, "start_action", self.enqueue), patch.object(actions, "apply", pause_first):
            try:
                first = self.at("Ann").say("light a fire, then turn gold")["issue"]
                self.assertTrue(started.wait(5))
                second = self.at("Bo").say("light a fire, then turn gold")["issue"]
                third = self.at("Ann").say("put out the fire")["issue"]
            finally:
                release.set()
                game.PENDING.join()
        self.assertEqual(order, [first, second, third])
        self.assertEqual([i["status"] for i in game.WORLD.current()], ["merged"] * 3)
        self.assertEqual((fire(game.WORLD.of("Ann")), fire(game.WORLD.of("Bo"))), (None, "burning"))

    def test_public_ending_remains_after_regrowth_without_lessons(self):
        self.assertEqual(game.book("Ann")["chapters"], [])
        self.neglect("Cy")
        ending = game.lost(game.WORLD.over())
        game.enter("Next")
        chapter = game.book("Next")["chapters"][0]
        self.assertEqual(chapter["ending"], ending)
        self.assertIn("A fire was left burning at Cy.", ending["line"])
        self.assertFalse(chapter["words"])

    def test_book_through_regrowth(self):
        self.by_firelight()
        game.enter("Moss")
        self.at("Moss").agent = True
        words = "evening hush"
        self.at("Ann").say(words)
        self.at("Ann").teach("turn teal")
        self.assertFalse(self.words("Ann"))
        self.confirm("Ann")
        self.assertNotIn("margin", game.book("Ann")["pages"][0])
        self.at("Bo").say(words)
        self.at("Bo").say(words)
        self.assertEqual(len(game.book("Bo")["pages"]), 1)
        self.assertEqual(game.book("Bo")["pages"][0]["margin"], "Taught at Ann")
        game.Dialogue("Moss").say(words)
        self.assertIn("borrowed the words at Bo", self.words("Ann")[0]["notes"][-1])
        self.repair("Moss")
        self.at("Moss").teach("turn gold")
        self.assertTrue(self.confirm("Moss")["learned"])
        self.assertEqual(game.book("Bo")["pages"][0]["margin"], "Taught at Ann")
        self.neglect("Cy")
        self.assertEqual(game.book("Bo")["chapters"][0]["places"], 4)
        self.assertNotIn(words, json.dumps(game.book("Cy")))
        game.enter("Ann")
        game.WORLD = World(game.WORLD.root)
        book = game.book("Ann")
        self.assertEqual(book["number"], 2)
        self.assertEqual(game.forest("Ann")["rings"], 1)
        self.assertFalse(self.words("Ann"))
        self.assertFalse(book["pages"])
        entry = book["chapters"][0]["words"][0]
        self.assertEqual(entry["words"], words)
        self.assertIn("turn teal", entry["notes"][0])
        self.assertIn("turn gold", entry["notes"][1])
        self.assertIn("An agent", entry["notes"][1])
        self.assertEqual(entry["memory"]["places"], 3)
        self.assertEqual([m["title"] for m in entry["memory"]["moments"]], ["Ann", "Bo", "Moss", "Moss"])
        self.assertEqual([m["meaning"] for m in entry["memory"]["moments"]],
                         ["turn teal", "turn teal", "turn teal", "turn gold"])
        self.assertEqual([m["change"] for m in entry["memory"]["moments"]],
                         ["The lichen turned teal.", "The lichen turned teal.",
                          "The lichen turned teal. The sky answered “evening hush”, spoken at Ann, Bo and Moss.",
                          "The lichen turned gold."])
        self.assertTrue(entry["memory"]["moments"][-1]["agent"])
        self.at("Ann").say(words)
        self.assertEqual(game.WORLD.of("Ann")["lichen"], "gold")
        self.assertEqual(game.book("Ann")["pages"][0]["words"], words)
        self.assertEqual(game.book("Ann")["pages"][0]["margin"], "Taught at Moss · Forest 1")
        self.assertEqual(game.book("Ann")["chapters"], book["chapters"])
        memory = self.words("Ann")[0]["memory"]
        self.assertEqual(memory["places"], 4)
        self.assertEqual([m["forest"] for m in memory["moments"]], [1, 1, 1, 1, 2])

    def test_recover_grammar_and_change_together(self):
        self.by_firelight()
        words = "quiet weather"
        self.at("Ann").say(words)
        self.at("Ann").teach("turn teal")
        self.confirm("Ann")
        w = game.WORLD
        replace = w._replace
        def interrupt(path, value):
            if path.name == "grammar.json": raise OSError("lost process before saving standing")
            replace(path, value)
        with patch.object(w, "_replace", interrupt), self.assertRaises(OSError):
            self.at("Cy").say(words)
        expected = [row.to_json() for row in game.SPARK.rows()]
        for _ in range(2):
            game.WORLD = World(w.root)
            self.assertEqual(game.last("Cy")["status"], "merged")
            self.assertEqual(game.WORLD.of("Cy")["lichen"], "teal")
            self.assertEqual(json.loads((w.root / "grammar.json").read_text()),
                             json.loads(json.dumps(expected)))
            self.assertEqual(len(game.forest("Ann", since=0)["echoes"]), 1)

    def test_namesake_does_not_inherit_credit_across_regrowth(self):
        self.by_firelight()
        self.at("Ann").say("silver sky")
        self.at("Ann").teach("turn teal")
        self.confirm("Ann")
        prior = game.forest("Ann")["mark"]
        self.assertEqual(game.forest("Ann")["arrival_memory"]["words"], "silver sky")
        self.neglect("Cy")
        self.assertIsNone(game.forest("Ann")["arrival_memory"])
        game.enter("Bo")
        game.enter("Ann")
        game.WORLD = World(game.WORLD.root)
        self.assertNotEqual(prior, game.forest("Ann")["mark"])
        self.at("Ann").say("turn teal")
        self.assertIsNone(game.forest("Ann")["arrival_memory"])
        self.assertNotIn("You taught", self.at("Ann").say("who taught you silver sky?")["reply"])
        self.at("Bo").say("silver sky", "book")
        self.assertEqual(game.last("Bo")["source"], "book")
        self.assertFalse(game.forest("Ann", since=0)["echoes"])

    def test_correction_travels(self):
        game.enter("Moss")
        self.at("Moss").agent = True
        self.firelight("Bo")
        base, routine = "bank the glow", "close the day"
        self.at("Ann").say(base)
        self.at("Ann").teach("turn teal")
        self.confirm("Ann")
        self.at("Bo").say(base, "suggestion")
        self.at("Moss").say(routine)
        self.at("Moss").teach(base + ", then turn gold")
        self.assertTrue(self.confirm("Moss")["learned"])
        self.at("Cy").say("light a fire")
        original = game.WORLD.of("Cy")
        self.at("Cy").say(routine)
        old = game.last("Cy")
        self.assertEqual((old["outcome"], game.WORLD.of("Cy")["lichen"]), ("changed", "gold"))
        # Restore the fixture without recording a rejection of the longer routine, and put its fire out.
        game.WORLD.keep(original)
        self.at("Cy").say("put out the fire")
        self.repair("Bo")
        self.at("Bo").teach("light a fire, then turn teal")
        self.assertTrue(self.confirm("Bo")["learned"])
        self.at("Cy").say(routine)
        here = game.WORLD.of("Cy")
        self.assertEqual((fire(here), here["lichen"]), ("burning", "gold"))
        new = game.last("Cy")
        self.assertEqual(old["phrase"]["revision"], new["phrase"]["revision"])
        self.assertNotEqual(old["inside"][0]["revision"], new["inside"][0]["revision"])
        self.assertEqual(old["inside"][0]["expression"], new["inside"][0]["expression"])
        self.assertEqual(game.chronicle.lessons(game.WORLD)[-1]["previous"], old["inside"][0]["revision"])
        notes = self.words("Moss")[0]["notes"]
        self.assertEqual(sum("revision from Bo" in note and "light a fire" in note for note in notes), 1)
        self.neglect("Ann")
        self.assertTrue(game.WORLD.over())
        game.enter("Dee")
        self.at("Dee").say(routine, "book")
        self.assertEqual(fire(game.WORLD.of("Dee")), "burning")
        self.assertEqual(game.WORLD.of("Dee")["lichen"], "gold")

    def test_conditions_survive(self):
        for words in ("turn gold so long as the wind is calm", "turn gold inside a ring of stones",
                      "turn gold inside the tent only after clearing the brush"):
            with self.subTest(words=words):
                self.assertIn(f"“{words}” is new to me.", self.at("Ann").say(words)["reply"])
                self.assertIsNone(game.last("Ann"))
        self.assertTrue(self.at("Ann").say("light a fire, then do something mysterious").get("ask"))
        self.assertIsNone(game.last("Ann"))

    def test_reordering_has_no_credit_echo_or_memory(self):
        self.by_firelight()
        self.at("Ann").say("fresh seat")
        self.assertTrue(self.at("Ann").teach("turn plum, then turn gold")["confirm"])
        self.confirm("Ann")
        self.at("Bo").say("turn teal, then turn gold")
        before = game.WORLD.of("Bo")
        pages = game.book("Bo")["pages"]
        with patch.object(game.SPARK, "record") as record:
            self.at("Bo").say("fresh seat")
            self.assertEqual(game.last("Bo")["outcome"], "unchanged")
            self.assertEqual(game.WORLD.of("Bo"), before)
            self.assertEqual(game.book("Bo")["pages"], pages)
            self.assertFalse(game.forest("Ann", since=0)["echoes"])
            record.assert_not_called()

    def test_the_sky_answers_a_spell_at_its_third_campsite_once(self):
        self.by_firelight()
        game.enter("Dee")
        words = "dawn veil"
        self.at("Ann").say(words)
        self.at("Ann").teach("turn rust")
        self.confirm("Ann")
        self.at("Bo").say(words)
        self.assertEqual(game.forest("Bo")["skies"].count("rust"), 0)
        third = self.at("Cy").say(words)
        self.assertEqual(game.look("Cy", issue=third["issue"])["receipt"]["line"],
                         "The lichen turned rust. The sky remembers it too.")
        self.assertEqual(game.forest("Cy")["skies"].count("rust"), 3)
        bo = game.forest("Bo")
        home = next(c for c in bo["campsites"] if c["name"] == bo["you"])
        self.assertEqual(home["aurora"], "rust")
        self.assertIn("An aurora ripples overhead.", home["look"])
        self.assertNotIn("northern", home)
        # Recollection compares what the words do each time. The sky answered only once.
        self.assertNotIn("sky", self.at("Dee").say(f"Do you remember {words}?")["reply"])
        self.assertIn("The sky answered “dawn veil”, spoken at Ann, Bo and Cy.", game.book("Cy")["pages"][0]["line"])
        # Once for each spell in each forest: a fourth campsite, or a second cast, brings no other.
        self.at("Dee").say(words)
        self.at("Cy").say("turn green")
        self.at("Cy").say(words)
        self.assertEqual(sum("aurora" in i for i in game.WORLD.current()), 1)
        # It lasts an hour, then the sky is clear again.
        with patch("time.time", return_value=time.time() + game.AURORA_SECONDS + 1):
            self.assertEqual(set(game.forest("Cy")["skies"]), {None})

    def test_words_refused_in_the_dark_never_reach_the_sky(self):
        self.by_firelight()
        game.enter("Dee")
        words = "dawn veil"
        self.at("Ann").say(words)
        self.at("Ann").teach("turn rust")
        self.confirm("Ann")
        self.at("Bo").say(words)
        self.at("Cy").say("put out the fire")
        self.at("Cy").say(words)
        self.assertEqual(game.last("Cy")["status"], "refused")
        self.assertEqual(set(game.forest("Cy")["skies"]), {None})
        self.assertFalse(any("aurora" in i for i in game.WORLD.current()))
        # The next third campsite brings it, over the places the words really changed.
        self.at("Dee").say(words)
        self.assertEqual(next(i for i in reversed(game.WORLD.current()) if "aurora" in i)["aurora"]["places"], ["Ann", "Bo", "Dee"])

    def test_the_aurora_answers_nobodys_call(self):
        # The sky answers a spell that has travelled. Words cannot call or clear it.
        self.firelight("Ann")
        before = game.WORLD.of("Ann")
        for words in ("call the aurora", "northern lights", "clear the aurora", "build the aurora"):
            reply = game.Dialogue("Ann").say(words)
            self.assertNotIn("issue", reply)
            # Nor does the spirit guess that the words mean the aurora.
            self.assertNotIn("aurora", reply.get("reply", "").replace(words, ""))
            self.assertEqual(game.WORLD.of("Ann"), before)
        view = game.forest("Ann")
        self.assertFalse([w for w in view["phrases"] if "aurora" in w])

    def test_shared_words(self):
        self.by_firelight()
        self.assertTrue(self.at("Ann").say("welcome spring")["ask"])
        self.assertTrue(self.at("Ann").teach("turn teal")["confirm"])
        self.confirm("Ann")
        self.assertNotIn("welcome spring", game.forest("Cy")["phrases"])
        before = game.SPARK.known()
        issue = game.last("Cy")
        self.assertIn("turn teal", self.at("Cy").say("What does “welcome spring” mean?")["reply"])
        self.assertIn("at Ann", self.at("Cy").say("Who taught you that?")["reply"])
        self.assertIn("haven't been taught", self.at("Cy").say("Who taught you build a fire?")["reply"])
        self.assertEqual(game.last("Cy"), issue)
        self.assertEqual(game.SPARK.known(), before)
        self.assertTrue(self.at("Bo").say("make it lovely")["ask"])
        self.assertTrue(self.at("Bo").teach("welcome spring, then turn gold")["confirm"])
        taught = self.confirm("Bo")
        first = taught["issue"]
        second = self.at("Cy").say("make it lovely")["issue"]
        self.assertEqual([n for n, *_ in game.forest("Ann", since=0)["echoes"]], [first, second])
        self.assertEqual([n for n, *_ in game.forest("Bo", since=first)["echoes"]], [second])
        self.assertFalse(game.forest("Ann", second)["echoes"])
        self.assertIn("turn teal, then turn gold", self.at("Cy").say("What does that mean?")["reply"])

        self.at("Cy").say("make it lovely")  # Already done.
        self.assertFalse(game.forest("Ann", since=second)["echoes"])
        standing = game.SPARK.known()
        memory = self.words("Ann")[0]["memory"]
        self.assertEqual(memory["places"], 3)
        self.assertEqual(memory["woven"], ["make it lovely"])
        self.assertEqual(memory["moments"][-1]["issue"], second)
        self.assertTrue(memory["moments"][-1]["nested"])
        self.assertEqual(memory["moments"][-1]["words"], "make it lovely")
        self.assertIn("gold", memory["moments"][-1]["change"])
        self.assertEqual(game.SPARK.known(), standing)

    def test_ending_after_another_player_restarts(self):
        mark = game.forest("Ann")["mark"]
        self.neglect("Ann")
        game.WORLD.over()["stood"] = 19.8
        end = game.forest("Cy")["over"]
        self.assertEqual(end["score"], "Stood 19 seconds, 3 campsites.")
        self.assertTrue(end["line"].startswith("A fire was left burning at Ann. Nobody put it out, and the forest burned."))
        self.assertEqual(game.forest("Ann")["over"], end)
        game.enter("Bo")
        self.assertIsNone(game.WORLD.over())
        self.assertIsNone(game.forest(mark=mark)["you"])

    def test_loss_is_a_world_outcome_and_the_spirit_remembers_it_after_regrowth(self):
        words = "start the evening"
        self.assertTrue(self.at("Bo").say(words)["ask"])
        review = self.at("Bo").teach("light a fire, then turn gold")
        self.assertTrue(review["confirm"])
        self.confirm("Bo")
        self.assertIsNone(game.WORLD.over())
        self.neglect("Bo")
        game.SPARK.load_grammar(game.WORLD.root / "grammar.json")
        game.enter("Cy")
        game.enter("Bo")
        before = game.SPARK.known()
        self.at("Bo").say("put out the fire")
        bo = self.at("Bo")
        previous = game.last("Bo")
        answer = bo.say("Do you remember start the evening?")["reply"]
        self.assertIn("light a fire, then turn gold", answer)
        self.assertIn("At Bo in an earlier forest", answer)
        self.assertNotIn("at Bo", bo.say("where has it worked?")["reply"])
        self.assertEqual(game.SPARK.known(), before)
        self.assertEqual(game.last("Bo"), previous)
        self.assertTrue(bo.say("start the evening means turn copper")["confirm"])
        self.assertEqual(game.SPARK.known(), before)
        self.assertIn("issue", bo.say(words))
        self.assertIsNone(game.WORLD.over())
        self.assertIn("sparked the fire", bo.say("What happened last time?")["reply"])
        self.assertEqual(game.SPARK.known()[0]["ok"], 2)

    def test_only_live_fires_score(self):
        self.at("Ann").say("light a fire, then turn gold")
        with patch("time.time", return_value=game.WORLD.of("Ann")["kindled"] + WILD_SECONDS):
            self.assertEqual(game.forest("Ann")["fires"], 1)
        self.at("Ann").say("put out the fire")
        self.assertEqual(game.forest("Ann")["fires"], 0)
        self.at("Ann").say("light a fire, then turn gold")
        self.assertEqual(game.forest("Ann")["fires"], 1)
        with patch("time.time", return_value=game.WORLD.of("Ann")["kindled"] + LOOSE_SECONDS):
            self.assertEqual(game.forest("Ann")["fires"], 0)
            self.assertTrue(game.WORLD.over())

    def test_spirit_notices_the_place_without_proposing_a_spell(self):
        self.enterContext(patch.object(game, "come_out", game.lit))
        ann = self.at("Ann")
        self.assertEqual(ann.listen()["reply"], game.IN_THE_DARK)
        self.firelight("Ann")
        self.assertIn("fire", ann.listen()["reply"])
        name = game.WORLD.of("Ann")["name"]
        game.WORLD.keep({**game.WORLD.held[name], "northern": {"color": "teal", "until": time.time() + 60}})
        self.assertIn("sky", ann.listen()["reply"])
        game.WORLD.keep({**game.WORLD.held[name], "northern": {"color": "teal", "until": time.time() - 1}})
        self.assertNotIn("sky", ann.listen()["reply"])
        ann.say("put out the fire")
        self.assertEqual(ann.listen()["reply"], game.IN_THE_DARK)

    def test_listening_interrupts_neither_a_lesson_nor_a_fire(self):
        self.assertEqual(self.at("Ann").listen()["cue"], "observe")
        self.at("Ann").say("light a fire")
        self.assertEqual(self.at("Ann").listen()["cue"], "observe")
        with patch("time.time", return_value=game.WORLD.of("Ann")["kindled"] + WILD_SECONDS + 10):
            self.assertEqual(self.at("Ann").listen()["cue"], "observe")
        self.at("Ann").invent("keep the glow")
        self.assertNotIn("question", game.Dialogue("Ann").respond("listen", {}))
        check = self.at("Ann").teach("turn gold")
        self.assertTrue(check["confirm"])
        self.assertNotIn("proposal", game.Dialogue("Ann").respond("listen", {}))
        self.assertTrue(self.confirm("Ann")["learned"])
        self.at("Ann").say("turn teal")
        before = game.WORLD.of("Ann")
        count, standing = len(game.WORLD.issues), game.SPARK.known()
        with patch("time.time", return_value=before["kindled"] + WILD_SECONDS + 10):
            for _ in range(3):
                idea = self.at("Ann").listen()
                self.assertNotIn("keep the glow", json.dumps(idea))
                self.assertEqual(idea["cue"], "observe")
        with patch("time.time", return_value=before["kindled"] + LOOSE_SECONDS - 1):
            self.assertEqual(self.at("Ann").listen()["cue"], "observe")
        self.assertEqual(game.WORLD.of("Ann"), before)
        self.assertEqual(len(game.WORLD.issues), count)
        self.assertEqual(game.SPARK.known(), standing)
        with patch("time.time", return_value=before["kindled"] + WILD_SECONDS + 10):
            self.at("Ann").say("keep the glow")
            self.assertEqual((game.WORLD.of("Ann")["lichen"], game.last("Ann")["source"]), ("gold", "input"))

    def test_a_color_word_waits_for_a_fire_wherever_it_travels(self):
        for player in ("Ann", "Cy"): self.at(player).say("light a fire")
        words, longer = "warm the lichen", "settle in for the night"
        self.assertTrue(self.at("Ann").say(words)["ask"])
        self.assertTrue(self.at("Ann").teach("turn gold")["confirm"])
        self.assertTrue(self.confirm("Ann")["learned"])
        self.assertNotIn(words, game.forest("Bo")["phrases"])
        standing = game.SPARK.known()
        self.at("Bo").say(words)
        self.assertEqual((game.last("Bo")["status"], game.last("Bo")["line"]), ("refused", FIRELIGHT))
        self.assertEqual(game.SPARK.known(), standing)
        self.assertFalse(game.forest("Ann", since=0)["echoes"])
        self.at("Cy").say(words)
        self.assertIn(f"“{words}” at Cy", game.forest("Ann", since=0)["echoes"][0][1])
        self.assertTrue(self.at("Ann").say(longer)["ask"])
        self.assertTrue(self.at("Ann").teach(f"{words}, turn teal and put out the fire")["confirm"])
        self.assertTrue(self.confirm("Ann")["learned"])
        self.at("Bo").say("light a fire")
        self.assertIn("issue", self.at("Bo").say(longer))
        settled = game.WORLD.of("Bo")
        self.assertEqual((settled["lichen"], fire(settled)), ("teal", None))
        self.assertIn("turn gold", self.at("Bo").say(f"what does {words} mean?")["reply"])
        self.at("Bo").say(words)
        self.assertEqual(game.WORLD.of("Bo"), settled)
        self.at("Bo").say("light a fire")
        self.assertEqual(fire(game.WORLD.of("Bo")), "burning")

    def test_terrain_words_cannot_break_a_portable_spell(self):
        for i in range(3, 13):
            game.enter("Hill " + chr(97+i))
        hill = self.at("Hill m")
        self.assertEqual(game.WORLD.of("Hill m")["name"], "little pine campsite")
        for actor, words, steps in ((hill, "hearthside gathering", "light a fire, then turn gold"),
                                    (self.at("Ann"), "frost bloom", "turn silver")):
            actor.invent(words)
            actor.teach(steps)
            self.assertTrue(actor.confirm(actor.question.version, try_now=False)["learned"])
        for name in ("Ann", "Bo", "Hill m"):
            for words in ("hearthside gathering", "frost bloom"):
                self.assertIn("issue", self.at(name).say(words))
                turn = game.last(name)
                self.assertEqual(turn["steps"][0]["place"], game.WORLD.of(name)["name"])
                self.assertEqual(turn["spoken"], words)
        # “the pine campsite” is a local alias here. Birch is a different destination.
        self.assertNotIn("issue", hill.say("frost bloom at the birch campsite"))
        self.assertNotIn("issue", hill.say("frost bloom tomorrow"))

    def test_scene_and_step_evidence_do_not_credit_a_refused_draft(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.say("turn teal")
        ann.invent("starseat")
        ann.teach("turn teal, then turn gold")
        self.confirm("Ann")
        self.assertIn("Only 1 of 2", ann.trace("starseat", "last")["reply"])
        ann.say("starseat")
        trail = ann.trace("starseat")["provenance"]
        self.assertEqual(len(trail["uses"]), 1)
        first, second = trail["attempts"]
        self.assertEqual(first["step_changes"], [False, True])
        self.assertNotEqual(first["scene"].get("lichen"), "gold")
        self.assertEqual(second["outcome"], "unchanged")
        ann.invent("emberseat")
        # The first two steps work. The third needs the fire the second put out.
        ann.teach("turn plum, then put out the fire, then turn silver")
        self.confirm("Ann")
        trail = ann.trace("emberseat")["provenance"]
        self.assertFalse(trail["uses"])
        attempt, = trail["attempts"]
        self.assertEqual((attempt["outcome"], attempt["blocked_step"]), ("refused", 3))
        self.assertIsNone(attempt["step_changes"])
        # The refused draft left the lichen as it was.
        self.assertEqual(game.WORLD.of("Ann")["lichen"], "gold")
        self.assertIn("step 3", ann.trace("emberseat", "last")["reply"])
        self.assertIn("I stopped at step 3", ann.say("Do you remember emberseat?")["reply"])

    def test_observations_follow_the_campsite_without_starting_a_lesson(self):
        ann = self.at("Ann")
        ann.say("light a fire, then turn gold")
        self.assertIn("Yes", ann.say("Is there a fire pit here?")["reply"])
        self.assertNotIn("Yes", self.at("Bo").say("Is there a fire pit here?")["reply"])
        for line in ("What do you see?", "I feel at home", "I wish we could stay"):
            self.assertEqual(set(ann.say(line)), {"reply"})
            self.assertIsNone(ann.question)
        # What the spirit offers when it does not know, it can do however it is asked.
        self.assertIn("what I see here", ann.say("What makes a forest fall?")["reply"])
        seen = game.whisper(game.WORLD.of("Ann"))
        for line in ("What do you see?", "What do you see here?", "What can you see from here?", "Tell me what you see here.",
                     "what do you see around here now", "Look around", "What do you see, spirit?"):
            self.assertEqual(ann.say(line), {"reply": seen}, line)
            self.assertIsNone(ann.question)
        self.assertNotEqual(ann.say("What do you see there?"), {"reply": seen}, "somewhere else is not here")
        self.assertEqual(len(game.WORLD.issues), 1)

    def test_a_named_thing_in_a_lesson_is_not_a_slot(self):
        self.assertTrue(self.at("Ann").say("make a cozy fire pit")["ask"])
        draft = self.at("Ann").teach("light a fire, then turn gold, then turn teal")
        self.assertNotIn("whatever you name", draft["reply"])
        self.assertIn("issue", self.confirm("Ann"))
        self.assertIn("make a cozy fire pit", game.forest("Ann")["phrases"])
        self.assertNotIn("make a cozy fire pit", game.forest("Cy")["phrases"])
        self.assertNotIn("make a cozy castle", game.forest("Cy")["phrases"])
        self.assertIn("issue", self.at("Cy").say("make a cozy fire pit"))
        self.assertEqual((game.WORLD.of("Cy")["things"], game.WORLD.of("Cy")["lichen"]), (["fire pit"], "teal"))
        self.assertIn("light a fire, then turn gold", self.at("Cy").say("what does that mean?")["reply"])
        self.assertFalse(self.words("Bo"))
        self.assertEqual(self.words("Cy")[0]["words"], "make a cozy fire pit")
        self.assertIn("cozy fire pit", game.forest("Ann", since=0)["echoes"][0][1])
        self.assertTrue(self.at("Bo").say("make a cozy castle")["ask"])

    def test_whole_request_after_teaching(self):
        self.assertTrue(self.at("Ann").say("wake the hearth, then turn gold")["ask"])
        self.assertTrue(self.at("Ann").teach("light a fire, then turn silver")["confirm"])
        self.assertIn("issue", self.confirm("Ann"))
        self.assertEqual((game.WORLD.of("Ann")["things"], game.WORLD.of("Ann")["lichen"]), (["fire pit"], "gold"))
        self.assertFalse(game.WORLD.over())

    def test_review_shows_nested_steps_and_their_revisions(self):
        self.by_firelight()
        visit = lambda move, **body: game.Dialogue("Bo").respond(move, body)
        self.at("Ann").say("morning glow")
        self.at("Ann").teach("turn plum, then turn copper")
        self.assertTrue(self.confirm("Ann")["learned"])
        visit("say", text="turn teal")
        question = visit("say", text="dappled glow")["question"]
        review = visit("teach", question=question, text="light a fire, then turn gold, then morning glow")
        self.assertIn("light a fire, then turn gold, then turn plum, then turn copper", review["reply"])
        before = game.WORLD.of("Bo")
        self.repair("Ann")
        self.at("Ann").teach("turn silver, then turn violet")
        self.assertTrue(self.confirm("Ann")["learned"])
        revised = visit("confirm", **review)
        self.assertTrue(revised["confirm"])
        self.assertNotEqual(revised["proposal"], review["proposal"])
        self.assertIn("light a fire, then turn gold, then turn silver, then turn violet", revised["reply"])
        self.assertNotIn("turn plum", revised["reply"])
        self.assertEqual(game.WORLD.of("Bo"), before)
        self.assertTrue(visit("confirm", **revised)["learned"])
        here = game.WORLD.of("Bo")
        self.assertEqual((here["things"], here["lichen"]), (["fire pit"], "violet"))
        self.assertIn("light a fire, then turn gold, then turn silver, then turn violet", self.at("Cy").preview("dappled glow")["reply"])

    def test_a_color_without_firelight_leaves_no_lesson_waiting(self):
        talk = self.at("Ann")
        seen = game.look("Ann", issue=talk.respond("say", {"text": "turn blue"})["issue"])["receipt"]
        self.assertEqual((seen["line"], seen["flicker"]), (game.FIRELIGHT, "blue"))
        self.assertIsNone(talk.question)
        self.assertEqual(talk.confirm(None), {"reply": "That lesson is no longer waiting."})
        self.assertTrue(game.Dialogue("Ann").respond("teach", {"text": "turn blue"}).get("stale"))
        self.assertTrue(game.Dialogue("Ann").respond("confirm", {"definition": "turn blue"}).get("stale"))
        self.assertFalse(game.SPARK.known())
