"""English phrasing for Spark Forest.

Normalize a request for the grammar, then describe its resolved steps in player
language. These rules know the vocabulary but never look up or teach a phrase.
"""

import re
from typing import NamedTuple

from world import FIRE_TEXT, FUEL, FURTHER, LICHEN, LIT, TERRAIN, fire, place_name


class Command(NamedTuple):
    kind: str
    subject: str = ""
    detail: str = ""

    @property
    def label(self):
        """The alternative to a learned meaning in an older save."""
        if self.kind == "rename":
            return "Rename campsite"
        if self.kind == "all":
            return "Trace expression"
        return "Ask the spirit"


QUESTIONS = (
    ("parts", r"what (?:other )?(?:expressions|words|phrases|spells) does (.+?) use"),
    ("woven", r"what (?:other )?(?:expressions|phrases|spells) use (.+)"),
    ("remember", r"do you remember (.+)"),
    ("last", r"what happened (?:the )?last time (?:someone|we|i|you) (?:said|used|cast) (.+)"),
    ("last", r"what happened (?:the )?last time (.+?) was (?:said|used|cast)"),
    ("origin", r"where was (.+?) (?:invented|first taught)"),
    ("places", r"where (?:has|was) (.+?) (?:been )?(?:used successfully|used|worked)"),
    ("history", r"how has the meaning of (.+?) changed"),
    ("history", r"how has (.+?)(?:['’]s meaning)? changed"),
    ("all", r"trace (.+)"),
    ("meaning", r"what (?:does|do) (.+?) (?:mean|do)"),
    ("teacher", r"who taught you (.+?)"),
)


# Who did it here: the fire's four steps and the lichen's colour. The memory kernel finds the latest.
DEEDS = (
    ("spark", r"who (?:lit|sparked|started|made) (?:the|this|that|a|our) fire"),
    ("douse", r"who put (?:out (?:the|this|that|our) fire|(?:the|this|that|our) fire out)"),
    ("log", r"who (?:added|put on|brought) (?:a |the |that |more )?logs?(?: on the fire)?|who fed (?:the|this|our) fire"),
    ("kindling", r"who (?:added|laid|brought|put in) (?:the )?kindling"),
    ("lichen", r"who (?:turned|made|coloured|colored|painted) (?:you|the lichen|the spirit|your lichen|my lichen)"
               r"(?: (?P<colour>[a-z]+))?"),
)


