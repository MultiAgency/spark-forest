"""Shared helpers for deterministic turns."""
import actions


def execute(world, issue, apply=actions.apply):
    """Run an accepted build and report whether its fire ended the forest."""
    world.add_issue(issue)
    problems = world.build(issue, apply)
    if problems:
        raise AssertionError(problems)
    return "stood" in issue


# A fire with a log on it: what "make fire" did before kindling and spark.
LIGHT = (("add", "kindling"), ("spark", "fire"), ("add", "log"))


def plan(name, *steps):
    return {
        "campsite": name,
        "steps": [{"tool": tool, "thing": thing} for tool, thing in steps],
    }
