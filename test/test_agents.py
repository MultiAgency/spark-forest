"""Model residents use the public move protocol."""
import json
import unittest
from unittest.mock import patch
import agents


class ModelResidents(unittest.TestCase):
    def test_never_choose_a_truncated_prefix(self):
        with self.assertRaises(ValueError):
            agents.select(dict(move="say", text="x"*201), {})

    def test_agent_never_makes_a_campsite_by_going_somewhere(self):
        import tempfile
        from pathlib import Path
        look = {"campsite": "pine campsite", "last": None}
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "oak.json"
            # After regrowth the campsite it was last at is gone, so it starts at home.
            path.write_text(json.dumps({"home": "Oak", "location": "Gone"}))
            with patch.object(agents, "call", side_effect=[{"mark": "home"}, {"match": None}, look, {"match": None}, look]) as call, \
                 patch.object(agents, "ask", return_value=({"move": "enter", "text": "Nowhere"}, {})), patch.object(agents, "tell"):
                agents.play("http://localhost", "Oak", 1, "Play", path)
        entered = [c.args[1]["text"] for c in call.call_args_list if c.args[0].endswith("/api/enter")]
        self.assertEqual(entered, ["Oak"])

    def test_agent_cannot_undo_an_observed_turn(self):
        look = {"campsite": "pine campsite", "last": {"id": 9, "status": "merged"}}
        for move in ("refuse", "undo"):
            with patch.object(agents, "call", side_effect=[{"mark": "local"}, look, look]) as call, \
                 patch.object(agents, "ask", return_value=({"move": move}, {})), patch.object(agents, "tell"):
                agents.play("http://localhost", "Oak", 1, "Play")
            self.assertTrue(all(len(c.args) == 1 for c in call.call_args_list[1:]))

    def test_agent_repeating_an_ambiguous_request_does_not_approve_the_lesson(self):
        look = {"campsite": "pine campsite"}
        words = "trace that"
        choice = {"words": words, "reading": "first", "command": "Trace expression", "about": "moon glow"}
        preview = {"words": words, "reading": "reviewed"}
        responses = [{"mark": "local"}, look, choice, look, choice, look, {}, look, preview, look, {}, look]
        moves = [({"move": move, "text": words}, {}) for move in ("say", "say", "command", "preview", "say")]
        with patch.object(agents, "call", side_effect=responses) as call, \
             patch.object(agents, "decide", side_effect=moves), patch.object(agents, "tell"):
            agents.play("http://localhost", "Oak", len(moves), "Play")
        self.assertNotIn("reading", call.call_args_list[4].args[1])
        url, command = call.call_args_list[6].args
        self.assertTrue(url.endswith("/api/command"))
        self.assertEqual(command["about"], "moon glow")
        self.assertNotIn("reading", command)
        self.assertEqual(call.call_args_list[10].args[1]["reading"], "reviewed")

    def test_agent_can_speak_after_regrowth_and_confirm_its_review(self):
        look = {"campsite": "pine campsite"}
        responses = [{"mark": "first"}, {"over": "gone"}, {"mark": "second"},
                     look, {"ask": True}, look, {"confirm": True, "proposal": "reviewed"},
                     look, {"learned": True}, look]
        moves = [({"move": move, "text": text}, {}) for move, text in
                 (("say", "quiet sky"), ("teach", "wear copper"), ("confirm", ""))]
        with patch.object(agents, "call", side_effect=responses) as call, \
             patch.object(agents, "ask", side_effect=moves), patch.object(agents, "tell") as tell:
            agents.play("http://localhost", "Oak", 3, "Play")
        self.assertEqual(call.call_args_list[4].args[1]["text"], "quiet sky")
        self.assertEqual(call.call_args_list[8].args[1]["proposal"], "reviewed")
        tell.assert_called_with(agent="Oak", end=look)

    def test_bad_decision_does_not_discard_a_review_or_consume_extra_calls(self):
        from provider import InvalidModelReply
        look = {"campsite": "meadow"}
        steps = [{"mark": "here"}, look, {"confirm": True, "proposal": "reviewed"}, look, look, {}, look]
        with patch.object(agents, "call", side_effect=steps) as call, \
             patch.object(agents, "decide", side_effect=[
                 ({"move": "say", "text": "silver means wear silver"}, {}),
                 InvalidModelReply("truncated"), ({"move": "save"}, {})]) as decide, \
             patch.object(agents, "tell"):
            agents.play("http://localhost", "Oak", 3, "Play")
        self.assertEqual(decide.call_count, 3)
        observation = json.loads(decide.call_args.args[0][1]["content"])
        self.assertNotIn("proposal", observation["spirit"])
        self.assertEqual(observation["spirit"]["selection_error"], "truncated")
        self.assertEqual(call.call_args_list[5].args[1]["proposal"], "reviewed")
        self.assertEqual(call.call_args_list[5].args[1]["source"], "save")

    def test_numbered_selection_is_local_to_the_observation(self):
        seen = {"ideas": ["turn gold", "make fire"], "parts": ["add a log", "make fire"]}
        choices = agents.options(seen, None)
        seen["ideas"].reverse()
        self.assertEqual(agents.select({"choose":1}, choices)["text"], "turn gold")
        for bad in (0, -1, 3, True, "1", 1.0, [1]):
            with self.assertRaises(ValueError):
                agents.select({"choose":bad}, choices)
        with self.assertRaises(ValueError):
            agents.select({"teach":[1]}, choices)
        with self.assertRaises(ValueError):
            agents.select({"teach":[1]*30}, agents.options(seen, {"ask":True}))
        self.assertEqual(agents.select({"move":"say","text":"new words"}, choices)["text"], "new words")

    def test_menus_mix_inherited_words_with_matching_actions(self):
        actions = ["make fire", "add a log", "turn gold"]
        for n in range(10):
            base = agents.menu(dict(ideas=actions), None, n)
            shared = agents.menu(dict(ideas=actions + ["sunrise"], phrases=["sunrise"]), None, n)
            self.assertNotIn("phrases", shared)
            words = list(shared["ideas"].values())
            self.assertEqual(words.count("sunrise"), 1)
            words.remove("sunrise")
            self.assertEqual(words, list(base["ideas"].values()))

    def test_agent_can_act_immediately_and_name_the_result(self):
        look = dict(campsite="pines", ideas=["make fire"], phrases=[])
        seq = "make fire, then add a log"
        done = dict(look, sequence=seq)
        review = dict(confirm=True, question={"mark":"p"}, proposal="v1", definition=seq)
        responses = [{"mark":"p"}, look, {}, dict(look, ideas=["add a log"]),
                     {}, done, review, done, {"learned":True}, done]
        decisions = [{"choose":1}, {"choose":1},
                     {"remember":"turning leaves"}, {"move":"save"}]
        with patch.object(agents,"call",side_effect=responses) as call, patch.object(
            agents,"decide",side_effect=[(m,{}) for m in decisions]) as model, patch.object(agents,"tell"):
            agents.play("http://localhost","Glen",4,"")
        first = model.call_args_list[0].args[0]
        self.assertNotIn('"move":"actions"', first[0]["content"])
        self.assertEqual(json.loads(first[1]["content"])["look"]["ideas"], {"1":"make fire"})
        posts = [c.args[1] for c in call.call_args_list if len(c.args)>1]
        self.assertEqual([b["text"] for b in posts[1:4]], ["make fire","add a log","turning leaves"])
        self.assertEqual(posts[3]["sequence"],seq)
        self.assertEqual(posts[4]["source"],"save")
        self.assertEqual(posts[4]["proposal"],"v1")

    def test_agent_selects_and_composes_without_bypassing_review(self):
        look = {"campsite":"pines","ideas":["make fire"],"parts":["add a log","make fire"]}
        q = {"mark":"p", "words":"rest"}
        review = {"confirm":True, "question":q, "proposal":"v1","definition":"make fire, then add a log"}
        responses = [{"mark":"p"},look,{},look,{"ask":True,"question":q},look,look,review,look,{},look]
        parts = agents.menu(look, {"ask":True}, "Glen/4")["parts"]
        numbers = {word:i for i,word in parts.items()}
        moves = [({"choose":1},{}),({"move":"invent","text":"rest"},{}),({"teach":[0]},{}),
                 ({"teach":[numbers["make fire"],numbers["add a log"]]},{}),({"move":"confirm"},{})]
        with patch.object(agents,"call",side_effect=responses) as call, patch.object(
            agents,"decide",side_effect=moves), patch.object(agents,"tell"):
            agents.play("http://localhost","Glen",5,"")
        posts = [(c.args[0].split("/")[-1], c.args[1]) for c in call.call_args_list if len(c.args)>1]
        self.assertEqual([k for k,b in posts], ["enter","say","invent","teach","confirm"])
        self.assertEqual(posts[1][1]["text"],"make fire")
        self.assertEqual(posts[3][1]["text"],review["definition"])
        self.assertEqual(posts[3][1]["question"],q)
        self.assertEqual(posts[4][1]["proposal"],"v1")