def command(text):
    """Recognize a whole command before applying aliases or splitting clauses.

    Naming and speaking use the same rules. Preserve campsite names,
    including punctuation that can be part of them.
    """
    text = place_name(text)
    text = text.strip(" .!?")
    naming = re.fullmatch(r"(?:call|name|rename) (?:this|my|our) (?:place|(?:campsite|clearing|camp))(?: (.+))?", text, re.I)
    if naming:
        return Command("rename", (naming[1] or "").strip(' “”.!?"'))
    # “Call this place …” renames a campsite. “Call it a day” ends the evening.
    calling = (r"(?:(?:(?:let['’]s|i['’]ll|we['’]ll) )?(?:call|name) (?:that|it|this)|remember (?:that|it|this) as)"
               r"(?! (?:place|(?:campsite|clearing|camp))\b)(?! a (?:day|night)$) (.+)")
    spell = re.fullmatch(calling, text, re.I)
    if spell:
        return Command("spell", spell[1].strip(' “”.!?"'))
    # Steps named in the same breath teach like “hearthen means …”.
    defined = re.fullmatch(r"(.+?)(?:[.;!]\s*|,?\s+(?:and|then)\s+|,\s+)" + calling, text, re.I)
    if defined:
        return Command("define", defined[2].strip(' “”.!?"'), defined[1])
    if re.fullmatch(
        r"(?:what (?:(?:has )?changed|is new|(?:has )?happened)|what['’]s (?:changed|new|happened)|anything new|has anything changed)"
        r"(?: here| in (?:this|the|our) (?:campsite|clearing|camp))?"
        r"(?: while (?:i was|we were) (?:away|gone)| since (?:my|our) last visit|"
        r" since (?:i|we) (?:left|last visited)| since i was last here| since last time)?",
        text, re.I,
    ):
        return Command("changes")
    # Visitors name what they're looking at: "...to build the fire pit", "What words built it?"
    # The answer names the remembered change, so the object only has to be heard.
    if re.fullmatch(r"(?:(?:what|which) (?:words|spell)(?: did they (?:use|say|cast))?|"
                    r"what did they (?:say|cast)|what were the words)"
                    r"(?: (?:to|for|on|in|about|with|when|here|there)\b.*)?|"
                    r"(?:what|which) (?:words|spell) (?:made|built|planted|brought|lit|hung|put|pitched|laid|"
                    r"added|grew|changed|cast) .+", text, re.I):
        return Command("arrival")
    for deed, pattern in DEEDS:
        if asked := re.fullmatch(pattern, text, re.I):
            colour = (asked.groupdict().get("colour") or "").lower()
            return Command("doer", f"lichen {colour}" if colour in LICHEN else deed)
    if text.lower() in ("what happened last time", "what happened the last time"):
        return Command("last", "that")
    if text.lower() == "why did you do that":
        return Command("why", "that")
    for topic, pattern in QUESTIONS:
        question = re.fullmatch(pattern, text, re.I)
        if question:
            return Command(topic, question[1].strip(" “ ”\"‘’'"))
    lesson = re.fullmatch(r"(.+?) means (.+)", text, re.I)
    if lesson:
        return Command("define", lesson[1].strip(' “”"'), lesson[2])
    return None


DETERMINER = re.compile(r"^(a|an|the|some) ")
# The fire's four sentences. Every other way of saying them, "light a fire" first, is taught.
KINDLE, SPARK, FEED, DOUSE = "add kindling", "spark", "add log", "put out the fire"
FIRE_WORDS = (KINDLE, SPARK, FEED, DOUSE)
LIGHT = f"{KINDLE}, then {SPARK}"
# Everyday words that lean toward something the spirit can do. It only ever guesses with them.
HINTS = {
    "fire": "flame flames burn warm warmth hot heat hearth campfire bonfire spark",
}
FILLER = frozenset("a the in up round put build hang lay pitch bring call add wear turn gather make".split())


def lights_fire(words):
    """Whether unfamiliar words ask for a fire."""
    return bool(re.search(r"\b(?:light|start|kindle|make|build|get)\b.*\bfire\b|\bfire\b.*\b(?:going|lit)\b", words.lower()))


def hints_at(words, idea):
    """Whether unfamiliar words lean toward an action the spirit knows."""
    told = set(idea.split()) - FILLER
    leaning = told | {word for key in told & HINTS.keys() for word in HINTS[key].split()}
    return bool(leaning & set(re.findall(r"[a-z]+", words.lower())))
# Apply aliases in order, before adding the location or splitting a request.
HEARD = [
    (re.compile(said, re.I), meant)
    for said, meant in (
        (r"^(please|can you|could you), *", r"\1 "),
        # The kernel would read "add a log to the fire" as adding a "log to the fire".
        (r"\badd (?:a |the )?(logs?|kindling) (?:on|onto|to) (?:the )?fire\b", r"add \1"),
        (r"\bcosy\b", "cozy"),
        (r"\bfirepit\b", "fire pit"),
        (r"\ball (?:of )?(?=(?:the|my|that|this)\b)", ""),
        (
            r" (?:from|in|on|round|around) (?:(?:the|my) )?(?:(?:middle|cent(?:er|re)) of )?(?:my (?:campsite|clearing|camp)|the (?:campsite|clearing|camp)|the middle|the ground)\b| in a (?:ring|circle)\b",
            "",
        ),
        (r"\b(?:(?:small |little |big )?camp|(?:small|little|big) )fire\b(?! pit)", "fire"),
    )
]


