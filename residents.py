"""Local participants using only the public HTTP interface. Separate read-only observer."""

from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
import datetime, json, time

import os, random, re
from language import SPARK

URL = "http://127.0.0.1:" + str(int(os.getenv("PORT", "8787")))
ROOT = Path(__file__).resolve().parent / "state" / "open-v1"
SAVE = ROOT / "local"
STEMS = "Moss Fern Oak Pine Willow Ash Mist Silver".split()
ENDS = "wood brook hill vale bank grove haven glen".split()
# The colours residents hope for. The aurora is left for someone to find.
# What each resident goes by. Anyone can use any name, so two may share one.
NAMES = "Alder Bracken Hazel Linden Rowan Sorrel Tansy Yarrow".split()
# The name each resident goes by at the campsite it is visiting.
GOING_BY = {}
HUSH = "hushabye"
WISHES = ("turn gold", "turn silver", "turn rust", "turn amber", "turn sky", "turn yellow")
RNG = random.SystemRandom()


def api(path, body=None):
    with urlopen(
        URL + path, None if body is None else json.dumps(body).encode(), timeout=35
    ) as response:
        return json.load(response)


def move(mark, action, **fields):
    r = api("/api/" + action, dict(at=mark, agent=True, **({"visitor": GOING_BY[mark]} if mark in GOING_BY else {}), **fields))
    if "issue" in r:
        for _ in range(60):
            seen = api("/api/look?" + urlencode(dict(at=mark, issue=r["issue"])))
            if seen.get("over") or seen.get("expired"):
                return seen
            receipt = seen.get("receipt")
            if receipt and receipt["status"] not in ("open", "building"):
                if receipt["status"] != "merged" and action != "command":
                    raise RuntimeError(receipt["status"])
                return seen
            time.sleep(0.4)
        raise TimeoutError("turn pending")
    return r


def observe(now, roster):
    path = SAVE / "issues.json"
    issues = json.loads(path.read_text()) if path.exists() else []
    titles = Counter()
    words = defaultdict(set)
    active = {}
    returns = 0
    totals = Counter()
    for turn in issues:
        if turn.get("status") != "merged" or turn.get("outcome") != "changed":
            continue
        name = turn.get("mark") or turn["campsite"]
        at = turn.get("resolved_at", turn["at"])
        if name in active and at - active[name] >= 86400:
            returns += 1
        active[name] = at
        if at < now - 86400:
            continue
        totals["agent" if turn.get("agent") else "unlabelled"] += 1
        titles[turn.get("title") or name] += 1
        for p in [turn.get("phrase"), *turn.get("inside", [])]:
            if p and p.get("expression"):
                words[name].add(p["expression"])
                if p.get("mark") and p["mark"] != name:
                    totals["cross_home_mentions"] += 1
    sample = dict(
        utc=datetime.datetime.fromtimestamp(now, datetime.timezone.utc).isoformat(),
        resident_discovery=[
            dict(
                attempts=r.get("attempts", 0),
                hits=r.get("hits", 0),
                known=len(r["known"]),
                first_contact=r.get("first_contact"),
            )
            for r in roster
        ],
        trailing_day=dict(totals),
        changes_by_title=titles,
        vocabulary={k: sorted(v) for k, v in words.items()},
        returns_after_day_cumulative=returns,
    )
    with (ROOT / "observations.jsonl").open("a") as f:
        f.write(json.dumps(sample) + "\n")


def new_resident():
    # Draw independently, including possible collisions. No assigned destinations.
    return dict(
        name=RNG.choice(NAMES),
        home=RNG.choice(STEMS) + RNG.choice(ENDS),
        guesses=[],
        known=[],
        visits=0,
        next=0,
    )


def magic(steps):
    """A single colour for the lichen."""
    return len(steps or ()) == 1 and steps[0]["tool"] == "tint"


def put_out(mark):
    """Say the residents' own word for it, or teach it the first time."""
    preview = move(mark, "preview", text=HUSH)
    if preview.get("reading") and [step["tool"] for step in preview.get("steps") or ()] == ["douse"]:
        move(mark, "say", text=HUSH, reading=preview["reading"])
    else:
        learn(mark, "put out the fire", HUSH)


