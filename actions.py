"""Preview and apply the same rules to a single campsite."""
import time
from world import CannotTend, Change, fire, tend


def _perform(campsite, steps, now, effects):
    for step in steps:
        if effects is not None:
            prior = {**campsite, "things": campsite["things"].copy()}
        if not tend(campsite, step, now):
            raise CannotTend("I can’t do that here.")
        if effects is not None:
            effects.append(bool(Change(prior, campsite)))


def resolve(before, steps, now, effects=None):
    """Apply the plan once, to a copy. A plan whose steps cancel out leaves the campsite as it was."""
    campsite = {**before, "things": before["things"].copy()}
    _perform(campsite, steps, now, effects)
    return campsite if Change(before, campsite) else {**before, "things": before["things"].copy()}


def apply(issue, before):
    now = time.time()
    # Only a direct cast can be credited. Never save the draft.
    effects = None
    if issue.get("spoken"):
        effects = []
        issue["scene"] = dict(terrain=before["terrain"], fire=fire(before, now),
                              things=before["things"].copy(),
                              lichen=before.get("lichen", "green"))
    try:
        after = resolve(before, issue["steps"], now, effects)
    except CannotTend:
        if effects is not None:
            issue["blocked_step"] = len(effects) + 1
        raise
    if effects is not None:
        issue["step_changes"] = effects
    return after