def heard(text):
    """Translate familiar variants such as “a ring of stones” to the shared vocabulary."""
    text = place_name(text)
    for said, meant in HEARD:
        text = said.sub(meant, text)
    return re.sub(r"  +", " ", text)


def _ordinary_clause(clause):
    line = clause.lower().strip(" .!?")
    return re.sub(r"^(?:(?:can|could) you[, ]+)?(?:please[, ]+)?", "", line)


def clarification(text, lost, preceding=0):
    """An unfinished list or an unfamiliar detail of a known task can be rephrased."""
    parts = split(text.lower().strip(" .!?"))
    detail = re.match(
        r"^add (?:a |an |the )?(?:log|kindling)\s+",
        _ordinary_clause(lost),
    )
    # Explicit lists split at once. "and" chains are read one clause at a time.
    long_list = len(parts) > 2 or preceding >= 2
    possible_name = preceding and bare_name(lost)
    if (long_list and not possible_name) or (detail and len(parts) > 1):
        return "I lost the thread. What shall we do first?"
    if detail:
        return "I’m not sure how to do that. Can you say it another way?"


def next_step(mine):
    """What would do something here now: lay kindling, spark it, then the spirit's own magic."""
    if mine and fire(mine) in LIT:
        return "turn " + ("gold" if mine.get("lichen", "green") != "gold" else "silver")
    return SPARK if mine and mine.get("laid") else KINDLE


def request_question(text):
    """Keep a question separate from the action it mentions, before whole() drops courtesy words."""
    line = heard(text).lower().strip(" .!?")
    # A visitor can give context first, as in “I'm cold. Can you start a fire?”
    match = re.search(r"(?:^|[.,;!?] *)(?:(can|could) you,? (?:please,? )?|how (?:do|can) (?:i|we) )(.+)$", line)
    if match:
        return Command("request" if match[1] else "how", match[2].removesuffix(" please").rstrip(","))


def fire_advice(question, mine):
    if not question or not re.fullmatch(r"(?:light|start|kindle) (?:a|the|our|my) fire(?: here| for (?:us|me))?",
                                        question.subject):
        return None
    heat = fire(mine)
    if heat in LIT:
        return FIRE_TEXT[heat] + " Come closer."
    if mine.get("laid"):
        return "The kindling is ready. We could spark it."
    if heat == "cold":
        return "The ashes are cold. We could add kindling."
    return "We could add kindling."


# Every plain way to ask for what the spirit offers when it does not know: "I can tell you what I see here."
LOOKING = re.compile(r"(?:(?:please )?(?:look|tell me what you (?:can )?(?:see|hear))|(?:so )?what (?:do|can) you (?:see|hear)|what(?:'s| is) here)"
                     r"(?: around)?(?: (?:from )?here)?(?: (?:right )?now)?(?:,? (?:please|(?:little |forest |lichen )?spirit))?")


