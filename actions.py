"""Preview and apply the same rules to a single campsite."""
import time
from world import CannotTend, Change, fire, logs, tend


def _perform(campsite, steps, now, effects):
    for step in steps:
        if effects is not None:
            prior = {**campsite, "things": campsite["things"].copy()}
        if not tend(campsite, step, now):
            raise CannotTend("I can’t do that here.")
        if effects is not None:
            effects.append(bool(Change(prior, campsite)))


def _draft(before, steps, now, segments, effects=None):
    """Apply the plan once. Keep a named clause intact when any of it changed the draft."""
    campsite = {**before, "things": before["things"].copy()}
    performed = []
    start = 0
    for count, words in segments:
        previous = {**campsite, "things": campsite["things"].copy()}
        _perform(campsite, steps[start:start + count], now, effects)
        if Change(previous, campsite):
            performed.append(words)
        start += count
    _perform(campsite, steps[start:], now, effects)
    if not Change(before, campsite):
        return {**before, "things": before["things"].copy()}, []
    return campsite, performed


def resolve(before, steps, now):
    """Preview the same draft without recording a demonstration."""
    return _draft(before, steps, now, ())[0]


def hearth(campsite, now):
    """The fire and supplies the player saw when the spirit offered help."""
    return [campsite.get("since"), fire(campsite, now), campsite.get("fed"), logs(campsite, now),
            campsite.get("tended", 0), bool(campsite.get("laid"))]


def apply(issue, before):
    now = time.time()
    if "hearth" in issue and issue["hearth"] != hearth(before, now):
        raise CannotTend("The fire has changed. Ask me again.")
    # Only a direct cast can be credited. Never save the draft.
    effects = None
    if issue.get("spoken"):
        effects = []
        issue["scene"] = dict(terrain=before["terrain"], fire=fire(before, now),
                              logs=logs(before, now), things=before["things"].copy(),
                              lichen=before.get("lichen", "green"))
    try:
        after, performed = _draft(before, issue["steps"], now, issue.pop("segments", ()), effects)
    except CannotTend:
        if effects is not None:
            issue["blocked_step"] = len(effects) + 1
        raise
    if effects is not None:
        issue["step_changes"] = effects
    if performed: issue["performed"] = performed
    return after
