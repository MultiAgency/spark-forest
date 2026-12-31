// What the keeper sends, as the browser reads it. server.py and game.py decide
// every value here. test/contract.test.ts checks these shapes against replies
// the Python application really gave.
import * as Schema from "effect/Schema";
// Named one by one: taking them out of the namespace at run time would ship all of Schema.
import { Array as List, Boolean as Flag, NullOr, Number as Count, String as Text, Struct, optionalKey as maybe } from "effect/Schema";
import type { Issue } from "effect/SchemaIssue";

// A bookmark names a place and grants nothing. A title is what players type,
// and a campsite's name is its kind of ground. Only a mark opens a campsite.
export const Mark = Text.pipe(Schema.brand("Mark"));
export type Mark = typeof Mark.Type;

// What a fire burning now shows to a visitor who does not know its name: the way there, and nothing else.
// It is no bookmark. The keeper takes it back only to lead someone to that fire while it still burns.
export const Light = Text.pipe(Schema.brand("Light"));
export type Light = typeof Light.Type;

// Turns, echoes and visits are all counted in turns.
export const TurnId = Count.pipe(Schema.brand("TurnId"));
export type TurnId = typeof TurnId.Type;

// What a visitor was told on arrival: the turn and the thing it left.
export const Trace = Text.pipe(Schema.brand("Trace"));
export type Trace = typeof Trace.Type;

// Three tokens the keeper issues and takes back unread. Each answers a
// different question, so none may stand in for another.
export const Proposal = Text.pipe(Schema.brand("Proposal"));
export type Proposal = typeof Proposal.Type;
export const Reading = Text.pipe(Schema.brand("Reading"));
export type Reading = typeof Reading.Type;
export const UndoProof = Text.pipe(Schema.brand("UndoProof"));
export type UndoProof = typeof UndoProof.Type;

// A spell's stem and flower.
export const Sprig = Schema.Tuple([Count, Count]);
export type Sprig = typeof Sprig.Type;

// An operator can withdraw reported wording from public view (moderation.py).
// Text the visitor could act on arrives as null: a spell's name, the
// words of a question or a reading. Anywhere else the wording is replaced by
// this mark, even where the keeper names a kind of ground or the state of a fire.
export const Withdrawn = Schema.Literal("[withdrawn]");
export type Withdrawn = typeof Withdrawn.Type;

export const Terrain = Schema.Literals(["pines", "birch", "meadow", "ridge", "river", "barn"]);
export type Terrain = typeof Terrain.Type;
export const Fire = Schema.Literals(["kindling", "blazing", "burning", "embers", "cold"]);
export type Fire = typeof Fire.Type;

// Unclaimed ground, drawn before anyone arrives.
// Where a visitor chose to make camp: an offset from the first spark, in the map's units.
const Spot = Schema.Tuple([Schema.Number, Schema.Number]);
export const Plot = Struct({
  name: Text, terrain: Schema.Union([Terrain, Withdrawn]), at: Schema.Tuple([Count, Count]), things: List(Text)
});
export type Plot = typeof Plot.Type;

export const Campsite = Struct({
  ...Plot.fields,
  title: maybe(Text), mark: maybe(Mark),
  look: Text, fire: NullOr(Schema.Union([Fire, Withdrawn])), lit: Flag, burned: Flag,
  // logs: the dry wood lying around, which only adding a log burns. laid: kindling waiting for a spark.
  fed: maybe(Count), logs: maybe(Count), gathered: maybe(Count), tended: maybe(Count), live: maybe(Flag),
  laid: maybe(Flag), kindled: maybe(Count), out: maybe(Count),
  // sparks: an unfed fire is heading for the trees. urgency: how near it is, from 0 to 1.
  sparks: maybe(Flag), urgency: maybe(Count), doused: maybe(Flag), spot: maybe(Spot),
  // aurora: the colour of the sky's answer while it lasts, after a spell is spoken at a third campsite.
  lichen: maybe(Text), aurora: maybe(Text)
});
export type Campsite = typeof Campsite.Type;

// The latest change to a campsite, as every visitor is told it.
const Turn = Struct({
  id: TurnId, status: Text, line: NullOr(Text), undoable: NullOr(TurnId), composed: Flag, change: Text
});
export type Turn = typeof Turn.Type;