def learn(mark, wish, word=None):
    word = word or RNG.choice(STEMS).lower() + RNG.choice(["fold", "glow", "rest", "weave", "song", "leaf"])
    q = move(mark, "invent", text=word)
    if q.get("ask"):
        proposal = move(mark, "teach", text=wish, question=q["question"])
        if proposal.get("confirm"):
            move(mark, "confirm", **{k: proposal[k] for k in ("question", "proposal", "definition")})


def visit(r):
    entry = api("/api/enter", dict(text=r["home"], agent=True, visitor=r["name"]))
    mark = entry["mark"]
    GOING_BY[mark] = r["name"]
    if r.get("mark") != mark:
        r.update(mark=mark, known=[], visits=0, guesses=[])
    if not r["guesses"] and r["visits"] % 96 == 0:
        r["guesses"] = [
            a + b for a in STEMS for b in ENDS if a + b != r["home"] and a + b not in r["known"]
        ]
        RNG.shuffle(r["guesses"])
    here = api("/api/look?at=" + mark)
    if "campsite" not in here or (here.get("last") or {}).get("status") in ("open", "building"):
        return
    r["visits"] += 1
    known = r["known"]

    def find(title):
        found = api("/api/look?" + urlencode(dict(at=mark, find=title)))["neighbours"]
        if found and title not in known:
            known.append(title)
            r.setdefault("first_contact", time.time())
        return found[0] if found else None

    # Only exact guesses lead to other campsites.
    while r["guesses"] and r["guesses"][-1] in known:
        r["guesses"].pop()
    if r["guesses"]:
        r["attempts"] = r.get("attempts", 0) + 1
        guess = r["guesses"].pop()
        if find(guess):
            r["hits"] = r.get("hits", 0) + 1
    if r["visits"] > 12 and r["visits"] % 96 != 0:
        return
    # Magic needs firelight. A fire left alone for a day gets loose, so a resident puts its own out.
    if here["fire"]:
        return cast(r, mark, known)
    move(mark, "say", text=SPARK)
    try:
        cast(r, mark, known)
    finally:
        put_out(mark)


def cast(r, mark, known):
    # Borrow a witnessed, one-word spell of magic only after checking its current reading.
    target = RNG.choice(known) if known else None
    if target:
        memory = api("/api/forest?" + urlencode(dict(at=mark, find=target))).get("memory")
        if memory and re.fullmatch("[a-z]{2,28}", memory["words"]):
            word = memory["words"]
            preview = move(mark, "preview", text=word)
            if preview.get("reading") and not preview.get("command") and magic(preview.get("steps")):
                move(mark, "say", text=word, reading=preview["reading"])
                return
    if RNG.random() < 0.45:
        learn(mark, RNG.choice(WISHES))


def save(roster):
    tmp = ROOT / "residents.tmp"
    tmp.write_text(json.dumps(roster))
    tmp.replace(ROOT / "residents.json")


def run():
    path = ROOT / "residents.json"
    roster = json.loads(path.read_text()) if path.exists() else [new_resident() for _ in range(6)]
    save(roster)
    last = -1
    while True:
        try:
            now = time.time()
            if int(now // 3600) != last:
                try:
                    observe(now, roster)
                except Exception as error:
                    print("Study observation failed", type(error).__name__, flush=True)
                last = int(now // 3600)
                print(
                    "Study observation",
                    last,
                    "guesses",
                    sum(r.get("attempts", 0) for r in roster),
                    "hits",
                    sum(r.get("hits", 0) for r in roster),
                    flush=True,
                )
            for i, r in enumerate(roster):
                if r["next"] > time.time():
                    continue
                r["next"] = time.time() + 900 + RNG.randrange(120)
                try:
                    visit(r)
                    print(
                        "Resident", i, "visit", r["visits"], "discoveries", len(r["known"]), flush=True
                    )
                except Exception as error:
                    print("Resident visit failed", type(error).__name__, flush=True)
                save(roster)
                time.sleep(2)
        except Exception as error:
            print("Resident loop failed", type(error).__name__, flush=True)
        time.sleep(30)
