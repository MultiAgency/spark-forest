"""Run from the repository root with python3 -B -m unittest research.live.test_residents."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

import residents as live


def resident_api(neighbour, *, fire="blazing", logs=2, memory=None):
    """Serve the home look, exact neighbour lookups and optional witnessed words."""
    home = dict(campsite="pine campsite", here=["fire pit"] if fire else [], fire=fire, logs=logs, neighbours=[])
    other = dict(campsite="birch campsite", title=neighbour, here=[], fire=None, logs=3)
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
                self.assertEqual(live.move("mark", "say", text="add kindling"), final)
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

    def test_magic_is_worked_by_a_fire_that_is_put_out(self):
        # Kindling and a spark cost no wood, so a resident can always light a fire for its magic.
        lighting = ["add kindling", "spark", "put out the fire"]
        for fire, logs, expected in ((None, 3, lighting), ("cold", 1, lighting), ("embers", 0, ["put out the fire"]), (None, 0, lighting)):
            r = dict(live.new_resident(), mark="home", visits=2)
            with self.subTest(fire=fire, logs=logs), resident_api("Brook", fire=fire, logs=logs), \
                 patch.object(live.RNG, "random", return_value=1), patch.object(live, "move") as move:
                live.visit(r)
            self.assertEqual(move.call_args_list, [call("home", "say", text=t) for t in expected])

    def test_a_fire_is_put_out_even_when_magic_fails(self):
        r = dict(live.new_resident(), mark="home", visits=2)
        with resident_api("Brook"), patch.object(live.RNG, "random", return_value=0), \
             patch.object(live, "learn", side_effect=RuntimeError("refused")), patch.object(live, "move") as move, \
             self.assertRaises(RuntimeError):
            live.visit(r)
        self.assertEqual(move.call_args_list, [call("home", "say", text="put out the fire")])

    def test_older_rosters_lose_signs_and_woodpiles(self):
        r = dict(live.new_resident(), mark="home", visits=13, posted=True, wishes=["log pile", "bring in the mist"])
        with resident_api("Brook"), patch.object(live, "move"):
            live.visit(r)
        self.assertEqual((r["wishes"], "posted" in r), (list(live.WISHES), False))

    def test_residents_go_by_a_name(self):
        r = dict(live.new_resident(), mark="home", visits=13)
        r.pop("name")  # an older roster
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
        preview = dict(reading="changed", reply="“oakrest” means add kindling.",
                       steps=[{"tool": "add", "thing": "kindling"}])
        with resident_api("Wood", memory="oakrest"), \
             patch.object(live, "move", return_value=preview) as move, patch.object(live, "learn"):
            live.visit(r)
        self.assertEqual(move.call_args_list, [call("home", "preview", text="oakrest"),
                                               call("home", "say", text="put out the fire")])

    def test_borrowing_uses_the_reviewed_actions_even_if_the_line_changes(self):
        gold, rust = {"tool": "tint", "thing": "gold"}, {"tool": "tint", "thing": "rust"}
        for steps, accepted in (([gold], True), ([{"tool": "build", "thing": "aurora"}], False), ([gold, rust], False),
                                ([{"tool": "add", "thing": "log"}], False)):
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
                expected.append(call("home", "say", text="put out the fire"))
                self.assertEqual(move.call_args_list, expected)