// The outcome of one visitor's own turn. It names no capability.
const Receipt = Struct({
  id: TurnId, status: Text, line: NullOr(Text), outcome: maybe(Text), changed: maybe(Flag),
  spell: maybe(NullOr(Text)), meaning: maybe(Text), learned: maybe(Flag), sprig: maybe(NullOr(Sprig)), flicker: maybe(Text)
});
export type Receipt = typeof Receipt.Type;

const Ending = Struct({ score: Text, from: Text, line: Text });

// The words a looked-up place is known for.
const PlaceMemory = Struct({ mark: Mark, words: Text, meaning: Text, change: Text, sprig: NullOr(Sprig) });

// What a returning visitor finds still standing, and who left it.
const ArrivalMemory = Struct({
  mark: Mark, words: Text, trace: Trace, who: Text, change: Text, sprig: NullOr(Sprig),
  woven: maybe(Text), conditions: maybe(Text)
});
export type ArrivalMemory = typeof ArrivalMemory.Type;

const Echo = Schema.Tuple([TurnId, Text, maybe(Text)]);

export const Forest = Struct({
  you: NullOr(Text), mark: NullOr(Mark), last: NullOr(Turn), sequence: NullOr(Text), receipt: NullOr(Receipt),
  campsites: List(Campsite), match: NullOr(Text), memory: NullOr(PlaceMemory), arrival_memory: NullOr(ArrivalMemory),
  echoes: List(Echo), free: List(Plot), fires: Count, rings: Count, over: NullOr(Ending),
  past: List(Count), age: NullOr(Count), glades: List(Flag), doused: maybe(List(Flag)), skies: List(NullOr(Text)),
  spots: List(NullOr(Spot)),
  // How each fire in glades burns, and how near an unfed one is to the trees, from 0 to 1. An older keeper sends neither.
  stages: maybe(List(NullOr(Schema.Union([Schema.Literals(["kindling", "blazing", "burning", "embers"]), Withdrawn])))), urgencies: maybe(List(NullOr(Schema.Number))),
  // A light for each campsite whose fire is burning now or has fireflies over it, in the order of glades. An older keeper sends none.
  lights: maybe(List(NullOr(Light))),
  record: NullOr(Text), standing: NullOr(Text), remembers: Flag,
  phrases: List(Text), ideas: List(Text), asks: List(Text)
});
export type Forest = typeof Forest.Type;

// The keeper reads its own question and drawing back, so keep what we don't know.
const kept = [Schema.Record(Text, Schema.Unknown)] as const;
export const Question = Schema.StructWithRest(Struct({
  words: Text, mark: Mark, request: maybe(Text), inventing: maybe(Flag), revising: maybe(Flag),
  color_pattern: maybe(Flag), memory: maybe(Count)
}), kept);
export type Question = typeof Question.Type;

// A question whose words were withdrawn. It can be shown to nobody and answered by nobody.
const Withheld = Schema.StructWithRest(Struct({ words: Schema.Null }), kept);

export const Demonstration = Schema.StructWithRest(Struct({
  things: maybe(List(Text)), lichen: maybe(Text)
}), kept);
export type Demonstration = typeof Demonstration.Type;

// Opening time, heat, last log, stock, tends and (on newer readings) laid kindling.
export const Hearth = Schema.Tuple([NullOr(Count), Campsite.fields.fire, NullOr(Count), Count, Count, maybe(Flag)]);
export type Hearth = typeof Hearth.Type;

// Every spoken answer. The keeper sets only the fields a reply needs.
export const Reply = Struct({
  reply: Text, failed: maybe(Flag), stale: maybe(Flag), lookup: maybe(Flag),
  about: maybe(Text), arrival: maybe(Trace), cue: maybe(Text),
  // A lesson under way.
  ask: maybe(Flag), confirm: maybe(Flag), guess: maybe(Flag), flicker: maybe(Text), name_needed: maybe(Flag), learned: maybe(Flag),
  question: maybe(Schema.Union([Question, Withheld])), proposal: maybe(Proposal), definition: maybe(Text), demonstration: maybe(Demonstration),
  // A spell read before it is cast.
  reading: maybe(Reading), words: maybe(NullOr(Text)), origin: maybe(NullOr(Text)), hearth: maybe(Hearth),
  command: maybe(Text),
  // A turn begun, and the proof that takes it back.
  issue: maybe(TurnId), undo: maybe(UndoProof), sprig: maybe(NullOr(Sprig)),
  // A campsite's name.
  naming: maybe(Text), previous: maybe(NullOr(Text)), title: maybe(Text)
});
export type Reply = typeof Reply.Type;