def conversation(text, *, mine=None, observation=None, about=None):
    """Only for unresolved whole utterances. Explicit invention stays available."""
    line = place_name(text).casefold().strip(" .!?").replace("’", "'")
    if re.fullmatch(r"(?:hi|hello|hey|good (?:morning|evening))(?:,? (?:there|(?:little |forest |lichen )?spirit))?", line):
        return "Hello. I felt your footsteps through the moss."
    if line in ("thank you", "thanks", "thank you spirit", "thanks for your help"):
        return "I’m glad we had this little while together."
    if line in ("goodbye", "bye", "good night", "goodnight"):
        return "Goodnight. I’ll be here among the roots."
    if line in ("are you lonely", "do you get lonely"):
        return "Sometimes. The trees take a long time to answer."
    if line in ("who are you", "what are you", "what's your name"):
        return "I’m a lichen spirit. Wherever I grow, I remember the same words."
    if line in ("how are you", "how are you doing"):
        return "A little taller since the rain. How good to see you."
    if re.fullmatch(r"how (?:do|can) (?:i|we) (?:teach(?: you)?(?: a (?:new )?spell)?|"
                    r"(?:make|create|invent) a (?:new )?spell)", line):
        return "Whisper a name and what it means, like “dewbell means turn yellow”."
    if re.fullmatch(r"how (?:do|can) (?:i|we) (?:build on|add to|adapt|weave) "
                    r"(?:(?:their|this|that|another|a) (?:spell|phrase)|(?:their|those) words)", line):
        # Give a whole lesson as the example. Quoting just the steps could invite a cast.
        if about and phrase_name(about) not in (None, "silverwing"):
            return (f"Give your spell a new name. You could say “silverwing means {about}, then turn silver”. "
                    f"The book will show that yours was woven from “{about}”.")
        return ("Give your spell a new name. Use their words as one step, then add your own. "
                "The book will show the words yours was woven from.")
    if re.fullmatch(r"(?:any |show me (?:some )?|give me (?:some )?)?ideas|"
                    r"what (?:can|shall|could|should) (?:we|i) do(?: here| next)?", line):
        return (f"You could try “{next_step(mine)}”." +
                (" Or make up a word, and tell me what it means." if mine and fire(mine) in LIT else ""))
    if line in ("help", "what can you do", "what do you know", "how do i play"):
        return "Tell me what you’d like to change here. If we like what happens, we can give it a name."
    if line in ("yes", "no", "okay", "ok", "great", "oh", "nice", "beautiful") or line.startswith("that's "):
        return "I’m listening."
    if mine:
        # An unanswered question can point to a familiar step without taking it.
        if advice := fire_advice(request_question(line), mine):
            return advice
        question = re.fullmatch(
            r"(?:do we have|is there|are there|can you see) (?:a |an |any |the |some )?(fire pit)\b(?: here)?", line
        )
        if question:
            return "Yes. I can see the fire pit from here." if question[1] in mine["things"] else "I can’t see that here."
        if line in {"where am i", "where are we"}:
            return TERRAIN[mine["terrain"]][1]
    if observation and LOOKING.fullmatch(line):
        return observation
    # An unresolved account of a visit is not a list of spell names.
    if re.match(r"^(?:last time|i remember|we remember|earlier today|yesterday)\b", line):
        return "I’m listening. What would you like to do here now?"
    if re.match(r"^(?:i|we)(?:'m|'re|'ve|'d|'ll| (?:am|are|was|were|have|had|feel|felt|think|thought|"
                r"wish|hope|wonder|love|like|miss|saw|heard|want|need))\b", line):
        return "I’m listening." + (" " + observation if observation else "")
    if re.match(r"^(?:i|we)\s", line) and re.search(r"[,.;]|\bthen\b", line):
        return "I couldn’t follow all of that. What shall we do first?"
    if re.match(r"^(?:who|what|where|why|when|how|is there|are you|do you|does this|can you|could you|can i|can we)\b", line) or text.rstrip().endswith("?"):
        return "I don’t know. I can tell you what I see here."
    return None


