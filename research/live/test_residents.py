"""Run from the repository root with python3 -B -m unittest research.live.test_residents."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

import residents as live


def resident_api(neighbour, *, fire="burning", memory=None):
    """Serve the home look, exact neighbour lookups and optional witnessed words."""
    home = dict(campsite="pine campsite", here=["fire pit"] if fire else [], fire=fire, neighbours=[])
    other = dict(campsite="birch campsite", title=neighbour, here=[], fire=None)
    replies = {
        "/api/enter": {"mark": "home"},
        "/api/look?at=home": home,
        f"/api/look?at=home&find={neighbour}": dict(home, neighbours=[other]),
    }
    if memory:
        replies[f"/api/forest?at=home&find={neighbour}"] = dict(memory=dict(words=memory))
    return patch.object(live, "api", side_effect=lambda path, body=None: replies[path])


class FieldStudy(unittest.TestCase):
    def test_polling_ends_when_the_forest_is_lost_or_replaced(self):
        for final in ({"over": "Ash"}, {"expired": True}):
            with patch.object(live, "api", side_effect=[{"issue": 1}, final]), patch.object(live.time, "sleep") as wait:
                self.assertEqual(live.move("mark", "say", text="spark"), final)
                wait.assert_not_called()

    def test_restart(self):
        with tempfile.TemporaryDirectory() as root, patch.object(live, "ROOT", Path(root)), patch.object(
            live, "SAVE", Path(root) / "local"
        ):
            roster = [live.new_resident() for _ in range(6)]
            self.assertTrue(all(not r["known"] for r in roster))
            live.observe(0, roster)
            sample = json.loads((live.ROOT / "observations.jsonl").read_text())
            self.assertEqual(sample["changes_by_title"], {})
            self.assertEqual(len(sample["resident_discovery"]), 6)
            roster[0].update(known=["Elsewhere"], next=600)
            live.save(roster)
            with patch.object(live, "new_resident", side_effect=AssertionError), patch.object(
                live.time, "time", return_value=300
            ), patch.object(live, "visit") as visit, patch.object(
                live.time, "sleep", side_effect=KeyboardInterrupt
            ):
                with self.assertRaises(KeyboardInterrupt):
                    live.run()
                self.assertEqual(
                    visit.call_args.args[0], json.loads((live.ROOT / "residents.json").read_text())[1]
                )
                self.assertEqual(json.loads((live.ROOT / "residents.json").read_text())[0], roster[0])

    def test_magic_is_worked_by_a_fire(self):
        # A resident lights a fire where there is none, and puts out only the one it lit, whatever happens by it.
        for fire, failing in ((None, False), (None, True), ("burning", False), ("wild", False)):
            r = dict(live.new_resident(), mark="home", visits=2)
            with self.subTest(fire=fire, failing=failing), resident_api("Brook", fire=fire), \
                 patch.object(live, "cast", side_effect=OSError if failing else None) as cast, \
                 patch.object(live, "put_out") as put_out, patch.object(live, "move") as move:
                try: live.visit(r)
                except OSError: self.assertTrue(failing)
            cast.assert_called_once()
            self.assertEqual(move.call_args_list, [] if fire else [call("home", "say", text="spark")])
            self.assertEqual(put_out.call_args_list, [] if fire else [call("home")])

    def test_a_resident_uses_its_own_word_to_put_a_fire_out(self):
        for steps, learns in ([{"tool": "douse", "thing": "fire"}], False), ([{"tool": "tint", "thing": "gold"}], True), (None, True):
            preview = dict(reading="reviewed", steps=steps) if steps else dict(reply="New to me.")
            with self.subTest(steps=steps), patch.object(live, "move", return_value=preview) as move, patch.object(live, "learn") as learn:
                live.put_out("home")
            self.assertEqual(learn.call_args_list, [call("home", "put out the fire", live.HUSH)] if learns else [])
            self.assertEqual(move.call_args_list[1:], [] if learns else [call("home", "say", text=live.HUSH, reading="reviewed")])

    def test_residents_go_by_a_name(self):
        r = dict(live.new_resident(), mark="home", visits=13)
        with resident_api("Brook") as api, patch.object(live, "move"):
            live.visit(r)
        self.assertIn(r["name"], live.NAMES)
        api.assert_any_call("/api/enter", dict(text=r["home"], agent=True, visitor=r["name"]))
        self.assertEqual(live.GOING_BY["home"], r["name"])

    def test_guess_discovers_a_neighbour(self):
        r = dict(live.new_resident(), mark="home", guesses=["River"], visits=13)
        with resident_api("River") as api, patch.object(live, "move") as move:
            live.visit(r)
        api.assert_any_call("/api/look?at=home&find=River")
        self.assertEqual((r["known"], r["attempts"], r["hits"]), (["River"], 1, 1))
        self.assertIn("first_contact", r)
        move.assert_not_called()

    def test_no_free_text_or_stale_meaning(self):
        r = dict(live.new_resident(), mark="home", visits=2, known=["Wood"])
        preview = dict(reading="changed", reply="“oakrest” means put out the fire.",
                       steps=[{"tool": "douse", "thing": "fire"}])
        with resident_api("Wood", memory="oakrest"), \
             patch.object(live, "move", return_value=preview) as move, patch.object(live, "learn"):
            live.visit(r)
        self.assertEqual(move.call_args_list, [call("home", "preview", text="oakrest")])

    def test_borrowing_uses_the_reviewed_actions_even_if_the_line_changes(self):
        gold, rust = {"tool": "tint", "thing": "gold"}, {"tool": "tint", "thing": "rust"}
        for steps, accepted in (([gold], True), ([{"tool": "build", "thing": "aurora"}], False), ([gold, rust], False),
                                ([{"tool": "douse", "thing": "fire"}], False)):
            with self.subTest(steps=steps):
                resident = dict(live.new_resident(), mark="home", visits=1, known=["Brook"])
                preview = dict(reading="reviewed", reply="Gold.", steps=steps)
                with resident_api("Brook", memory="oakrest"), patch.object(
                    live, "move", return_value=preview
                ) as move, patch.object(live, "learn"):
                    live.visit(resident)
                expected = [call("home", "preview", text="oakrest")]
                if accepted:
                    expected.append(call("home", "say", text="oakrest", reading="reviewed"))
                self.assertEqual(move.call_args_list, expected)