// Taking a path: its campsite, found or newly made, or word that the name won't do.
export const Entry = Schema.Union([
  Struct({ mark: Mark, title: Text, campsite: Text, created: Flag }),
  Struct({ reply: Text })
]);
export type Entry = typeof Entry.Type;

const Moment = Struct({
  issue: TurnId, forest: Count, agent: Flag, who: Text, place: Text, title: maybe(NullOr(Text)), words: NullOr(Text),
  taught: NullOr(Text), sprig: maybe(NullOr(Sprig)), meaning: NullOr(Text),
  nested: Flag, change: Text
});
export type Moment = typeof Moment.Type;

const NewMeaning = Struct({
  who: Text, where: Text, forest: Count, after: Count, was: Text, meaning: Text, through: NullOr(Text), woven: List(Text)
});
export type NewMeaning = typeof NewMeaning.Type;

const Story = Struct({
  words: Text, meaning: maybe(NullOr(Text)), notes: List(Text), sprig: maybe(NullOr(Sprig)),
  origin: NullOr(Struct({
    where: Text, forest: Count, meaning: Text, agent: Flag, who: Text,
    parents: List(Struct({ words: NullOr(Text), sprig: maybe(NullOr(Sprig)) }))
  })),
  memory: NullOr(Struct({ places: Count, moments: List(Moment), woven: List(Text) })),
  changes: maybe(List(NewMeaning))
});
export type Story = typeof Story.Type;

export const Volume = Struct({
  number: Count, campsite: NullOr(Text), title: maybe(NullOr(Text)),
  pages: List(Struct({ line: Text, who: Text, words: NullOr(Text), margin: maybe(Text) })),
  sprigs: Schema.Record(Text, NullOr(Sprig)),
  words: List(Story),
  chapters: List(Struct({
    number: Count, places: maybe(NullOr(Count)), fires: maybe(NullOr(Count)),
    ending: NullOr(Ending), words: List(Story)
  }))
});
export type Volume = typeof Volume.Type;

// The Chronicle, or the reason it stays shut.
export const Book = Schema.Union([Volume, Struct({ reply: Text })]);

export const Wish = Struct({ received: Flag });

// A refusal still speaks, when it can.
export const Refusal = Struct({ reply: maybe(Text) });

// Where a reply stopped matching, for a developer: field names and positions,
// never a value. A name the contract does not define is a player's, so it is left out.
const FIELDS = new Set([Plot, Campsite, Turn, Receipt, Ending, PlaceMemory, ArrivalMemory, Forest, Reply, Moment,
  Story, Volume, Wish, Refusal, ...Entry.members].flatMap(shape => Object.keys(shape.fields)).concat(
  ["text", "to", "words", "mark", "request", "inventing", "revising", "color_pattern", "memory", "things", "where", "parents",
    "places", "moments", "woven", "pages", "margin", "chapters", "ending", "fires", "number"]));

function faults(issue: Issue, path: readonly PropertyKey[]): string[] {
  switch (issue._tag) {
    case "Pointer": return faults(issue.issue, [...path, ...issue.path]);
    case "Filter": case "Encoding": return faults(issue.issue, path);
    case "Composite": return issue.issues.flatMap(inner => faults(inner, path));
    case "AnyOf": if (issue.issues.length) return issue.issues.flatMap(inner => faults(inner, path));
  }
  const at = path.map(key => typeof key === "number" ? `[${key}]` : typeof key === "string" && FIELDS.has(key) ? `.${key}` : ".…").join("");
  return [`${at.replace(/^\./, "") || "the reply"} (${issue._tag})`];
}

export const mismatch = (issue: Issue): string => [...new Set(faults(issue, []))].slice(0, 4).join(", ");