def bare_name(text):
    """Only guess a meaning for a single unfamiliar word, never part of a request."""
    word = place_name(text).lower().strip(" .!")
    if re.fullmatch(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*", word) and len(word) <= 60:
        return word


def ordinary_word(name):
    return name in {"fire", "wood", "water", "log", "hearth", "forest", "spirit"}


def correction(text, steps):
    """Resolve 'just the gold' only when it points to one demonstrated action."""
    match = re.fullmatch(r"(?:just|only) (?:the )?(.+)", place_name(text).lower().strip(" .!"))
    if match:
        selected = [step for step in steps if step["thing"] == match[1]]
        if len(selected) == 1:
            return describe(selected)
    return text


def phrase_name(text):
    """An invention needs a short name distinct from a command or a question."""
    name = place_name(text).lower().strip(" .!?")
    if not name or len(name) > 60 or re.search(r"[{},;.?!]|\bthen\b", name):
        return None
    if command(name):
        return None
    return name


def definition(text, words):
    """Strip the optional introduction to a meaning, keeping the original text for editing."""
    intro = rf"^(?:{re.escape(words)} means|i mean|means?):? (?:to )?"
    return heard(re.sub(intro, "", text.lower())).strip(" .!?")


# A location is a grammatical ending. Settling the meadow must never change
# how we read "meadow song" (or settling the ridge, "bridge").
PLACE = re.compile(
    r"\b(?:at|in|from) (?:the )?(?:(?:"
    + "|".join(FURTHER)
    + r") )*(?:"
    + "|".join(kind for kind, _ in TERRAIN.values())
    + r")$"
)


def whole(text, mine):
    """Resolve local references and supply the open campsite when no place is named."""
    text = re.sub(r"[{}]", "", text.lower()).strip(" .!?")
    text = re.sub(r"^(please|can you|could you) |,? please$| (right )?here$", "", text)
    kind = TERRAIN[mine["terrain"]][0]  # in the far meadow, "the meadow" is yours
    text = re.sub(rf"\b(at|in|from) (?:my (?:campsite|clearing|camp)|(?:my|the) {kind})$", rf"\1 the {mine['name']}", text)
    return text if PLACE.search(text) else f"{text} at the {mine['name']}"


def portable(text, mine):
    place = f"the {mine['name']}"
    return text.removesuffix(place) + "{P}" if text.endswith(" " + place) else text


STEP = re.compile(r"\s*(?:;|,|\.|\bthen\b)\s*(?:and |then )*")  # always between steps, where “and” can also be inside a name


def joined(phrases):
    """The taught names that have an “and” of their own, longest first."""
    names = {p["form"].removesuffix(" at {P}").replace("{C}", "").strip() for p in phrases}
    return sorted((n for n in names if " and " in n), key=len, reverse=True)


def split(text, names=()):
    """Split one level of a compound request, never inside a taught name. Carry the preceding verb over to bare objects."""

    def alone(part):
        return DETERMINER.sub("", part.split(" and ")[0]) in FUEL

    parts = [p for p in STEP.split(text) if p]
    if len(parts) == 1 and " and " in text:
        kept = text
        for name in names:
            kept = re.sub(rf"\b{re.escape(name)}\b", name.replace(" and ", " \0 "), kept)
        parts = [p.replace(" \0 ", " and ") for p in kept.split(" and ", 1)]
    for n in range(1, len(parts)):
        if alone(parts[n]):
            said = parts[n - 1].split(" ")[:1]
            parts[n] = f"{said[-1]} {parts[n]}"
    return parts


def concrete(form, request):
    """Show which colour fills the blank of a pattern in this request."""
    if "{C}" in form:
        words = heard(request).lower().strip(" .!?")
        for color in sorted(LICHEN, key=len, reverse=True):
            candidate = form.replace("{C}", color)
            if re.search(r"\b" + re.escape(candidate.removesuffix(" at {P}")) + r"\b", words):
                return candidate
    return form


def plain(form, mine):
    """Hide the implicit campsite and give unbound object slots a readable name."""
    return (
        form.removesuffix(f" at the {mine['name']}")
        .removesuffix(" at {P}")
        .replace("{C}", "(any color)")
        .replace("{P}", "my campsite")
    )


def describe(steps):
    def step_text(step):
        tool, item = step["tool"], step["thing"]
        if tool == "add":
            return FEED if item.removesuffix("s") == "log" else f"add {item}"
        if tool == "spark":
            return SPARK
        if tool == "tint":
            return f"turn {item}"
        return DOUSE

    return ", then ".join(map(step_text, steps))
