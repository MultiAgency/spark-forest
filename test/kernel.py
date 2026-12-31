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
import agents
import chronicle
from world import COLD_SECONDS, EMBERS_SECONDS, TERRAIN, World, fire, logs


class Spirit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global game
        root = tempfile.TemporaryDirectory()
        cls.addClassCleanup(root.cleanup)
        import game
        game.start(World(Path(root.name)))
        cls.addClassCleanup(game.stop)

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
        self.talks = {}
        for name in ("Ann", "Bo", "Cy"):
            game.enter(name)

    def firelight(self, *players):
        """The spirit's own magic needs a fire. Light one without playing a turn."""
        for player in players:
            here = game.WORLD.of(player)
            if "fire pit" not in here["things"]: here["things"].append("fire pit")
            here.update(fed=time.time(), live=True)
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
                here.update(fed=time.time(), live=True)
                world.keep(here)
            return here
        self.enterContext(patch.object(World, "join", kindled))

    def neglect(self, player):
        """End the forest the only way it ends: a fire left to burn out."""
        here = game.WORLD.of(player)
        if "fire pit" not in here["things"]: here["things"].append("fire pit")
        for key in ("kindled", "out", "laid"): here.pop(key, None)
        here.update(fed=time.time() - COLD_SECONDS - 1, live=True)
        game.WORLD.keep(here)
        game.WORLD.settle()
        self.assertTrue(game.WORLD.over())

    def woodfall(self, player):
        """Let a full pile's worth of dry wood fall near a campsite, as the hours would."""
        here = game.WORLD.of(player)
        here.pop("gathered", None)
        game.WORLD.keep(here)

    def bare(self, player):
        """Every fallen log near a campsite was used just now."""
        here = game.WORLD.of(player)
        here["gathered"] = time.time()
        game.WORLD.keep(here)

    def seen(self, player):
        """What a visitor sees, less the forest's age, which grows by itself."""
        view = game.forest(player)
        del view["age"], view["standing"]
        return view

    def at(self, name):
        return self.talks.setdefault(name, game.Dialogue(name))

    def confirm(self, player):
        talk = self.at(player)
        review = talk.export(talk.question.review(), game.WORLD.of(player)) if talk.question else {}
        fresh = game.Dialogue(player, agent=talk.agent)
        answer = fresh.respond("confirm", review)
        talk.question = fresh.question
        return answer

    def undo(self, player, response):
        result = self.at(player).undo(response["issue"], response["undo"])
        self.assertEqual(game.last(player)["status"], "undone", result)
        self.assertNotIn("ask", result)
        self.assertNotIn("question", result)

    def repair(self, player):
        # Seed a failing phrase to exercise revisions independently of local Undo.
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
        teach("duskgarden", "glowtime, then add log")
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
        self.assertEqual(len(game.SPARK.rows()), 1)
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
                              ("softglow","add log")):
            d.invent(word)
            self.assertTrue(d.teach(meaning)["confirm"])
            self.assertTrue(d.confirm(d.question.version, try_now=False)["learned"])
        d.say("morningdew")
        game.name_campsite("Azurequill","New Vale")
        root = game.WORLD.root
        before = snapshot(root)
        after, counts, _ = prepare(before,"erase","AZUREQUILL")
        self.assertEqual(counts["dependent spells"],1)
        self.assertNotIn("azurequill",json.dumps(after).lower())
        commit(root,before,after)
        game.WORLD = World(root)
        game.SPARK.load_grammar(root / "grammar.json")
        self.assertIsNone(game.WORLD.find("Azurequill"))
        here = game.WORLD.find("New Vale")
        self.assertEqual(here["lichen"],"copper")
        self.assertEqual(game.SPARK.known()[0]["by"],here["ref"])
        self.assertIn("softglow",game.forest(here["ref"])["phrases"])
        self.assertIn("issue",self.at("Bo").say("softglow"))
        self.assertNotIn("azurequill",json.dumps(game.book(here["ref"])).lower())

    def test_overlong_moves_never_run_a_prefix(self):
        d = self.at("Ann")
        first = "turn silver, then turn gold, then turn ultramarine, then add kindling, then spark, then turn azure, then turn periwinkle, then add log, then turn vermilion, then turn strawberry, then put out the fire"
        self.assertEqual(len(first), 200)
        for tail in ("!", ", then turn plum"):
            self.assertTrue(d.respond("say", {"text": first + tail})["failed"])
        q = d.respond("invent", {"text": "first light"})["question"]
        self.assertTrue(d.respond("teach", dict(question=q, text=first + "!"))["failed"])
        self.assertTrue(d.respond("confirm", dict(question=q, definition=first + "!"))["failed"])
        self.assertFalse(game.WORLD.issues)
        self.assertFalse(game.SPARK.known())
        for length in (199, 200):
            self.assertIn("issue", d.respond("say", {"text":"add" + " "*(length-11) + "kindling"}))

    def test_no_wild_growth_from_actions_or_lessons(self):
        ann = self.at("Ann")
        ann.say("make a cozy fire pit")
        ann.teach("add kindling, then spark, then add log, then add log")
        self.assertTrue(self.confirm("Ann")["learned"])
        bo = self.at("Bo")
        bo.say("add kindling, then spark, then add log")
        before = game.WORLD.of("Bo")
        for item in ("hay", "brush", "branches", "stones", "sign", "log pile", "mist"):
            for text in ("build the " + item, "make a cozy " + item):
                self.assertNotIn("reading", bo.preview(text))
                self.assertNotIn("issue", bo.say(text))
        self.assertEqual(game.WORLD.of("Bo"), before)
        self.assertFalse(game.WORLD.over())
        self.assertIn("issue", bo.say("make a cozy fire pit"))

    def test_shared_demonstration_preserves_public_parents_and_effective_steps(self):
        self.by_firelight()
        ann, bo = self.at("Ann"), self.at("Bo")
        ann.say("mistfall")
        ann.teach("turn gold")
        self.confirm("Ann")
        bo.say("turn teal, then mistfall")
        draft = game.forest("Bo")["sequence"]
        self.assertEqual(draft, "turn teal, then mistfall")
        review = bo.respond("invent", dict(text="soft night", sequence=draft))
        self.assertTrue(bo.respond("confirm", dict(review, source="save"))["learned"])
        parent, child = chronicle.lessons(game.WORLD)
        self.assertEqual(child["woven_from"], [parent["revision"]])
        self.repair("Ann")
        ann.teach("turn copper")
        self.confirm("Ann")
        self.at("Cy").say("soft night")
        cy = game.WORLD.of("Cy")
        self.assertEqual(cy["lichen"], "copper")
        bo.say("turn silver")
        bo.say("turn silver, then turn plum")
        self.assertEqual(game.forest("Bo")["sequence"], "turn silver, then turn plum")
        bo.say("turn amber")
        bo.say("add log, then add log")
        self.assertEqual(game.forest("Bo")["sequence"],
                         "turn silver, then turn plum, then turn amber, then add log, then add log")

    def test_poll_reuses_geography_and_lessons_but_recomputes_fire(self):
        ann = self.at("Ann")
        self.assertFalse(game.forest("Ann")["remembers"])
        ann.say("first glow")
        ann.teach("add kindling, then spark, then add log")
        first = self.confirm("Ann")
        view = game.forest("Ann")
        self.assertNotIn("familiar", view)
        # Any taught words, wherever they were taught, and even for a visitor with no campsite.
        self.assertTrue(view["remembers"] and game.forest()["remembers"])
        view["campsites"][0]["things"].clear()
        fed = game.WORLD.of("Ann")["fed"]
        game.WORLD.map_places()
        with patch.object(Path, "read_text", side_effect=AssertionError("poll read disk")), \
                patch.object(game.WORLD, "campsites", side_effect=AssertionError("map rebuilt")), \
                patch("time.time", return_value=fed + EMBERS_SECONDS + 80):
            dying = game.forest(mark=view["mark"], issue=first["issue"])
            self.assertEqual(dying["fires"], 1)
            self.assertEqual(dying["campsites"][0]["fire"], "embers")
            # Unfed, it is heading for the trees: 80 seconds into the 15 minutes before it escapes.
            self.assertEqual((dying["campsites"][0]["sparks"], dying["campsites"][0]["urgency"]), (True, round(80 / 900, 2)))
            self.assertEqual(dying["phrases"], ["first glow"])
            self.assertEqual(dying["receipt"]["line"], "I added kindling. I sparked the fire. I added a log. The new log is catching.")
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
                self.assertTrue(ann.teach("add kindling, then spark, then add log")["ask"])
            self.assertEqual(output.getvalue(), "")
            with patch.object(game.WORLD, "build", side_effect=ValueError(private)):
                self.at("Bo").say("add kindling, then spark, then add log")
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
        self.assertNotIn("demonstration", review(words, "turn copper, then add kindling, then spark"))
        self.assertNotIn("demonstration", review(words, "add kindling, then spark, then add log, then add log"))
        self.assertNotIn("demonstration", review("add kindling, then spark, then add log, then moonlichen", definition))
        self.assertEqual(game.WORLD.of("Ann"), original)
        self.assertFalse(game.WORLD.issues)
        self.assertFalse(game.SPARK.known())
        self.assertFalse(game.book("Ann")["words"])
        saved = game.Dialogue("Ann").respond("confirm", dict(shown, source="save", demonstration={"fire":"blazing"}))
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
            review = game.Dialogue("Ann").respond("teach", dict(question=ask["question"], text="add kindling, then spark, then add log"))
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
        self.assertIn("add kindling, then spark, then add log", self.at("Bo").preview("dawn ring")["reply"])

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
        self.at("Ann").teach("add kindling, then spark, then add log")
        self.confirm("Ann")
        self.at("Bo").say("please evening bells")
        self.assertEqual(game.book("Bo")["pages"][0]["words"], "evening bells")
        self.assertEqual(game.forest("Ann", find="Bo")["memory"]["words"], "evening bells")
        self.assertIn("Bo", self.at("Ann").say("where was evening bells used?")["reply"])
        self.assertIn("evening bells", game.forest("Ann", since=0)["echoes"][0][1])
        before = game.SPARK.known()[0]
        self.at("Bo").invent("dawn ring")
        review = self.at("Bo").teach("evening bells, then add log")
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
        use = bo.respond("say", dict(text="Please, moonlichen", reading=preview["reading"]))
        self.assertEqual(game.last("Bo")["spoken"], "moonlichen")
        self.assertEqual(game.forest("Ann", find="Bo")["memory"]["words"], "moonlichen")
        self.assertIn("Bo", chronicle.last_telling(game.WORLD, "moonlichen"))
        child = bo.respond("say", dict(text="Call that silverfall", observed=use["issue"]))
        self.assertEqual(child["definition"], "moonlichen")
        self.assertIn("is woven from", child["reply"])
        self.assertNotIn("reading", bo.preview("Please, moonlichen, then add kindling, then spark, then add log"))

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
        for words in ("trace moon glow", "where was mist invented", "name this campsite moss"):
            with self.subTest(words=words):
                self.assertTrue(talk.invent(words)["name_needed"])
                self.assertIsNone(talk.question)
                for inventing in (True, False):
                    question = dict(words=words, request=words, mark=mark, inventing=inventing)
                    for move in ("teach", "confirm"):
                        answer = game.Dialogue("Ann").respond(move, {
                            "question": question, "text": "add kindling, then spark, then add log",
                            "definition": "add kindling, then spark, then add log", "proposal": "old",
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
            self.assertTrue(game.SPARK.confirm(name+" at {P}", ["add kindling at {P}", "spark at {P}", "add log at {P}"], "Bo"))
        game.SPARK.load_grammar(game.WORLD.root / "grammar.json")

        def visit(move, words, **extra):
            return game.Dialogue("Ann").respond(move, dict(text=words, **extra))

        before = game.WORLD.of("Ann")
        for words, form in (("TRACE   Moon Glow!", "trace moon glow at {P}"),):
            preview = visit("preview", words)
            self.assertIn("add kindling, then spark, then add log", preview["reply"])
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
            self.undo("Ann", result)
            self.assertEqual(game.WORLD.of("Ann"), before)

        follow_up = visit("say", "trace that", about="moon glow")
        self.assertEqual(follow_up["command"], "Trace expression")
        self.assertEqual(follow_up["about"], "moon glow")
        self.assertIn("turn silver", visit("command", "trace that", about=follow_up["about"])["reply"])
        self.assertIn("provenance", visit("command", "trace moon glow"))
        self.assertTrue(visit("command", "moon glow")["failed"])
        self.assertEqual(game.WORLD.of("Ann"), before)

    def test_revisiting_a_failed_legacy_lesson_can_repair_only_that_lesson(self):
        words = "trace moon glow"
        self.assertTrue(game.SPARK.confirm(words+" at {P}", ["add kindling at {P}", "spark at {P}", "add log at {P}"], "Bo"))

        def visit(move, **body):
            return game.Dialogue("Ann").respond(move, body)

        choice = visit("say", text="Trace\u00a0moon glow")
        self.assertIn("command", choice)
        used = visit("say", text=words, reading=choice["reading"])
        self.undo("Ann", used)
        self.assertFalse(game.SPARK.wary(game.last("Ann")["used"]))
        game.SPARK.record(game.last("Ann")["used"], "failed", "Ann")
        retry = visit("say", text=words, reading=choice["reading"])
        review = visit("teach", question=retry["question"], text="add kindling, then spark, then add log, then add log")
        self.assertTrue(review.get("confirm"), review)
        self.assertTrue(visit("confirm", **review)["learned"])
        self.assertEqual(game.WORLD.of("Ann")["things"], ["fire pit"])
        self.assertEqual(logs(game.WORLD.of("Ann")), 1)
        stale = visit("say", text=words, reading=choice["reading"])
        self.assertNotIn("issue", stale)
        self.assertIn("add log", stale["reply"])
        self.assertNotEqual(stale["reading"], choice["reading"])

    def test_only_the_latest_change_with_its_private_receipt_can_be_undone(self):
        def visit(action, **body):
            return game.Dialogue("Ann").respond(action, body)

        old = visit("say", text="add kindling, then spark, then add log")
        new = visit("say", text="add log")
        number = new["issue"]
        public = [game.forest("Ann", issue=number), game.look("Ann", issue=number), game.book("Ann")]
        self.assertNotIn(new["undo"], json.dumps(public))
        self.assertNotIn(new["undo"], (game.WORLD.root / "issues.json").read_text())
        for body in (old, {"issue": number}, dict(new, undo=old["undo"]), dict(new, undo="🍂"),
                     dict(new, issue=True), dict(new, issue=str(number)), dict(new, undo=4)):
            self.assertTrue(visit("undo", **body)["stale"])
            self.assertEqual(logs(game.WORLD.of("Ann")), 1)
        self.assertTrue(game.Dialogue("Bo").respond("undo", new)["stale"])
        self.assertNotIn("stale", visit("undo", **new))
        self.assertEqual(logs(game.WORLD.of("Ann")), 2)
        self.assertEqual(game.WORLD.of("Ann")["things"], ["fire pit"])
        self.assertTrue(visit("undo", **new)["stale"])
        self.assertTrue(visit("undo", **old)["stale"])
        self.assertEqual(game.look("Ann", issue=number)["receipt"]["status"], "undone")
        self.assertNotIn("undo", game.Dialogue("Ann", agent=True).say("turn copper"))

    def test_feed_preview_cannot_spend_a_different_supply(self):
        self.at("Ann").say("add kindling, then spark, then add log")
        self.at("Ann").invent("kindle night")
        self.at("Ann").teach("add log")
        self.confirm("Ann")
        preview = self.at("Ann").preview("kindle night")
        self.at("Ann").say("add log")
        before = game.last("Ann")
        answer = game.Dialogue("Ann").respond("say", dict(preview, text="kindle night"))
        self.assertIn("fire has changed", answer["reply"])
        self.assertEqual(game.last("Ann"), before)
        self.assertEqual(logs(game.WORLD.of("Ann")), 0)

    def test_loading_a_forest_preserves_fire_spells_and_their_dependents(self):
        ann = self.at("Ann")
        for words, meaning in (("first glow", "add kindling, then spark, then add log"), ("summer dusk", "first glow then turn gold")):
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
        self.assertEqual(logs(game.WORLD.of("Bo")), 2)

    def test_putting_out_a_fire_keeps_the_hearth(self):
        ann = self.at("Ann")
        ann.say("add kindling, then spark, then add log")
        self.assertIn("put out the fire", game.forest("Ann")["asks"])
        turn = ann.say("put out the fire")
        self.assertEqual(game.look("Ann", issue=turn["issue"])["receipt"]["line"],
                         "I put out the fire. Fireflies rise from the ashes.")
        here = game.WORLD.of("Ann")
        self.assertEqual((here["things"], fire(here), "live" in here), (["fire pit"], "cold", False))
        # One sitting at the fire is one line of the Chronicle.
        self.assertEqual([page["line"] for page in game.book("Ann")["pages"]],
                         ["Someone lit the fire, added a log and put it out."])
        self.assertNotIn("put out the fire", game.forest("Ann")["asks"])

    def test_the_chronicle_tells_a_sitting_at_the_fire_as_one_line(self):
        start = time.time()
        wren, fern = game.Dialogue("Ann", visitor="Wren"), game.Dialogue("Ann", visitor="Fern")
        for at, talk, words in [(0, wren, "add kindling"), (60, wren, "spark"), (120, wren, "add log"),
                                (180, fern, "add log"), (200, wren, "turn gold"), (240, wren, "add log"),
                                (240 + game.chronicle.SITTING + 1, wren, "put out the fire")]:
            with patch("time.time", return_value=start + at):
                talk.say(words)
        # Newest first. A colour, another visitor or a long pause each begins a new line.
        self.assertEqual([page["line"] for page in game.book("Ann")["pages"]], [
            "Wren put out the fire.", "Wren added a log.", "The lichen turned gold.",
            "Fern added a log.", "Wren lit the fire and added a log."])

    def test_the_spirit_remembers_who_did_it_here(self):
        start = time.time()
        wren, fern = game.Dialogue("Ann", visitor="Wren"), game.Dialogue("Ann", visitor="Fern")
        stranger = game.Dialogue("Ann")
        with patch("time.time", return_value=start):
            self.assertEqual(wren.say("who lit the fire?")["reply"], "Nobody has lit a fire here yet.")
            wren.say("add kindling, then spark")
        with patch("time.time", return_value=start + 120):
            fern.say("add log")
            wren.invent("sunwake")
            self.assertTrue(wren.confirm(wren.teach("turn gold")["proposal"])["learned"])
        with patch("time.time", return_value=start + 1300):
            stranger.say("put out the fire")
        with patch("time.time", return_value=start + 1320):
            self.assertEqual(fern.say("Who lit the fire?")["reply"], "Wren did, 22 minutes ago.")
            self.assertEqual(wren.say("who lit the fire")["reply"], "You did, 22 minutes ago.")
            self.assertEqual(wren.say("who added a log?")["reply"], "Fern did, 20 minutes ago.")
            self.assertEqual(wren.say("who turned you gold?")["reply"], "You turned me gold, with “sunwake”, 20 minutes ago.")
            self.assertEqual(fern.say("who turned you teal?")["reply"], "Nobody has turned me teal here.")
            self.assertEqual(wren.say("who put out the fire?")["reply"], "A visitor to Ann did, just now.")
        # Another campsite keeps its own memory.
        self.assertEqual(game.Dialogue("Bo").say("who lit the fire?")["reply"], "Nobody has lit a fire here yet.")

    def test_a_spell_can_put_out_the_fire_after_review(self):
        ann = self.at("Ann")
        ann.say("add kindling, then spark, then add log")
        ann.invent("close the day")
        review = ann.teach("put out the fire")
        self.assertTrue(ann.confirm(review["proposal"], try_now=False)["learned"])
        preview = game.Dialogue("Bo", agent=True).respond("preview", {"text": "close the day"})
        self.assertEqual(preview["steps"], [{"tool": "douse", "thing": "fire"}])
        self.assertIn("means put out the fire", ann.preview("close the day")["reply"])
        ann.say("close the day")
        here = game.WORLD.of("Ann")
        # The pit stays when its fire is out.
        self.assertEqual((fire(here), "fire pit" in here["things"]), ("cold", True))

    def test_feed_then_put_out_reports_the_final_hearth(self):
        self.at("Bo").say("add kindling, then spark, then add log")
        turn = self.at("Bo").say("add log, then put out the fire")
        receipt = game.look("Bo", issue=turn["issue"])["receipt"]
        story = game.book("Bo")["pages"][0]["line"]
        self.assertEqual(fire(game.WORLD.of("Bo")), "cold")
        self.assertEqual(story, "Someone lit the fire, added two logs and put it out.")
        # The receipt tells this turn alone. The Chronicle folds it into the sitting it belongs to.
        self.assertTrue(receipt["line"].startswith("I added a log. I put out the fire."), receipt["line"])
        # The pit has no other way out of the campsite.
        self.assertNotIn("issue", self.at("Bo").say("remove the fire pit"))
        self.assertIn("fire pit", game.WORLD.of("Bo")["things"])

    def test_no_op_preserves_the_last_real_change_for_undo(self):
        first = self.at("Ann").say("add kindling, then spark, then add log")
        # Kindling and a spark change nothing on a fire already burning.
        self.at("Ann").say("add kindling, then spark")
        self.assertEqual(game.forest("Ann")["last"]["undoable"], first["issue"])
        self.assertNotIn("stale", game.Dialogue("Ann").respond("undo", first))
        self.assertNotIn("fire pit", game.WORLD.of("Ann")["things"])
        self.assertIsNone(game.forest("Ann")["last"]["undoable"])

    def test_poll_reads_one_consistent_snapshot(self):
        mark = game.forest("Ann")["mark"]
        world = game.WORLD
        with patch.object(world, "campsites", wraps=world.campsites) as places, patch.object(
            world, "current", wraps=world.current
        ) as turns:
            self.assertTrue(game.forest(mark=mark, since=1, find="Bo")["you"])
            places.assert_not_called()
            turns.assert_called_once()
            game.name_campsite("Bo", "Birch")
            renamed = game.forest(mark=mark, find="Bo")
            self.assertEqual(next(c["title"] for c in renamed["campsites"] if c["ref"] == "Bo"), "Birch")

    def test_shared_place_aliases_and_regrowth(self):
        # A path nobody has taken makes its campsite at once.
        first = game.enter("  Fir ")
        self.assertIs(first["created"], True)
        self.assertNotIn("key", first)
        ref = game.at(first["mark"])
        again = game.enter("fir")
        self.assertEqual((again["mark"], again["created"]), (first["mark"], False))
        self.assertEqual(len(game.WORLD.campsites()), 4)
        game.name_campsite(ref, "Needles")
        game.WORLD = World(game.WORLD.root)
        self.assertEqual(game.enter("Fir")["title"], "Needles")
        self.assertEqual(game.enter("Needles")["mark"], first["mark"])
        self.neglect("Ann")
        regrown = game.enter("Fir")
        self.assertIsNone(game.WORLD.over())
        self.assertIs(regrown["created"], True)
        self.assertNotEqual(regrown["mark"], first["mark"])
        self.assertFalse(game.at(first["mark"]))

    def test_trial_needs_a_boolean_and_a_blocked_cast_keeps_the_lesson(self):
        visit = lambda move, **body: game.Dialogue("Ann").respond(move, body)
        for words, trial in [("dewbell", False), ("dewdrop", "false")]:
            review = visit("say", text=f"{words} means add kindling, then spark, then add log")
            saved = visit("confirm", **review, try_now=trial)
            self.assertTrue(saved["learned"])
            self.assertNotIn("issue", saved)
        self.bare("Ann")
        review = visit("say", text="ashfall means add kindling, then spark, then add log and add log")
        trial = visit("confirm", **review, try_now=True)
        receipt = game.forest("Ann", issue=trial["issue"])["receipt"]
        self.assertEqual(receipt["status"], "refused")
        self.assertIn("I learned “ashfall”.", receipt["line"])
        self.assertIn("no dry wood", receipt["line"])
        self.assertNotIn("changed", receipt)
        self.assertIn("reading", self.at("Bo").preview("ashfall"))

    def test_two_visits_share_work_but_never_a_pending_lesson(self):
        visit = lambda move, **body: game.Dialogue("Ann").respond(move, body)
        q = visit("say", text="early bird")["question"]
        review = visit("teach", text="put out the fire", question=q)
        self.assertNotIn("question", visit("listen"))
        self.assertNotIn("definition", visit("listen"))
        self.assertTrue(game.Dialogue("Cy").respond("teach", {"question": q})["stale"])
        other = visit("say", text="add kindling, then spark, then add log")
        confirm = visit("confirm", **review)
        self.assertTrue(confirm["learned"])
        here = game.WORLD.of("Ann")
        self.assertEqual((here["things"], fire(here)), (["fire pit"], "cold"))
        self.assertTrue(visit("undo", **other)["stale"])
        seen = game.forest("Ann", issue=other["issue"])
        self.assertEqual(seen["last"]["id"], confirm["issue"])
        self.assertEqual(seen["receipt"]["id"], other["issue"])
        self.assertNotEqual(seen["last"]["line"], seen["receipt"]["line"])
        self.assertTrue(seen["receipt"]["line"].startswith("I added kindling."), seen["receipt"]["line"])
        self.assertNotIn("spell", seen["receipt"])
        result = game.forest("Ann", issue=confirm["issue"])["receipt"]
        self.assertEqual(result["spell"], "early bird")
        self.assertTrue(result["learned"])
        self.assertIn("I put out the fire.", result["line"])
        self.assertIsNone(game.look("Bo", issue=other["issue"])["receipt"])
        self.assertNotIn("issue", visit("confirm", **review))
        self.assertEqual(len(game.book("Ann")["pages"]), 2)
        self.assertFalse((game.WORLD.root / "keys.json").exists())

    def test_undo_leaves_the_lesson_available_for_variations(self):
        self.by_firelight()
        visit = lambda move, **body: game.Dialogue("Ann").respond(move, body)
        question = visit("say", text="please turn teal, then evening star")["question"]
        review = visit("teach", text="turn gold", question=question)
        turn = visit("confirm", **review)
        standing = game.SPARK.known()
        self.undo("Ann", turn)
        here = game.WORLD.of("Ann")
        self.assertEqual((here["things"], "aurora" in here, "lichen" in here), (["fire pit"], False, False))
        self.assertEqual(game.SPARK.known(), standing)
        self.assertFalse(game.book("Ann")["pages"])
        legacy = dict(question, correction=turn["issue"])
        self.assertTrue(visit("teach", question=legacy, text="turn copper")["stale"])
        self.assertTrue(visit("confirm", question=legacy, definition="turn copper")["stale"])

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
        first = self.at("Bo").teach("add kindling, then spark, then add log")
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
        review = visit("teach", question=question, text="add kindling, then spark, then add log")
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
        review = talk.teach("add kindling, then spark, then add log, then put out the fire")
        talk.confirm(review["proposal"], try_now=False)
        preview = game.Dialogue("Bo", agent=True).respond("preview", {"text":"evening rest"})
        self.assertEqual(preview["steps"], [{"tool":"add", "thing":"kindling"}, {"tool":"spark", "thing":"fire"},
                                            {"tool":"add", "thing":"log"}, {"tool":"douse", "thing":"fire"}])
        self.assertTrue(preview["reading"])
        self.assertIsNone(game.last("Bo"))

    def test_saving_a_lesson_without_trying_it_leaves_the_campsite_alone(self):
        game.name_campsite("Ann", "Pine Hollow")
        before = game.WORLD.campsites()
        words = "start a fire"
        question = game.Dialogue("Ann").respond("say", {"text": words})["question"]
        review = game.Dialogue("Ann").respond("teach", dict(question=question, text="add kindling, then spark, then add log"))
        self.assertTrue(review["reply"].endswith("Shall I remember it for the whole forest and try it here?"))
        self.assertNotIn("warning", review)
        self.assertFalse(chronicle.lessons(game.WORLD))
        self.assertFalse(game.WORLD.issues)
        saved = game.Dialogue("Ann").respond("confirm", dict(review, source="save"))
        self.assertTrue(saved["learned"])
        self.assertNotIn("issue", saved)
        self.assertFalse(game.WORLD.issues)
        self.assertEqual(game.WORLD.campsites(), before)
        self.assertEqual(self.at("Ann").preview(words)["reply"], "“start a fire” means add kindling, then spark, then add log. I learned those words at Pine Hollow.")

    def test_a_preview_changes_nothing_anywhere(self):
        ann = self.at("Ann")
        meaning = "add kindling, then spark, then add log, then add log, then turn silver, then turn teal"
        ann.invent("emberveil")
        review = ann.teach(meaning)
        self.assertTrue(ann.confirm(review["proposal"], try_now=False)["learned"])
        for title in ("Glen", "Reed", "Fern", "Willow"):
            game.enter(title)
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
        # Making fire burned one fallen log, and feeding it another.
        self.assertEqual(logs(game.WORLD.of("Willow")), 1)

    def test_steps_named_in_one_line_are_reviewed_like_a_definition(self):
        ann = self.at("Ann")
        before = self.seen("Ann")
        review = ann.say("add kindling, then spark, then add log, then add log. Let's call that hearthen")
        self.assertTrue(review.get("confirm"), review)
        self.assertEqual(review["definition"], "add kindling, then spark, then add log, then add log")
        self.assertTrue(review["reply"].startswith("“hearthen” means add kindling, then spark, then add log, then add log."), review["reply"])
        self.assertEqual(self.seen("Ann"), before)
        self.assertTrue(ann.confirm(review["proposal"])["learned"])
        self.assertIn("hearthen", game.forest("Ann")["phrases"])
        self.assertEqual((game.WORLD.of("Ann")["things"], logs(game.WORLD.of("Ann"))), (["fire pit"], 1))

    def test_a_name_closes_the_steps_before_it(self):
        # Naming the steps as proposed, or only the last of them, ends the offer.
        for player, name, correction in (("Ann", "hearthen", None), ("Bo", "snugwick", "add kindling, then spark, then add log, then add log")):
            with self.subTest(correction=correction):
                talk = self.at(player)
                for step in ("add kindling, then spark, then add log", "add log", "add log"):
                    talk.say(step)
                review = talk.say(f"Let's call that {name}")
                if correction:
                    review = talk.teach(correction)
                self.assertTrue(talk.confirm(review["proposal"], try_now=False)["learned"])
                self.assertIsNone(game.forest(player)["sequence"])
                for step in ("turn silver", "turn teal"):
                    talk.say(step)
                self.assertEqual(game.forest(player)["sequence"], "turn silver, then turn teal")

    def test_confirmation_rechecks_the_other_clauses(self):
        self.by_firelight()
        self.at("Ann").say("quiet evening")
        self.at("Ann").teach("turn copper")
        self.confirm("Ann")
        self.at("Bo").say("quiet evening, then flowers bloom")
        review = self.at("Bo").teach("add log")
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
        self.assertEqual((bo.get("lichen"), logs(bo)), ("teal", 2))
        self.assertEqual(game.chronicle.lessons(game.WORLD)[-1]["woven_from"], [])
        self.assertIn("I learned “flowers bloom”", game.last("Bo")["line"])
        self.assertFalse(game.forest("Bo")["last"]["composed"])
        self.at("Cy").say("flowers bloom")
        self.assertNotIn("lichen", game.WORLD.of("Cy"))

    def test_undo_keeps_every_lesson_in_a_compound_request(self):
        self.by_firelight()
        self.at("Ann").say("evening bells")
        self.at("Ann").teach("turn teal")
        self.confirm("Ann")
        self.at("Bo").say("evening bells, then autumn garden")
        self.at("Bo").teach("turn gold")
        learned = self.confirm("Bo")
        self.assertNotIn("taught_by", learned)
        self.assertIn("evening bells", game.forest("Ann", since=0)["echoes"][0][1])
        before = game.SPARK.known()
        self.undo("Bo", learned)
        self.assertFalse({"aurora", "lichen"} & set(game.WORLD.of("Bo")))
        self.assertEqual(game.SPARK.known(), before)
        combined = self.at("Cy").say("evening bells, then autumn garden")
        cy = game.WORLD.of("Cy")
        self.assertEqual(cy.get("lichen"), "gold")
        standing = game.SPARK.known()
        self.undo("Cy", combined)
        self.assertEqual(game.SPARK.known(), standing)

    def test_map_requires_exact_names_and_keeps_discoveries_local(self):
        game.name_campsite("Ann", "Mosslight")
        game.name_campsite("Bo", "Étoile du Soir")
        self.assertFalse(game.forest("")["campsites"])
        self.assertEqual([c["ref"] for c in game.forest("Ann")["campsites"]], ["Ann"])
        for query in ("birch campsite", "Étoile", "meadow", ""):
            unseen = game.forest("", find=query)
            self.assertIsNone(unseen["match"])
            self.assertFalse(unseen["campsites"])
        found = game.forest("", find="  e\u0301toile  DU soir ")
        place, = found["campsites"]
        self.assertEqual(found["match"], place["name"])
        self.assertEqual(place["title"], "Étoile du Soir")
        trail = [place["mark"]]
        self.assertEqual(len(game.forest("Ann", known=trail)["campsites"]), 2)
        self.assertEqual(len(game.forest("Ann")["campsites"]), 1)
        self.assertFalse(game.WORLD.issues)
        game.name_campsite("Bo", "Evening Star")
        self.assertNotIn("title", game.name_campsite("Cy", "Étoile du Soir"))
        self.assertEqual(game.forest("", known=trail)["campsites"][0]["title"], "Evening Star")
        self.assertEqual(game.forest("", find="Étoile du Soir")["campsites"][0]["ref"], "Bo")

    def test_map_does_not_reveal_a_new_forest_or_the_end_of_an_unknown_place(self):
        game.name_campsite("Ann", "Mosslight")
        known = [game.forest("", find="Mosslight")["campsites"][0]["mark"]]
        self.at("Ann").say("add kindling, then spark, then add log")
        self.assertEqual(game.forest("Bo")["fires"], 1)
        self.assertNotIn("news", game.forest("Bo"))
        self.assertTrue(game.forest("", known=known)["campsites"][0]["lit"])
        self.neglect("Bo")
        self.assertFalse(game.forest("", find="Mosslight")["campsites"])
        self.assertEqual(len(game.forest("", known=known)["campsites"]), 1)
        game.enter("Ann")
        game.name_campsite("Ann", "Mosslight")
        self.assertFalse(game.forest("", known=known)["campsites"])

    def fade(self, name):
        """Let the ten minutes pass that fireflies stay over a fire put out."""
        here = game.WORLD.of(name)
        for moment in {"kindled", "fed", "out"} & here.keys(): here[moment] -= game.FIREFLY_SECONDS
        game.WORLD.keep(here)

    def test_a_light_leads_where_its_name_would_and_makes_nothing(self):
        from stewardship import snapshot
        game.name_campsite("Ann", "Mosslight")
        self.at("Ann").say("add kindling, then spark")
        seen = game.forest("")
        token, = filter(None, seen["lights"])
        self.assertTrue(seen["glades"][seen["lights"].index(token)])
        saved = snapshot(game.WORLD.root), game.WORLD.campsites(), len(game.WORLD.issues)
        arrived = game.follow(token)
        self.assertEqual(arrived, {"title": "Mosslight", "mark": game.forest("Ann")["mark"],
                                   "campsite": game.WORLD.of("Ann")["name"], "created": False})
        self.assertEqual(arrived, game.enter("Mosslight"))
        self.assertEqual(arrived, game.follow(token, "Fern"))
        self.assertEqual(saved, (snapshot(game.WORLD.root), game.WORLD.campsites(), len(game.WORLD.issues)))
        # The one who followed is where the one who knew the name is, and can tend the fire or put it out.
        self.assertEqual(game.at(arrived["mark"]), "Ann")
        follower = game.Dialogue(game.at(arrived["mark"]))
        self.assertEqual(follower.say("add log")["reply"], "Watch.")
        self.assertEqual(fire(game.WORLD.of("Ann")), "kindling")
        self.assertTrue(game.WORLD.of("Ann").get("fed"))
        self.assertEqual(follower.say("put out the fire")["reply"], "Watch.")
        self.assertEqual(fire(game.WORLD.of("Ann")), "cold")
        # The fireflies over it lead there too, until they have gone. Its name always does.
        self.assertEqual(game.forest("")["lights"], seen["lights"])
        self.assertEqual(game.follow(token), arrived)
        self.fade("Ann")
        self.assertEqual(game.forest("")["lights"], [None] * 3)
        self.assertEqual(game.follow(token), {"reply": game.GONE})
        self.assertEqual(game.enter("Mosslight"), arrived)
        self.assertEqual(len(game.WORLD.campsites()), 3)

    def test_a_light_tells_nothing_but_the_way(self):
        game.name_campsite("Ann", "Mosslight")
        ann = self.at("Ann")
        dark = game.forest("")
        self.assertEqual(dark["lights"], [None] * 3)
        # Kindling laid and waiting for a spark shows nothing from above.
        ann.say("add kindling")
        self.assertEqual(game.forest("")["lights"], [None] * 3)
        self.assertFalse(any(game.forest("")["glades"]))
        ann.say("spark")
        self.by_firelight()
        ann.invent("evening lace"); ann.teach("turn teal"); self.confirm("Ann")
        ann.say("evening lace")
        mark = game.forest("Ann")["mark"]
        for viewer in ("", "Bo"):
            seen = game.forest(viewer)
            self.assertEqual(len(seen["lights"]), len(seen["glades"]))
            self.assertEqual([bool(t) for t in seen["lights"]], seen["glades"])
            token = seen["lights"][[c["ref"] for c in game.WORLD.campsites()].index("Ann")]
            told = json.dumps(seen)
            for hidden in ("Mosslight", mark, "evening lace"):
                self.assertNotIn(hidden, told)
            self.assertNotIn("Ann", [c["ref"] for c in seen["campsites"]])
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
        self.at("Ann").say("add kindling")
        self.assertEqual(shown(), (None, None), "kindling waiting for a spark is no fire")
        now = game.time.time()
        def left(seconds):
            ann = game.WORLD.of("Ann")
            ann.pop("laid", None)
            ann.update(fed=now - seconds, live=True)
            game.WORLD.keep(ann)
        with patch.object(game.time, "time", return_value=now):
            for seconds, stage, near in ((60, "blazing", None), (1900, "burning", None), (2700, "embers", 0), (3150, "embers", .5),
                                         (3172, "embers", .5), (3420, "embers", .8), (3599, "embers", 1)):
                left(seconds)
                self.assertEqual(shown(), (stage, near), seconds)
            left(3150)
            self.at("Ann").say("put out the fire")
            self.assertEqual(shown(), (None, None), "a fire put out burns no longer")
            self.assertTrue(game.forest("")["doused"][index])

    def test_a_light_that_has_gone_leads_nowhere_and_never_makes_a_campsite(self):
        game.name_campsite("Ann", "Mosslight")
        ann = self.at("Ann")
        ann.say("add kindling, then spark")
        token, = filter(None, game.forest("")["lights"])
        def nowhere(light, visitor=None):
            places = game.WORLD.campsites()
            self.assertEqual(game.follow(light, visitor), {"reply": game.GONE})
            self.assertEqual(game.WORLD.campsites(), places)
        for light in (None, "", 7, [token], {"light": token}, token[:-1], token + "0", "Mosslight", game.forest("Ann")["mark"]):
            nowhere(light)
        self.assertIn("mark", game.follow(token))
        self.assertNotIn("mark", game.follow(token, "the spirit"))
        # Put out between seeing the light and choosing it: fireflies stay over it a while, and then nothing does.
        ann.say("put out the fire")
        seen = game.forest("")
        self.assertEqual([bool(t) for t in seen["lights"]], seen["doused"])
        self.assertFalse(any(seen["glades"]))
        self.assertEqual(game.follow(token)["title"], "Mosslight")
        self.fade("Ann")
        nowhere(token)
        # Kindling that burned away with no log on it.
        ann.say("add kindling, then spark")
        self.assertEqual(game.follow(token)["title"], "Mosslight")
        here = game.WORLD.of("Ann"); here["kindled"] -= 301; game.WORLD.keep(here)
        self.assertEqual(game.forest("")["lights"], [None] * 3)
        nowhere(token)
        # A forest lost to fire has no lights. The one grown after it gives each fire another.
        self.neglect("Bo")
        over = game.forest("")
        self.assertEqual(over["lights"], [None] * 3)
        self.assertEqual(game.follow(token), {"reply": over["over"]["line"]})
        self.assertTrue(game.WORLD.over())
        game.enter("Mosslight")
        self.assertEqual(len(game.WORLD.campsites()), 1)
        nowhere(token)
        self.at("Mosslight").say("add kindling, then spark")
        again, = filter(None, game.forest("")["lights"])
        self.assertNotEqual(again, token)
        nowhere(token)
        self.assertEqual(game.follow(again)["title"], "Mosslight")
        self.assertEqual(len(game.WORLD.campsites()), 1)

    def test_fires_on_one_spot_are_followed_apart_by_many_at_once(self):
        for name in ("Dee", "Eve"):
            self.assertTrue(game.enter(name, [40, -30])["created"])
            self.at(name).say("add kindling, then spark")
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
            "conditions": game.FIRE_TEXT["blazing"],
        })
        self.assertIsNone(visit["memory"])
        self.assertIsNone(game.forest("Ann", find="Bo")["arrival_memory"])
        ask = {"text": "What words did they use?", "observed": visit["last"]["id"]}
        answer = game.Dialogue("Bo").respond("say", ask)
        self.assertEqual(answer, {"reply": "Someone turned my lichen teal. They said “moonbeam”.", "about": "moonbeam",
                                  "arrival": visit["arrival_memory"]["trace"], "sprig": learned["sprig"]})
        self.assertEqual(game.Dialogue("Bo").respond("say", {**ask, "text": "What words did they use to turn teal?"}), answer)
        self.assertNotIn("about", game.Dialogue("Ann").respond("say", ask))
        self.undo("Bo", use)
        self.assertIsNone(game.forest("Bo")["arrival_memory"])
        self.assertNotIn("moonbeam", game.Dialogue("Bo").respond("say", ask)["reply"])
        bo.say("moonbeam, then add log")
        bo.say("moonbeam")  # The direct attempt changed nothing.
        self.assertIsNone(game.forest("Bo")["arrival_memory"])

    def test_return_names_a_surviving_weaving_and_respects_undo(self):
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
        self.undo("Ann", cast)
        self.assertNotIn("silverwing", game.Dialogue("Ann").respond("say", ask)["reply"])
        self.assertEqual(game.forest("Ann", after=first)["arrival_memory"], before)
        self.assertIn("Nothing has changed", ann.say("What changed here?", after=first)["reply"])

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
        ann.invent("gold garden")
        ann.teach("add log, then turn gold")
        self.confirm("Ann")
        self.assertEqual(game.forest("Ann")["arrival_memory"]["change"], "Someone fed the fire here.")
        ann.say("add log")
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

    def test_arrival_needs_a_live_hearth_and_the_words_that_tended_it(self):
        ann = self.at("Ann")
        ann.say("add kindling, then spark, then add log")
        ann.say("add log")
        self.woodfall("Ann")
        self.assertIsNone(game.forest("Ann")["arrival_memory"])
        ann.invent("keep the gold")
        ann.teach("add log")
        self.confirm("Ann")
        fed = game.WORLD.of("Ann")["fed"]
        with patch("time.time", return_value=fed + EMBERS_SECONDS):
            self.assertEqual(game.forest("Ann")["arrival_memory"]["change"], "Someone fed the fire here.")
            more = ann.say("add log")
            self.assertIsNone(game.forest("Ann")["arrival_memory"])
            self.undo("Ann", more)
            self.assertEqual(game.forest("Ann")["arrival_memory"]["words"], "keep the gold")
            ann.say("put out the fire")
            self.assertIsNone(game.forest("Ann")["arrival_memory"])
            self.assertEqual(game.forest("", find="Ann")["memory"]["words"], "keep the gold")
            ann.say("add kindling, then spark, then add log")
            self.assertTrue(game.lit(game.WORLD.of("Ann")))
            self.assertIsNone(game.forest("Ann")["arrival_memory"])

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
        game.name_campsite("Ann", "Ember Vale")
        for phrase, meaning in [("keep the gold", "add log"), ("evening lace", "turn teal")]:
            self.at("Ann").invent(phrase)
            self.at("Ann").teach(meaning)
            self.confirm("Ann")
        home = game.WORLD.of("Ann")
        before = (len(game.WORLD.issues), game.SPARK.known())
        place = game.forest("", find="Ember Vale")["campsites"][0]
        mark = place["mark"]
        self.assertIsNone(game.forest("", focus=mark)["memory"])
        self.assertIsNone(game.forest("", known=[mark])["memory"])
        # The other campsites were lit a moment earlier. Stay inside the first fire's hour, or the forest is gone.
        first = min(c["fed"] for c in game.WORLD.campsites() if c.get("live"))
        for elapsed in (1, EMBERS_SECONDS, COLD_SECONDS - 1 - (home["fed"] - first)):
            with patch("time.time", return_value=home["fed"] + elapsed):
                memory = game.forest("", known=[mark], focus=mark)["memory"]
                self.assertEqual(memory["words"], "keep the gold")
                self.assertEqual(game.forest("Ann")["arrival_memory"]["words"], "keep the gold")
                self.assertEqual(memory["mark"], mark)
                self.assertEqual(len(memory["sprig"]), 2)
        # Reading the forest plays no turn, however late it is.
        self.assertEqual(game.WORLD.of("Ann"), home)
        self.assertEqual((len(game.WORLD.issues), game.SPARK.known()), before)
        self.assertIsNone(game.last("Bo"))
        self.at("Ann").say("put out the fire")
        self.assertEqual(game.forest("", known=[mark], focus=mark)["memory"]["words"], "evening lace")
        game.name_campsite("Ann", "Elsewhere")
        self.assertEqual(game.forest("", find="Elsewhere")["memory"]["words"], "evening lace")

    def test_return_by_name_does_not_recommend_remote_spells(self):
        game.name_campsite("Cy", "Cinder Vale")
        for player in ("Ann", "Bo", "Cy"):
            self.at(player).say("add kindling, then spark, then add log")
        game.name_campsite("Ann", "Night Pines")
        for player, words, meaning in [("Ann", "wake the coals", "add log"),
                                       ("Bo", "welcome home", "wake the coals, then turn gold")]:
            self.at(player).invent(words)
            self.at(player).teach(meaning)
            self.assertTrue(self.confirm(player)["learned"])
        before = (len(game.WORLD.issues), game.SPARK.known(), self.at("Cy").about, game.WORLD.campsites())
        self.assertFalse(game.forest("", find="Cinder")["campsites"])
        visit = game.forest("", find="Cinder Vale")
        self.assertIsNone(visit["you"])
        self.assertIsNone(visit["memory"])  # Neither expression has been used here.
        self.assertNotIn("fire_words", visit["campsites"][0])
        for words in ("wake the coals", "welcome home"):
            self.assertNotIn(words, json.dumps(visit))
            self.assertNotIn(words, json.dumps(game.forest("Cy")))
        self.assertEqual(before, (len(game.WORLD.issues), game.SPARK.known(), self.at("Cy").about, game.WORLD.campsites()))

    def test_map_shows_the_same_partial_change_as_the_chronicle(self):
        self.by_firelight()
        self.at("Ann").invent("hearthside gathering")
        self.at("Ann").teach("add log, then turn gold")
        self.confirm("Ann")
        self.at("Bo").say("turn gold")
        self.at("Bo").say("hearthside gathering")
        memory = game.forest("Cy", find="Bo")["memory"]
        self.assertIn("gold", memory["meaning"])
        self.assertEqual(memory["change"], "Someone added a log.")
        self.assertEqual(memory["change"], game.book("Bo")["pages"][0]["line"])
        moments = game.book("Ann")["words"][0]["memory"]["moments"]
        self.assertIn("gold", moments[0]["change"])
        self.assertEqual(moments[-1]["change"], memory["change"])

    def test_spell_story_survives_regrowth_and_shows_partial_uses(self):
        self.by_firelight()
        words = "hearthside gathering"
        game.name_campsite("Ann", "Vale")
        ann = self.at("Ann")
        ann.invent(words)
        ann.teach("add log, then turn gold")
        self.assertTrue(ann.confirm(ann.question.version, try_now=False)["learned"])
        self.neglect("Bo")
        for name in ("Brook", "Dale", "Grove"):
            game.enter(name)
            if name != "Grove": self.at(name).say("turn gold")
            self.at(name).say(words)
        book = game.book("Grove")
        story = book["words"][0]
        self.assertEqual(story["origin"]["where"], "at Vale")
        self.assertEqual(story["origin"]["forest"], 1)
        scenes = story["memory"]["moments"]
        self.assertEqual([m["title"] for m in scenes], ["Brook", "Dale", "Grove"])
        self.assertTrue(all(m["meaning"] == story["origin"]["meaning"] for m in scenes))
        self.assertTrue(all(m["forest"] == 2 and m["taught"] == "at Vale" for m in scenes))
        self.assertEqual(scenes[1]["change"], "Someone added a log.")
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
        memory = game.book("Ann")["words"][0]["memory"]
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
        game.name_campsite("Bo", "Stillwater")
        self.at("Ann").invent("sunthread")
        self.at("Ann").teach("turn teal")
        self.confirm("Ann")
        def memory(): return game.forest("", find="Stillwater")["memory"]
        self.at("Bo").say("turn gold, then sunthread")
        self.assertIsNone(memory())
        self.at("Bo").say("sunthread")  # unchanged
        self.assertIsNone(memory())
        self.at("Bo").say("turn plum")
        use = self.at("Bo").say("sunthread")
        self.assertEqual(memory()["meaning"], "turn teal")
        self.undo("Bo", use)
        self.assertIsNone(memory())
        self.repair("Bo")
        self.at("Bo").teach("turn silver")
        self.assertIsNone(memory())
        revised = self.confirm("Bo")
        self.assertEqual(memory()["meaning"], "turn silver")
        self.undo("Bo", revised)
        self.assertIsNone(memory())

    def test_the_name_when_the_words_were_spoken(self):
        self.by_firelight()
        proposed = self.at("Ann").say("call this place Mosslight")
        self.assertEqual(proposed["naming"], "Mosslight")
        self.assertEqual(game.WORLD.of("Ann")["title"], "Ann")
        self.assertIsNone(self.at("Ann").question)
        self.assertEqual(game.name_campsite("Ann", proposed["naming"])["title"], "Mosslight")
        self.assertFalse(game.look("Bo")["neighbours"])
        self.assertEqual(game.look("Bo", "Mosslight")["neighbours"][0]["title"], "Mosslight")
        self.at("Ann").invent("hushglow")
        self.at("Ann").teach("turn copper")
        self.confirm("Ann")
        self.assertEqual(self.at("Bo").preview("hushglow")["origin"], "Mosslight")
        game.name_campsite("Ann", "New Moss")
        game.name_campsite("Bo", "Birchsong")
        self.at("Bo").say("hushglow")
        game.name_campsite("Bo", "Birdsong")
        self.at("Bo").say("turn green")
        self.at("Bo").say("hushglow")
        echoes = [line for _, line, *_ in game.forest("Ann", since=0)["echoes"]]
        self.assertIn("at Birchsong", echoes[0])
        self.assertIn("at Birdsong", echoes[1])
        book = game.book("Ann")
        self.assertEqual(book["title"], "New Moss")
        entry = next(e for e in book["words"] if e["words"] == "hushglow")
        self.assertIn("at Mosslight", entry["notes"][0])
        self.assertEqual(entry["memory"]["places"], 2)
        self.assertEqual([m["title"] for m in entry["memory"]["moments"]], ["Mosslight", "Birchsong", "Birdsong"])
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "copper")

    def test_ordinary_requests_leave_words_to_the_visitor(self):
        ann = self.at("Ann")
        result = ann.say("Add kindling, then spark, then add log, then add a log to the fire.")
        self.assertIn("issue", result)
        self.assertEqual(game.look("Ann")["sequence"], "add kindling, then spark, then add log, then add log")
        self.assertFalse(chronicle.lessons(game.WORLD))
        self.assertIsNone(ann.question)
        review = ann.respond("say", dict(text="Bloomwood.", observed=result["issue"]))
        self.assertTrue(review.get("confirm"), review)
        self.assertEqual(review["definition"], "add kindling, then spark, then add log, then add log")
        self.assertFalse(chronicle.lessons(game.WORLD))

    def test_everyday_clauses_are_reviewed_on_both_sides_of_a_lesson(self):
        self.by_firelight()
        lichen = lambda c: c.get("lichen")
        for name, request, plan, effect, after in (
            ("Ann", "Turn teal, then moonlichen", "turn teal, then turn silver", lichen, "silver"),
            ("Bo", "Mistbloom, then add a log to the fire", "turn silver, then add log", logs, 2),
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
        review = ann.respond("say", dict(text="Nightfall means add a log to the fire, then turn teal"))
        self.assertTrue(review.get("confirm"), review)
        self.assertIn("add log, then turn teal", review["reply"])
        edit = game.Dialogue("Ann").respond("teach", dict(review, text="just teal"))
        self.assertEqual(edit["definition"], "turn teal")
        review = game.Dialogue("Ann").respond("teach", dict(edit, text="add a log to the fire"))
        self.assertTrue(game.Dialogue("Ann").respond("confirm", dict(review, source="save"))["learned"])
        child = ann.respond("say", dict(text="Daybreak means add kindling, then spark, then add log, then nightfall"))
        self.assertTrue(child.get("confirm"), child)
        self.assertTrue(game.Dialogue("Ann").respond("confirm", dict(child, source="save"))["learned"])
        self.assertFalse(game.WORLD.issues)
        parent, descendant = chronicle.lessons(game.WORLD)
        self.assertEqual(descendant["woven_from"], [parent["revision"]])
        self.assertIn("issue", self.at("Bo").say("daybreak"))
        self.assertEqual(game.last("Bo")["spoken"], "daybreak")
        self.assertEqual((game.WORLD.of("Bo")["things"], logs(game.WORLD.of("Bo"))), (["fire pit"], 1))

    def test_courtesy_preserves_clarification(self):
        for request in ("add log beyond the hedge", "add log for the next visitors"):
            for prefix in ("", "Please ", "Please, ", "Could you ", "Could you, ", "Can you ", "Can you please "):
                reply = self.at("Ann").say(prefix + request)
                self.assertEqual(reply, {"reply": "I’m not sure how to do that. Can you say it another way?"})
                self.assertIsNone(self.at("Ann").question)
        self.assertFalse(game.WORLD.issues)

    def test_courtesy_comma_and_equivalent_action_lists(self):
        talk = self.at("Ann")
        self.assertIn("issue", talk.say("Please, add kindling, then spark, then add log."))
        self.assertEqual(game.WORLD.of("Ann")["things"], ["fire pit"])
        for link in (" and ", ", then ", ", "):
            talk = self.at("Bo")
            request = link.join(("add kindling, then spark, then add log", "add log", "moonlichen"))
            self.assertTrue(talk.say(request).get("ask"))
            review = talk.teach("turn silver")
            self.assertIn("add kindling, then spark, then add log, then add log, then turn silver", review["reply"])
            talk.cancel()
            self.assertIsNone(game.last("Bo"))
            unclear = link.join(("add kindling, then spark, then add log", "add log", "lead the way home"))
            self.assertEqual(set(talk.say(unclear)), {"reply"})
            self.assertIsNone(talk.question)
        self.assertEqual(set(talk.say("First, add kindling, then spark, then add log beyond the hedge, then add log.")), {"reply"})
        self.assertIsNone(talk.question)
        self.assertIsNone(game.last("Bo"))

    def test_clarification_neither_acts_nor_starts_a_lesson(self):
        for agent in (True, False):
            talk = game.Dialogue("Bo", agent=agent)
            for words in ("Add kindling, then add log, then lead the way home.",
                          "Add log beyond the hedge.",
                          "Add a log to the fire from the ridge, then add kindling, then spark, then add log."):
                reply = talk.respond("say", dict(text=words))
                self.assertEqual(set(reply), {"reply"}, reply)
                self.assertIsNone(talk.question)
                self.assertFalse(game.WORLD.issues)
            self.assertTrue(talk.say("silver dusk").get("ask"))
        self.assertIn("issue", self.at("Bo").say("Add kindling, then spark, then add log."))

    def test_ordinary_wording_keeps_the_entire_request_and_local_conditions(self):
        for name in ("Dale", "Eve", "Fay", "Glen"):
            game.enter(name)
        words = "Add kindling, then spark, then add log, then add a log to the fire."
        self.assertIn("issue", self.at("Ann").say(words))
        self.assertFalse(game.WORLD.over())
        self.assertEqual(logs(game.WORLD.of("Ann")), 1)
        self.assertIn("issue", self.at("Glen").say(words))
        self.assertEqual(game.last("Glen")["outcome"], "changed")
        self.assertIsNone(game.WORLD.over())
        self.assertFalse(chronicle.lessons(game.WORLD))

    def test_conversation_leaves_the_forest_alone_and_spells_take_priority(self):
        self.by_firelight()
        ann = self.at("Ann")
        for words in ("Hello!", "Are you lonely?", "Thank you", "How do we survive?", "What can you do?",
                      "Can you hear me", "I gather more wood, then add log to keep the hearth blazing.",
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

        questions = ("Can you start a fire?", "I'm cold. Can you start a fire?",
                     "Could you, please start a fire?", "Can you start a fire, please?")
        for text in questions:
            self.assertIn("add kindling", ask(text)["reply"])
        ann = self.at("Ann")
        review = ann.say("start a fire means add kindling, then spark, then add log")
        ann.confirm(review["proposal"], try_now=False)
        before = game.WORLD.campsites(), game.SPARK.known()
        self.assertEqual(set(ask("How do I start a fire?")), {"reply"})
        for text in questions:
            preview = ask(text)
            self.assertEqual(preview["words"], "start a fire")
            self.assertEqual(preview["origin"], "Ann")
            self.assertIn("add log", preview["reply"])
            self.assertIn("reading", preview)
            self.assertIn("hearth", preview)
        self.assertNotIn("issue", ask("Could you start a fire, then add log?"))
        self.assertFalse(game.WORLD.issues)
        self.assertEqual((game.WORLD.campsites(), game.SPARK.known()), before)
        cast = ask(preview["words"], reading=preview["reading"], hearth=preview["hearth"])
        self.assertIn("issue", cast)
        self.assertEqual(len(game.WORLD.issues), 1)
        self.assertEqual(game.last("Bo")["spoken"], "start a fire")
        self.assertEqual(logs(game.WORLD.of("Bo")), 2)
        self.assertNotIn("issue", ask(preview["words"], reading=preview["reading"], hearth=preview["hearth"]))
        self.assertIn("issue", self.at("Cy").say("start a fire"))

    def test_questions_lead_from_a_trace_to_a_private_lesson(self):
        def say(text, **context):
            return game.Dialogue("Ann").respond("say", dict(text=text, **context))

        self.assertIn("add kindling", say("Could you light a little fire for us?")["reply"])
        self.assertTrue(say("light a fire")["ask"])
        self.assertIn("dewbell means", say("how do I teach?")["reply"])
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

    def test_tracing_a_parent_after_undo_distinguishes_words_from_effects(self):
        self.by_firelight()
        ann = self.at("Ann")
        for words in ("mothlight means turn teal and turn gold",
                      "silverwing means mothlight and turn silver"):
            review = ann.respond("say", {"text": words})
            cast = ann.respond("confirm", dict(review, try_now=True))
        self.undo("Ann", cast)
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
        say("Ann", "add kindling")
        self.assertNotIn("confirm", say("Ann", "Wildrose"))
        self.assertNotIn("confirm", say("Ann", "hello"))
        review = say("Ann", "Let's call that hello.")
        self.assertEqual(review["definition"], "add kindling")
        self.assertFalse(game.SPARK.known())
        self.assertTrue(game.Dialogue("Ann").respond("confirm", review)["learned"])
        self.assertEqual(len(game.WORLD.issues), 1)
        hello = say("Bo", "Hello!")
        self.assertIn("fire pit", game.WORLD.of("Bo")["things"])
        why = game.Dialogue("Bo").respond("say", dict(text="Why did you do that?", about=hello["about"]))
        self.assertIn("add kindling", why["reply"])
        say("Bo", "spark")
        review = say("Bo", "Call that welcome home")
        self.assertEqual(review["definition"], "hello, then spark")
        self.assertTrue(game.Dialogue("Bo").respond("confirm", review)["learned"])
        self.assertEqual(len(game.WORLD.issues), 3)
        self.assertIn("welcome home", say("Ann", "What other spells use hello?")["reply"])
        say("Cy", "Welcome home!")
        self.assertEqual(game.last("Cy")["inside"][0]["form"], "hello at {P}")
        self.assertEqual(fire(game.WORLD.of("Cy")), "kindling")
        self.assertIn("Bo", say("Cy", "What happened the last time someone said hello?")["reply"])
        self.assertNotIn("issue", say("Ann", "Call that hello"))
        self.assertEqual(len(game.WORLD.issues), 4)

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
        change = ann.respond("say", {"text":"Dawn fog means add log"})
        self.assertTrue(change["confirm"])
        self.assertIn("This would also change “silver dawn”", change["reply"])
        self.assertEqual(change["definition"], "add log")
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
        self.taught("Ann", "moonglow means add kindling, then spark, then turn silver")
        self.assertIn("like “moonglow”, but teal?", self.taught("Ann", "moonglow teal"))
        for color in ("teal", "rust", "violet"):
            self.assertEqual(self.meaning("Bo", f"moonglow {color}"), ["kindling", "fire", color])
        self.assertEqual(self.meaning("Bo", "moonglow")[-1], "silver")
        entry = next(row for row in game.book("Ann")["words"] if row["words"] == "moonglow teal")
        self.assertEqual(entry["meaning"], "add kindling, then spark, then turn any color")
        self.assertEqual(game.read("moonglow elephant", "Bo", game.WORLD.of("Bo")), {"lost": "moonglow elephant"})
        self.taught("Bo", "sunset means moonglow gold, then add log")
        self.assertEqual(self.meaning("Cy", "sunset"), ["kindling", "fire", "gold", "log"])

    def test_a_new_meaning_reaches_every_spell_woven_from_it_and_the_book_says_who_changed_it(self):
        self.taught("Ann", "moonglow means turn silver", name="Blake")
        self.taught("Ann", "dusk means moonglow, then add log")
        self.taught("Ann", "night means dusk")
        self.taught("Ann", "hush means turn blue")
        asked = self.taught("Bo", "moonglow means turn copper", name="Skyler")
        self.assertIn("Now “moonglow” means turn silver. This would also change “dusk”, “night”.", asked)
        self.assertEqual(self.meaning("Cy", "night"), ["copper", "log"])
        self.assertEqual(self.meaning("Cy", "hush"), ["blue"])
        words = {row["words"]: row["changes"] for row in game.book("Ann")["words"]}
        self.assertEqual([(c["who"], c["was"], c["meaning"], c["through"], c["woven"]) for c in words["moonglow"]],
                         [("Skyler", "turn silver", "turn copper", None, ["dusk", "night"])])
        self.assertEqual([(c["who"], c["was"], c["meaning"], c["through"]) for c in words["night"]],
                         [("Skyler", "turn silver, then add log", "turn copper, then add log", "moonglow")])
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
        for lesson in ("dewbell means add kindling", "moonbeam means dewbell, then spark", "duskgarden means turn silver"):
            self.taught("Ann", lesson)
        review = game.Dialogue("Ann").respond("say", {"text": "duskgarden means dewbell, then turn gold"})
        self.assertTrue(review["confirm"])
        self.assertTrue(review["reply"].endswith(
            "The new meaning is woven from “dewbell”. "
            "Shall it mean add kindling, then turn gold instead, for the whole forest? I’ll try it here."), review["reply"])
        same = game.Dialogue("Ann").respond("say", {"text": "moonbeam means moonbeam"})
        self.assertFalse(same.get("confirm"), same["reply"])
        self.assertIn("what I do already", same["reply"])

    def test_only_taught_words_change_and_a_stale_yes_changes_nothing(self):
        self.taught("Ann", "hush means turn blue")
        for words in ("add log means turn blue", "turn gold means turn blue"):
            self.assertTrue(self.at("Ann").say(words)["name_needed"])
        late = game.Dialogue("Bo")
        review = late.respond("say", {"text": "hush means turn rust"})
        self.taught("Cy", "storm means hush, then add log")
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
        self.assertEqual(lost("add kindling and safe and warm"), "safe and warm")
        self.assertEqual(lost("safe and warm, then add log"), "safe and warm")
        # A real action on either side is still a step, so the name is not free.
        for words, new in (("add log and dance", "dance"), ("dance and add log", "dance")):
            self.assertEqual(lost(words), new)
            self.assertTrue(self.at("Bo").say(f"{words} means turn gold")["name_needed"])
        self.taught("Ann", "safe and warm means turn gold")
        self.taught("Ann", "you and me and the moon means safe and warm, then add log")
        self.assertEqual(self.meaning("Cy", "you and me and the moon"), ["gold", "log"])
        for words in ("safe and warm and add log", "add log and safe and warm", "safe and warm, then add log"):
            self.assertEqual(sorted(self.meaning("Cy", words)), ["gold", "log"])
        # A later lesson for one part leaves the whole name alone, and joined lessons are two steps.
        self.taught("Bo", "safe means turn blue")
        self.taught("Bo", "sound means turn rust")
        self.assertEqual(self.meaning("Cy", "safe and warm"), ["gold"])
        self.assertEqual(self.meaning("Cy", "safe and sound"), ["blue", "rust"])
        self.assertTrue(self.at("Cy").say("safe and sound means turn gold")["name_needed"])
        self.assertEqual(self.meaning("Cy", "add kindling and spark"), ["kindling", "fire"])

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
        ann.teach("add kindling, then spark")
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
        ash.teach("add kindling, then spark, then add log, then add log")
        self.confirm("Ash")
        before = game.book("Ash"), game.SPARK.known(), len(game.WORLD.issues)
        reply = ash.say("Do you remember first glow?")["reply"]
        self.assertIn("Back then at Willow in an earlier forest, the words meant add kindling, then spark.", reply)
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
        ann.invent("hearthside gathering")
        ann.teach("turn gold, then add log")
        self.confirm("Ann")
        for place in ("Bo", "Cy"):
            self.at(place).say("turn gold")
            self.at(place).say("hearthside gathering")
        for title in ("Fern", "Vale", "Reed", "Brook"):
            game.enter(title)
        # Brook and Ann are both pines. A more recent full cast happened at Fern.
        self.at("Fern").say("hearthside gathering")
        answer = self.at("Brook").say("Do you remember hearthside gathering?")["reply"]
        self.assertIn("At Ann, someone added a log. The lichen turned gold.", answer)
        self.assertIn("At Cy, someone added a log.", answer)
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

    def test_recall_uses_the_historical_effect_and_respects_undo(self):
        self.by_firelight()
        ann, bo = self.at("Ann"), self.at("Bo")
        draft = ann.respond("say", {"text":"River veil means turn teal"})
        ann.respond("confirm", dict(draft, source="save"))
        self.assertIn("no memory", bo.say("Do you remember river veil?")["reply"])
        first = bo.say("river veil")
        self.assertIn("The lichen turned teal", bo.say("What happened last time?")["reply"])
        self.undo("Bo", first)
        self.assertIn("taken back", bo.say("What happened last time?")["reply"])
        self.assertIn("no memory", bo.say("Do you remember river veil?")["reply"])
        bo.say("river veil")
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

    def test_naming_six_separate_turns_keeps_the_whole_routine_without_replay(self):
        ann = self.at("Ann")
        steps = ["add kindling, then spark, then add log", "add log", "turn gold", "turn silver", "turn teal", "turn plum"]
        for step in steps:
            ann.say(step)
        before = game.WORLD.of("Ann")
        self.assertEqual(logs(before), 1)
        draft = ", then ".join(steps)
        self.assertEqual(game.look("Ann")["sequence"], draft)
        review = ann.respond("say", dict(text="Call that emberveil", observed=6))
        self.assertEqual(review["definition"], draft)
        self.assertEqual(review["question"]["memory"], 6)
        self.assertFalse(game.SPARK.known())
        saved = game.Dialogue("Ann").respond("confirm", dict(review, source="input"))
        self.assertTrue(saved["learned"])
        self.assertNotIn("issue", saved)
        self.assertEqual(len(game.WORLD.issues), 6)
        self.assertEqual(game.WORLD.of("Ann"), before)
        self.at("Bo").say("emberveil")
        self.assertEqual(game.describe(game.last("Bo")["steps"]), draft)
        self.assertEqual(logs(game.WORLD.of("Bo")), 1)

    def test_recent_sequence_keeps_whole_clauses_within_the_limit(self):
        mine = game.WORLD.of("Ann")
        turn = dict(id=1, campsite=mine["name"], status="merged", outcome="changed", at=1,
                    steps=[dict(tool="tint", thing="silver")])
        words = ["a"*60, "b"*60, "c"*60, "d"*60]
        turns = [dict(turn, spoken=word) for word in words]
        self.assertEqual(game.recent_sequence(mine, turns), ", then ".join(words[1:]))
        full = dict(turn, performed=["turn silver", "a"*48])
        exact = ", then ".join(["turn silver", "a"*48, *words[-2:]])
        self.assertEqual(len(exact), 200)
        self.assertEqual(game.recent_sequence(mine, [full, *turns[-2:]]), exact)
        full["performed"][1] += "a"
        self.assertEqual(game.recent_sequence(mine, [full, *turns[-2:]]),
                         ", then ".join(["a"*49, *words[-2:]]))

    def test_recent_sequence_stops_at_interruptions_and_gaps(self):
        mine = game.WORLD.of("Ann")
        turn = dict(id=1, campsite=mine["name"], status="merged", outcome="changed", at=100,
                    steps=[dict(tool="tint", thing="silver")])
        latest = [dict(turn, at=220, spoken="mistfall"), dict(turn, at=339, spoken="nightfall")]
        for interruption in (dict(status="refused"), dict(status="undone"), dict(retired=True),
                             dict(outcome="unchanged"), dict(campsite="elsewhere"), dict(at=100),
                             dict(performed=[None])):
            with self.subTest(interruption=interruption):
                barrier = {**turn, "at":150, **interruption}
                self.assertEqual(game.recent_sequence(mine, [turn, barrier, *latest]), "mistfall, then nightfall")
                self.assertIsNone(game.recent_sequence(mine, [turn, barrier, latest[0]]))
        self.assertEqual(game.recent_sequence(mine, [dict(turn, at=101), *latest]),
                         "turn silver, then mistfall, then nightfall")

    def test_speaking_a_name_proposes_a_local_memory(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.say("turn silver")
        ann.say("turn teal")
        self.assertTrue(self.at("Bo").say("Moonlichen.")["ask"])
        for words in ("Thanks!", "What can you do?", "fire", "Call that fire"):
            self.assertEqual(set(ann.respond("say", {"text":words})), {"reply"})
        for words in ("Moonlichen.", "Call that moonlichen", "Let’s call it silver dusk",
                      "Remember that as moonlichen", "I'll name it moonlichen"):
            review = ann.respond("say", {"text":words})
            self.assertTrue(review.get("confirm"), review)
            self.assertEqual(review["definition"], "turn silver, then turn teal")
            self.assertEqual(review["question"]["memory"], 2)
            # The spirit offers its reading of recent steps as a guess the visitor can correct.
            self.assertIn("… for what we just did: “turn silver, then turn teal”? "
                          "Shall I remember it for the whole forest?", review["reply"])
        corrected = ann.teach("turn teal")
        self.assertTrue(corrected["reply"].endswith("… So that means “turn teal”. "
                                                    "Shall I remember it for the whole forest?"), corrected["reply"])
        review = ann.respond("say", {"text":"Moonlichen."})
        self.assertFalse(game.SPARK.known())
        saved = game.Dialogue("Ann").respond("confirm", dict(review, source="save"))
        self.assertTrue(saved.get("learned"), saved)
        self.assertEqual(len(game.WORLD.issues), 2)
        self.assertIn("issue", self.at("Bo").say("Moonlichen."))
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "teal")
        self.assertNotIn("issue", ann.say("Call that Moonlichen"))
        self.assertEqual(len(game.WORLD.issues), 3)

    def test_correct_or_decline_a_memory(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.say("turn silver, then turn teal")
        first = ann.respond("say", {"text":"moonlichen"})
        ann.cancel()
        self.assertFalse(game.SPARK.known())
        revised = game.Dialogue("Ann").respond("teach", dict(first, text="Just teal."))
        self.assertEqual(revised["definition"], "turn teal")
        self.assertNotEqual(revised["proposal"], first["proposal"])
        self.assertTrue(game.Dialogue("Ann").respond("confirm", dict(revised, source="save"))["learned"])
        self.at("Bo").say("moonlichen")
        # Only the corrected step: teal, never the silver before it.
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "teal")

    def test_interrupted_memory_needs_a_new_review_of_the_original_steps(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.say("turn silver, then turn teal")
        review = ann.respond("say", {"text":"moonlichen"})
        game.Dialogue("Ann").say("add log")
        self.assertNotIn("confirm", ann.respond("say", {"text":"moonlichen","observed":1}))
        again = game.Dialogue("Ann").respond("confirm", dict(review, source="save"))
        self.assertTrue(again["confirm"])
        self.assertNotEqual(again["proposal"], review["proposal"])
        self.assertEqual(again["question"], review["question"])
        self.assertEqual(again["definition"], review["definition"])
        self.assertIn("campsite changed", again["reply"])
        self.assertNotIn("log", again["reply"])
        self.assertEqual(game.Dialogue("Ann").respond("confirm", review), again)
        self.assertFalse(game.SPARK.known())
        self.assertTrue(game.Dialogue("Ann").respond("confirm", again)["learned"])
        self.assertEqual(len(game.WORLD.issues), 2)
        self.at("Bo").say("moonlichen")
        self.assertEqual(len(game.last("Bo")["steps"]), 2)
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "teal")

    def test_interrupted_memory_keeps_edits_and_rejects_unrelated_turns(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.say("turn silver, then turn teal")
        review = ann.respond("say", {"text":"moonlichen"})
        self.at("Bo").say("turn teal")
        for number in (None, True, 2, 999):
            other = dict(review, question=dict(review["question"], memory=number))
            self.assertTrue(game.Dialogue("Ann").respond("confirm", other)["stale"])
        game.Dialogue("Ann").say("add log")
        revised = game.Dialogue("Ann").respond("teach", dict(review, text="Just teal."))
        self.assertEqual(revised["definition"], "turn teal")
        game.Dialogue("Ann").say("turn gold")
        again = game.Dialogue("Ann").respond("confirm", revised)
        self.assertEqual(again["definition"], revised["definition"])
        self.assertNotEqual(again["proposal"], revised["proposal"])
        self.assertFalse(game.SPARK.known())
        self.assertTrue(game.Dialogue("Ann").respond("confirm", again)["learned"])
        self.assertEqual(len(game.WORLD.issues), 4)

    def test_live_dialogue_also_rechecks_the_demonstration_before_saving(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.say("turn silver")
        review = ann.say("call that moonlichen")
        game.Dialogue("Ann").say("turn teal")
        again = ann.confirm(review["proposal"])
        self.assertTrue(again["confirm"])
        self.assertEqual(again["definition"], "turn silver")
        self.assertFalse(game.SPARK.known())
        self.assertTrue(ann.confirm(again["proposal"])["learned"])
        self.assertEqual(len(game.WORLD.issues), 2)

    def test_third_evening_invites_a_name_without_replaying_the_routine(self):
        ann = self.at("Ann")
        start = game.WORLD.of("Ann")["since"]
        with patch("time.time", return_value=start) as clock:
            for evening in range(3):
                clock.return_value += 180
                self.woodfall("Ann")
                if evening == 1:
                    ann.say("add kindling, then spark, then add log, then add a log to the fire")
                else:
                    ann.say("add kindling, then spark, then add log")
                    ann.say("add log")
                last = game.look("Ann")["last"]
                self.assertEqual("We’ve done this before." in last["line"], evening == 2)
                self.assertNotIn("We’ve done", last["change"])
                if evening < 2:
                    ann.say("put out the fire")
            self.assertFalse(game.SPARK.known())
            self.assertIsNone(ann.question)
            before = game.WORLD.of("Ann"), len(game.WORLD.issues)
            review = ann.respond("say", dict(text="Emberkeep.", observed=last["id"]))
            self.assertEqual(review["definition"], "add kindling, then spark, then add log, then add log")
            self.assertTrue(review["confirm"])
            self.assertFalse(game.SPARK.known())
            saved = game.Dialogue("Ann").respond("confirm", dict(review, source="save"))
            self.assertTrue(saved["learned"])
            self.assertEqual((game.WORLD.of("Ann"), len(game.WORLD.issues)), before)

    def test_repetition_crosses_campsites_but_never_supplies_a_name(self):
        self.by_firelight()
        game.enter("Dale")
        for name in ("Ann", "Bo", "Cy", "Dale"):
            self.at(name).say("turn silver, then turn teal")
            line = game.last(name)["line"]
            self.assertEqual("We’ve done this before." in line, name == "Cy")
            self.assertNotIn("Ann", line)
            self.assertFalse(game.SPARK.known())

    def test_repetition_is_quiet_for_known_sequences_and_rapid_repeats(self):
        self.by_firelight()
        ann = self.at("Ann")
        ann.invent("moonlichen")
        ann.teach("turn silver, then turn teal")
        ann.confirm(ann.question.version, try_now=False)
        for name in ("Ann", "Bo", "Cy"):
            self.at(name).say("turn silver, then turn teal")
            self.assertNotIn("We’ve done", game.last(name)["line"])
        with patch("time.time", return_value=game.WORLD.of("Ann")["fed"]):
            ann.say("put out the fire")
            for _ in range(5):
                self.woodfall("Ann")
                ann.say("add kindling, then spark, then add log, then add log, then put out the fire")
                self.assertEqual(game.last("Ann")["outcome"], "changed")
                self.assertNotIn("We’ve done", game.last("Ann")["line"])

    def test_repetition_does_not_join_distant_steps_or_reach_through_regrowth(self):
        self.by_firelight()
        start = game.WORLD.of("Ann")["since"]
        with patch("time.time", return_value=start) as clock:
            for name in ("Ann", "Bo", "Cy"):
                talk = self.at(name)
                talk.say("turn silver")
                clock.return_value += 180
                talk.say("turn teal")
                self.assertNotIn("We’ve done", game.last(name)["line"])
            for name in ("Ann", "Bo"):
                self.at(name).say("turn gold, then add log")
            self.neglect("Cy")
            self.assertTrue(game.WORLD.over())
            game.enter("Dale")
            self.at("Dale").say("turn gold, then add log")
            self.assertNotIn("We’ve done", game.last("Dale")["line"])

    def test_repetition_ignores_undo_and_unchanged_steps(self):
        self.by_firelight()
        for name in ("Ann", "Bo", "Cy"):
            talk = self.at(name)
            talk.say("turn green, then turn teal")
            self.assertIsNone(game.look(name)["sequence"])
            self.assertNotIn("We’ve done", game.last(name)["line"])
            result = talk.say("turn gold, then add log")
            self.assertNotIn("We’ve done", game.last(name)["line"])
            if name == "Ann":
                self.undo(name, result)

    def test_name_recent_steps_without_replaying(self):
        def view():
            return agents.options(game.look("Ann"), None)
        self.assertFalse(view()["ideas"])
        self.assertIn("add kindling", agents.options(game.look("Ann"), {"actions":True})["ideas"].values())
        ann = self.at("Ann")
        ann.say("add kindling")
        self.assertIsNone(view()["sequence"])
        ann.say("spark")
        self.assertIsNone(game.look("Bo")["sequence"])
        self.assertEqual(view()["sequence"], "add kindling, then spark")
        move = agents.select({"remember":"turning leaves"}, view())
        review = game.Dialogue("Ann").respond("invent", move)
        self.assertTrue(review["confirm"], review)
        self.assertFalse(game.SPARK.known())
        saved = game.Dialogue("Ann").respond("confirm", dict(review, source="save"))
        self.assertTrue(saved["learned"], saved)
        self.assertEqual(len(game.WORLD.issues), 2)
        self.assertEqual(game.SPARK.known()[0]["ok"], 0)
        self.at("Bo").say("turning leaves")
        self.assertEqual(game.last("Bo")["outcome"], "changed")
        self.assertEqual(game.SPARK.known()[0]["ok"], 1)
        self.at("Bo").say("put out the fire")
        self.assertEqual(game.look("Bo")["sequence"], "turning leaves, then put out the fire")
        ann.say("add kindling, then spark, then add log")
        self.assertIsNone(view()["sequence"])
        self.assertNotIn("confirm", game.Dialogue("Ann").respond("invent", dict(move, text="rain basket")))

    def test_selected_parts_are_learned_and_reused_in_another_campsite(self):
        ann = self.at("Ann")
        question = ann.say("light a fire")
        self.assertTrue(question["ask"])
        view = agents.options(game.look("Ann"), question)
        numbers = {word:i for i,word in view["parts"].items()}
        # The first word anyone teaches: "light a fire" is kindling and a spark.
        lesson = agents.select({"teach":[numbers["add kindling"],numbers["spark"]]},view)
        self.assertTrue(ann.teach(lesson["text"])["confirm"])
        self.assertFalse(game.WORLD.issues)
        self.assertTrue(self.confirm("Ann")["learned"])
        other = agents.options(game.look("Bo"), None)
        self.assertNotIn("light a fire", other["ideas"].values())
        self.at("Bo").say("light a fire")
        self.assertTrue(game.last("Bo")["used"])
        # A spark costs nothing. Only a log burns the wood lying around.
        self.assertEqual((game.WORLD.of("Bo")["things"], logs(game.WORLD.of("Bo"))), (["fire pit"], 3))
        self.assertEqual(game.SPARK.known()[0]["ok"],2)
        self.assertIn("add log",game.look("Bo")["parts"])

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
        self.at("Ann").teach("add kindling, then spark, then add log")
        self.assertTrue(self.confirm("Ann")["learned"])
        before = game.SPARK.known()
        for view in (game.forest("Bo"), game.look("Bo"), game.book("Bo"), self.at("Bo").listen()):
            self.assertNotIn(words, json.dumps(view))
        self.assertIn(words, game.book("Ann")["sprigs"])
        preview = self.at("Bo").preview(words)
        self.assertEqual(before, game.SPARK.known())
        self.assertIsNone(game.last("Bo"))
        self.at("Bo").say(words, "book", preview["reading"])
        self.assertEqual((game.WORLD.of("Bo")["things"], logs(game.WORLD.of("Bo"))), (["fire pit"], 2))
        self.assertIn(words, game.book("Bo")["sprigs"])
        self.assertNotIn(words, game.look("Bo")["parts"])
        self.assertNotIn(words, game.look("Bo")["ideas"])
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
        child = next(e for e in game.book("Bo")["words"] if e["words"] == "silver dusk")
        self.assertEqual(child["sprig"][0], preview["sprig"][0])
        self.assertNotEqual(child["sprig"][1], preview["sprig"][1])
        self.assertIn("Woven from “moonlichen”, taught at Ann", " ".join(child["notes"]))
        self.assertEqual(child["origin"]["parents"], [dict(words="moonlichen", sprig=preview["sprig"])])
        use = self.at("Cy").say("silver dusk")
        self.assertEqual(game.WORLD.of("Cy")["lichen"], "silver")
        self.assertTrue(game.forest("Cy")["last"]["composed"])
        self.assertIn("silver dusk", game.book("Ann")["words"][0]["memory"]["woven"])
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
        self.undo("Cy", use)
        self.assertNotIn("Cy", visitor.say("where has silver dusk been used successfully?")["reply"])
        base = next(p for p in game.SPARK.known() if p["form"] == "moonlichen at {P}")
        self.assertEqual(base["wrong"], 0)
        self.assertNotIn("lichen", game.WORLD.of("Cy"))
        self.assertFalse(game.forest("Cy")["last"]["composed"])
        preview = self.at("Cy").preview("silver dusk")
        self.repair("Ann")
        self.at("Ann").teach("turn copper")
        self.confirm("Ann")
        reply = self.at("Cy").say("silver dusk", "book", preview["reading"])
        self.assertIn("turn copper", reply["reply"])
        self.assertNotIn("issue", reply)
        self.assertNotIn("lichen", game.WORLD.of("Cy"))
        self.at("Cy").say("silver dusk", "book", reply["reading"])
        self.assertEqual(game.WORLD.of("Cy")["lichen"], "copper")
        history = " ".join(next(e for e in game.book("Bo")["words"] if e["words"] == "silver dusk")["notes"])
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
        self.at("Ann").teach("add kindling, then spark, then add log")
        self.assertTrue(self.confirm("Ann")["learned"])
        self.assertTrue(visit("confirm", **review).get("name_needed"))
        self.assertTrue(visit("teach", question=question, text="turn copper").get("name_needed"))
        native = dict(question, words="add kindling", request="add kindling")
        self.assertTrue(visit("teach", question=native, text="turn copper").get("name_needed"))
        self.assertIsNone(game.last("Bo"))
        self.assertIn("add kindling, then spark, then add log", visit("preview", text="evening hush")["reply"])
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
        review = visit("teach", question=question, text="morning dew, then add log")
        for color in ("copper", "silver"):
            self.repair("Ann")
            self.at("Ann").teach("turn " + color)
            self.assertTrue(self.confirm("Ann")["learned"])

        revised = visit("confirm", **review)
        self.assertTrue(revised["confirm"])
        self.assertNotEqual(revised["proposal"], review["proposal"])
        self.assertIn("turn teal, then turn silver, then add log", revised["reply"])
        self.assertIsNone(game.last("Cy"))
        self.assertNotIn("morning garden", game.forest("Cy")["phrases"])
        self.assertTrue(visit("confirm", **revised)["learned"])
        self.assertEqual(game.WORLD.of("Cy")["lichen"], "silver")

    def test_unrelated_lesson_does_not_invalidate_confirmation(self):
        self.at("Bo").say("morning chorus")
        self.assertTrue(self.at("Bo").teach("add kindling, then spark, then add log")["confirm"])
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
                first = self.at("Ann").say("add kindling, then spark, then add log")["issue"]
                self.assertTrue(started.wait(5))
                second = self.at("Bo").say("add kindling, then spark, then add log")["issue"]
                third = self.at("Ann").say("put out the fire")["issue"]
            finally:
                release.set()
                game.PENDING.join()
        self.assertEqual(order, [first, second, third])
        self.assertEqual([i["status"] for i in game.WORLD.current()], ["merged"] * 3)
        self.assertEqual((fire(game.WORLD.of("Ann")), fire(game.WORLD.of("Bo"))), ("cold", "kindling"))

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
        self.assertFalse(game.book("Ann")["words"])
        self.confirm("Ann")
        self.assertNotIn("margin", game.book("Ann")["pages"][0])
        self.at("Bo").say(words)
        self.at("Bo").say(words)
        self.assertEqual(len(game.book("Bo")["pages"]), 1)
        self.assertEqual(game.book("Bo")["pages"][0]["margin"], "Taught at Ann")
        use = game.Dialogue("Moss").say(words)
        self.assertIn("borrowed the words at Bo", game.book("Ann")["words"][0]["notes"][-1])
        self.undo("Moss", use)
        self.assertFalse(game.book("Moss")["pages"])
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
        self.assertFalse(book["words"])
        self.assertFalse(book["pages"])
        entry = book["chapters"][0]["words"][0]
        self.assertEqual(entry["words"], words)
        self.assertIn("turn teal", entry["notes"][0])
        self.assertIn("turn gold", entry["notes"][1])
        self.assertIn("An agent", entry["notes"][1])
        self.assertEqual(entry["memory"]["places"], 3)
        self.assertEqual([m["title"] for m in entry["memory"]["moments"]], ["Ann", "Bo", "Moss"])
        self.assertEqual([m["meaning"] for m in entry["memory"]["moments"]],
                         ["turn teal", "turn teal", "turn gold"])
        self.assertEqual([m["change"] for m in entry["memory"]["moments"]],
                         ["The lichen turned teal.", "The lichen turned teal.",
                          # Moss's first cast was undone, so the sky answered the cast that stayed.
                          "The lichen turned gold. The sky answered “evening hush”, spoken at Ann, Bo and Moss."])
        self.assertTrue(entry["memory"]["moments"][-1]["agent"])
        self.at("Ann").say(words)
        self.assertEqual(game.WORLD.of("Ann")["lichen"], "gold")
        self.assertEqual(game.book("Ann")["pages"][0]["words"], words)
        self.assertEqual(game.book("Ann")["pages"][0]["margin"], "Taught at Moss · Forest 1")
        self.assertEqual(game.book("Ann")["chapters"], book["chapters"])
        memory = game.book("Ann")["words"][0]["memory"]
        self.assertEqual(memory["places"], 4)
        self.assertEqual([m["forest"] for m in memory["moments"]], [1, 1, 1, 2])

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
        self.at("Cy").say("add kindling, then spark, then add log")
        original = game.WORLD.of("Cy")
        with patch("time.time", return_value=original["fed"] + EMBERS_SECONDS + 10):
            self.at("Cy").say(routine)
            old = game.last("Cy")
            self.assertEqual(old["outcome"], "changed")
            self.assertEqual(fire(game.WORLD.of("Cy")), "embers")
            # Restore the fixture without recording a rejection of the longer routine.
            game.WORLD.keep(original)
            self.repair("Bo")
            self.at("Bo").teach("turn teal, then add log")
            self.assertTrue(self.confirm("Bo")["learned"])
            self.at("Cy").say(routine)
            here = game.WORLD.of("Cy")
            self.assertEqual((fire(here), logs(here)), ("blazing", 1))
            self.assertEqual(here["lichen"], "gold")
            new = game.last("Cy")
            self.assertEqual(old["phrase"]["revision"], new["phrase"]["revision"])
            self.assertNotEqual(old["inside"][0]["revision"], new["inside"][0]["revision"])
            self.assertEqual(old["inside"][0]["expression"], new["inside"][0]["expression"])
            self.assertEqual(game.chronicle.lessons(game.WORLD)[-1]["previous"], old["inside"][0]["revision"])
        notes = game.book("Moss")["words"][0]["notes"]
        self.assertEqual(sum("revision from Bo" in note and "add log" in note for note in notes), 1)
        self.neglect("Ann")
        self.assertTrue(game.WORLD.over())
        game.enter("Dee")
        self.at("Dee").say("add kindling, then spark, then add log")
        self.at("Dee").say(routine, "book")
        self.assertEqual(logs(game.WORLD.of("Dee")), 1)
        self.assertEqual(game.WORLD.of("Dee")["lichen"], "gold")

    def test_conditions_survive(self):
        for words in ("add log so long as the wind is calm", "add log inside a ring of stones",
                      "add log inside the tent only after clearing the brush"):
            with self.subTest(words=words):
                self.assertEqual(set(self.at("Ann").say(words)), {"reply"})
                self.assertIsNone(self.at("Ann").question)
                self.assertIsNone(game.last("Ann"))
        self.assertTrue(self.at("Ann").say("add kindling, then do something mysterious").get("ask"))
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
            same = self.at("Bo").say("fresh seat")
            self.assertEqual(game.last("Bo")["outcome"], "unchanged")
            self.assertEqual(game.WORLD.of("Bo"), before)
            self.assertEqual(game.book("Bo")["pages"], pages)
            self.assertFalse(game.forest("Ann", since=0)["echoes"])
            self.assertTrue(self.at("Bo").undo(same["issue"], same["undo"])["stale"])
            record.assert_not_called()

    def test_undo_never_counts_as_a_rejected_lesson(self):
        self.at("Bo").say("make camp")
        self.assertTrue(self.at("Bo").teach("add kindling, then spark, then add log")["confirm"])
        taught = self.confirm("Bo")
        self.at("Cy").say("make camp")
        before = game.SPARK.known()
        self.undo("Bo", taught)
        self.assertEqual(game.SPARK.known(), before)
        self.assertIn("issue", self.at("Ann").say("make camp"))
        self.assertEqual(game.WORLD.of("Bo")["things"], [])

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

    def test_undoing_the_cast_that_brought_the_sky_withdraws_it(self):
        self.by_firelight()
        game.enter("Dee")
        words = "dawn veil"
        self.at("Ann").say(words)
        self.at("Ann").teach("turn rust")
        self.confirm("Ann")
        self.at("Bo").say(words)
        third = self.at("Cy").say(words)
        self.assertEqual(game.forest("Cy")["skies"].count("rust"), 3)
        self.undo("Cy", third)
        self.assertEqual(set(game.forest("Cy")["skies"]), {None})
        self.assertFalse(any("aurora" in i for i in game.WORLD.current()))
        # The next third campsite brings it, over the places the words were really spoken.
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
        self.assertFalse([w for w in (*view["asks"], *view["ideas"]) if "aurora" in w])
        self.assertNotIn("light a fire", game.look("Bo")["ideas"])
        self.assertIn("add kindling", game.look("Bo")["ideas"])

    def test_shared_words(self):
        self.by_firelight()
        self.assertTrue(self.at("Ann").say("welcome spring")["ask"])
        self.assertTrue(self.at("Ann").teach("turn teal")["confirm"])
        self.confirm("Ann")
        self.assertNotIn("welcome spring", game.forest("Cy")["asks"])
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
        memory = game.book("Ann")["words"][0]["memory"]
        self.assertEqual(memory["places"], 3)
        self.assertEqual(memory["woven"], ["make it lovely"])
        self.assertEqual(memory["moments"][-1]["issue"], second)
        self.assertTrue(memory["moments"][-1]["nested"])
        self.assertEqual(memory["moments"][-1]["words"], "make it lovely")
        self.assertIn("gold", memory["moments"][-1]["change"])
        self.assertEqual(game.SPARK.known(), standing)
        self.undo("Bo", taught)
        self.assertEqual(game.book("Ann")["words"][0]["memory"]["places"], 2)
        self.assertEqual([n for n, *_ in game.forest("Ann", since=0)["echoes"]], [second])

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
        self.assertNotEqual(game.forest("Bo")["asks"][0], words)
        self.assertTrue(self.at("Bo").say(words)["ask"])
        review = self.at("Bo").teach("add kindling, then spark, then add log")
        self.assertTrue(review["confirm"])
        self.confirm("Bo")
        self.assertIsNone(game.WORLD.over())
        self.neglect("Bo")
        game.SPARK.load_grammar(game.WORLD.root / "grammar.json")
        game.enter("Cy")
        self.assertNotEqual(game.forest("Cy")["asks"][0], words)
        game.enter("Bo")
        before = game.SPARK.known()
        self.assertNotEqual(game.forest("Bo")["asks"][0], words)
        self.at("Bo").say("put out the fire")
        self.assertNotEqual(game.forest("Bo")["asks"][0], words)
        bo = self.at("Bo")
        previous = game.last("Bo")
        answer = bo.say("Do you remember start the evening?")["reply"]
        self.assertIn("add kindling, then spark, then add log", answer)
        self.assertIn("At Bo in an earlier forest", answer)
        self.assertNotIn("at Bo", bo.say("where has it worked?")["reply"])
        self.assertEqual(game.SPARK.known(), before)
        self.assertEqual(game.last("Bo"), previous)
        self.assertTrue(bo.say("start the evening means turn copper")["confirm"])
        self.assertEqual(game.SPARK.known(), before)
        self.assertIn("issue", bo.say(words))
        self.assertIsNone(game.WORLD.over())
        self.assertIn("sparked the fire", bo.say("What happened last time?")["reply"])
        self.assertEqual(game.SPARK.rows()[0].standing.uses_ok, 2)

    def test_only_live_fires_score(self):
        self.at("Ann").say("add kindling, then spark, then add log")
        with patch("time.time", return_value=game.WORLD.of("Ann")["fed"] + EMBERS_SECONDS):
            self.assertEqual(game.forest("Ann")["fires"], 1)
        self.at("Ann").say("put out the fire")
        self.assertEqual(game.forest("Ann")["fires"], 0)
        self.at("Ann").say("add kindling, then spark, then add log")
        self.assertEqual(game.forest("Ann")["fires"], 1)
        with patch("time.time", return_value=game.WORLD.of("Ann")["fed"] + COLD_SECONDS):
            self.assertEqual(game.forest("Ann")["fires"], 0)
            self.assertTrue(game.WORLD.over())

    def test_spirit_notices_the_place_without_proposing_a_spell(self):
        ann = self.at("Ann")
        self.assertIn("pines", ann.listen()["reply"])
        self.firelight("Ann")
        self.assertIn("fire", ann.listen()["reply"])
        name = game.WORLD.of("Ann")["name"]
        game.WORLD.keep({**game.WORLD.held[name], "northern": {"color": "teal", "until": time.time() + 60}})
        self.assertIn("sky", ann.listen()["reply"])
        game.WORLD.keep({**game.WORLD.held[name], "northern": {"color": "teal", "until": time.time() - 1}})
        self.assertNotIn("sky", ann.listen()["reply"])
        ann.say("put out the fire")
        self.assertIn("ashes", ann.listen()["reply"])

    def test_listening_interrupts_neither_a_lesson_nor_a_fire(self):
        self.assertEqual(self.at("Ann").listen()["cue"], "observe")
        self.at("Ann").say("add kindling, then spark, then add log")
        self.assertEqual(self.at("Ann").listen()["cue"], "observe")
        with patch("time.time", return_value=game.WORLD.of("Ann")["fed"] + EMBERS_SECONDS + 10):
            self.assertEqual(self.at("Ann").listen()["cue"], "observe")
        self.at("Ann").invent("keep the glow")
        self.assertNotIn("question", game.Dialogue("Ann").respond("listen", {}))
        check = self.at("Ann").teach("add log")
        self.assertTrue(check["confirm"])
        self.assertNotIn("proposal", game.Dialogue("Ann").respond("listen", {}))
        self.assertTrue(self.confirm("Ann")["learned"])
        self.woodfall("Ann")
        before = game.WORLD.of("Ann")
        count, standing = len(game.WORLD.issues), game.SPARK.known()
        with patch("time.time", return_value=before["fed"] + EMBERS_SECONDS + 10):
            for _ in range(3):
                idea = self.at("Ann").listen()
                self.assertNotIn("keep the glow", json.dumps(idea))
                self.assertEqual(idea["cue"], "observe")
        with patch("time.time", return_value=before["fed"] + COLD_SECONDS - 1):
            self.assertEqual(self.at("Ann").listen()["cue"], "observe")
        self.assertEqual(game.WORLD.of("Ann"), before)
        self.assertEqual(len(game.WORLD.issues), count)
        self.assertEqual(game.SPARK.known(), standing)
        with patch("time.time", return_value=before["fed"] + EMBERS_SECONDS + 10):
            self.at("Ann").say("keep the glow")
            self.assertEqual(logs(game.WORLD.of("Ann")), logs(before) - 1)
            self.assertEqual(game.last("Ann")["source"], "input")
        with patch("time.time", return_value=before["fed"] + 2 * (EMBERS_SECONDS + 10)):
            self.at("Ann").say("keep the glow")
            self.assertEqual(logs(game.WORLD.of("Ann")), logs(before) - 2)
        with patch("time.time", return_value=before["fed"] + 3 * (EMBERS_SECONDS + 10)):
            self.assertEqual(self.at("Ann").listen()["cue"], "observe")

    def test_taught_tending(self):
        for player in ("Ann", "Bo"):
            self.at(player).say("add kindling, then spark, then add log")
        self.bare("Bo")
        self.assertIn("add log", game.forest("Ann")["asks"])
        self.assertEqual(logs(game.WORLD.of("Ann")), 2)
        self.assertTrue(self.at("Ann").say("tend the fire")["ask"])
        self.assertTrue(self.at("Ann").teach("add log")["confirm"])
        self.assertTrue(self.confirm("Ann")["learned"])
        self.assertNotIn("tend the fire", game.forest("Bo")["phrases"])
        self.assertIn("no dry wood", self.at("Bo").preview("tend the fire")["reply"])
        self.assertNotIn("tend the fire", game.forest("Bo")["asks"])
        with patch("time.time", return_value=game.WORLD.of("Ann")["fed"] + EMBERS_SECONDS):
            self.assertNotEqual(game.forest("Ann")["asks"][0], "tend the fire")
        self.assertEqual(logs(game.WORLD.of("Ann")), 1)
        standing = game.SPARK.known()
        self.at("Bo").say("tend the fire")
        self.assertEqual(game.SPARK.known(), standing)
        self.assertFalse(game.forest("Ann", since=0)["echoes"])
        self.assertEqual(game.last("Bo")["status"], "refused")
        self.assertIn("no dry wood", game.last("Bo")["line"])
        with patch("time.time", return_value=game.WORLD.of("Ann")["fed"] + EMBERS_SECONDS):
            self.assertNotIn("fire_words", game.forest("Ann"))
        self.at("Cy").say("add kindling, then spark, then add log")
        self.at("Cy").say("tend the fire")
        self.assertIn("added a log", game.forest("Ann", since=0)["echoes"][0][1])
        self.woodfall("Bo")
        self.assertTrue(self.at("Ann").say("settle in for the night")["ask"])
        self.assertTrue(self.at("Ann").teach("tend the fire, turn gold and add log")["confirm"])
        self.assertTrue(self.confirm("Ann")["learned"])
        self.assertNotIn("settle in for the night", game.forest("Bo")["asks"])
        self.assertIn("issue", self.at("Bo").say("settle in for the night"))
        self.assertEqual(logs(game.WORLD.of("Bo")), 1)
        self.assertEqual(game.WORLD.of("Bo")["lichen"], "gold")
        self.assertIn("add log", self.at("Bo").say("what does tend the fire mean?")["reply"])
        self.at("Bo").say("put out the fire")
        settled = game.WORLD.of("Bo")
        self.assertNotIn("tend the fire", game.forest("Bo")["asks"])
        self.assertNotIn("settle in for the night", game.forest("Bo")["asks"])
        self.at("Bo").say("add another log")
        self.assertEqual(game.WORLD.of("Bo"), settled)
        relit = self.at("Bo").say("add kindling, then spark, then add log")
        self.assertEqual(fire(game.WORLD.of("Bo")), "kindling")
        self.undo("Bo", relit)
        self.assertEqual(game.WORLD.of("Bo"), settled)

    def test_terrain_words_cannot_break_a_portable_spell(self):
        for i in range(3, 13):
            game.enter("Hill " + chr(97+i))
        hill = self.at("Hill m")
        self.assertEqual(game.WORLD.of("Hill m")["name"], "little pine campsite")
        for actor, words, steps in ((hill, "hearthside gathering", "add kindling, then spark, then add log"),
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
        # The first step works. The second needs dry wood, and none is left.
        self.bare("Ann")
        ann.teach("turn plum, then add log")
        self.confirm("Ann")
        trail = ann.trace("emberseat")["provenance"]
        self.assertFalse(trail["uses"])
        attempt, = trail["attempts"]
        self.assertEqual((attempt["outcome"], attempt["blocked_step"]), ("refused", 2))
        self.assertIsNone(attempt["step_changes"])
        # The refused draft left the lichen as it was.
        self.assertEqual(game.WORLD.of("Ann")["lichen"], "gold")
        self.assertIn("step 2", ann.trace("emberseat", "last")["reply"])
        self.assertIn("I stopped at step 2", ann.say("Do you remember emberseat?")["reply"])

    def test_observations_follow_the_campsite_without_starting_a_lesson(self):
        ann = self.at("Ann")
        ann.say("add kindling, then spark, then add log")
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
        draft = self.at("Ann").teach("add kindling, then spark, then add log, then add log")
        self.assertNotIn("whatever you name", draft["reply"])
        self.assertIn("issue", self.confirm("Ann"))
        self.assertIn("make a cozy fire pit", game.forest("Ann")["phrases"])
        self.assertNotIn("make a cozy fire pit", game.forest("Ann")["asks"])
        self.assertNotIn("make a cozy fire pit", game.forest("Cy")["phrases"])
        self.assertNotIn("make a cozy castle", game.forest("Cy")["phrases"])
        self.assertIn("issue", self.at("Cy").say("make a cozy fire pit"))
        self.assertEqual((game.WORLD.of("Cy")["things"], logs(game.WORLD.of("Cy"))), (["fire pit"], 1))
        self.assertIn("add kindling, then spark, then add log", self.at("Cy").say("what does that mean?")["reply"])
        self.assertFalse(game.book("Bo")["words"])
        self.assertEqual(game.book("Cy")["words"][0]["words"], "make a cozy fire pit")
        self.assertIn("cozy fire pit", game.forest("Ann", since=0)["echoes"][0][1])
        self.assertTrue(self.at("Bo").say("make a cozy castle")["ask"])

    def test_whole_request_after_teaching(self):
        self.assertTrue(self.at("Ann").say("light a fire, then add a log to the fire")["ask"])
        self.assertTrue(self.at("Ann").teach("add kindling, then spark, then add log")["confirm"])
        self.assertIn("issue", self.confirm("Ann"))
        self.assertEqual((game.WORLD.of("Ann")["things"], logs(game.WORLD.of("Ann"))), (["fire pit"], 1))
        self.assertFalse(game.WORLD.over())

    def test_review_shows_nested_steps_and_their_revisions(self):
        self.by_firelight()
        visit = lambda move, **body: game.Dialogue("Bo").respond(move, body)
        self.at("Ann").say("morning glow")
        self.at("Ann").teach("turn plum, then turn copper")
        self.assertTrue(self.confirm("Ann")["learned"])
        visit("say", text="turn teal")
        question = visit("say", text="dappled glow")["question"]
        review = visit("teach", question=question, text="add kindling, then spark, then add log, then morning glow")
        self.assertIn("add kindling, then spark, then add log, then turn plum, then turn copper", review["reply"])
        before = game.WORLD.of("Bo")
        self.repair("Ann")
        self.at("Ann").teach("turn silver, then add log")
        self.assertTrue(self.confirm("Ann")["learned"])
        revised = visit("confirm", **review)
        self.assertTrue(revised["confirm"])
        self.assertNotEqual(revised["proposal"], review["proposal"])
        self.assertIn("add kindling, then spark, then add log, then turn silver, then add log", revised["reply"])
        self.assertNotIn("turn plum", revised["reply"])
        self.assertEqual(game.WORLD.of("Bo"), before)
        self.assertTrue(visit("confirm", **revised)["learned"])
        here = game.WORLD.of("Bo")
        # Kindling and a spark change nothing on a lit fire. Each log goes on.
        self.assertEqual((here["things"], here["lichen"], logs(here)), (["fire pit"], "silver", 1))
        self.assertIn("add kindling, then spark, then add log, then turn silver, then add log", self.at("Cy").preview("dappled glow")["reply"])

    def test_a_guess_without_firelight_leaves_no_lesson_waiting(self):
        talk = self.at("Ann")
        question = talk.respond("say", {"text": "blue veil"})["question"]
        reply = talk.respond("guess", {"question": question})
        self.assertEqual(reply, {"reply": game.FIRELIGHT, "flicker": "blue"})
        self.assertIsNone(talk.question)
        self.assertEqual(talk.confirm(None), {"reply": "That lesson is no longer waiting."})
        self.assertTrue(game.Dialogue("Ann").respond("teach", {"text": "turn blue"}).get("stale"))
        self.assertTrue(game.Dialogue("Ann").respond("confirm", {"definition": "turn blue"}).get("stale"))
        self.assertFalse(game.SPARK.known())
        self.assertFalse(game.WORLD.issues)

    def test_the_forest_shows_the_wood_lying_around(self):
        def wood():
            view = game.forest("Ann")
            return next(c for c in view["campsites"] if c["name"] == view["you"])["logs"]
        self.assertEqual(wood(), 3)
        self.at("Ann").say("add kindling, then spark, then add log")
        self.assertEqual(wood(), 2)
