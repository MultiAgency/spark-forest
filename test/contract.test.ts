// The browser's contract, checked against replies the Python application gave.
// The corpus holds one example of every differently shaped reply heard while
// replaying the scenarios: `node test/replay/replay.ts --corpus` renews it.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { execFileSync } from "node:child_process";
import * as Schema from "effect/Schema";
import { Fire, Forest, Hearth, Reply, Terrain } from "../web/src/contract.ts";
import { contract, filed, type Heard } from "./contracts/shapes.ts";

const corpus: Heard[] = JSON.parse(fs.readFileSync(new URL("./contracts/corpus.json", import.meta.url), "utf8"));
const read = (endpoint: string, status = 200) => Schema.decodeUnknownSync(contract({ endpoint, status }));

test("the browser reads the keeper's hearth with and without waiting kindling", () => {
  const snapshots: unknown[][] = JSON.parse(execFileSync("python3", ["-B", "-c",
    "import actions, json; print(json.dumps([actions.hearth(dict(since=1, things=['fire pit'], laid=v), 2) for v in (False, True)]))",
  ], {encoding:"utf8"}));
  const decode = Schema.decodeUnknownSync(Hearth);
  assert.deepEqual(snapshots.map(snapshot => decode(snapshot)[5]), [false, true]);
  const legacy = snapshots[0]!.slice(0, 5);
  assert.deepEqual(decode(legacy), legacy);
  assert.equal(decode([1, "[withdrawn]", 1, 2, 1, false])[1], "[withdrawn]");
  assert.throws(() => decode([1, "unknown", 1, 2, 1, false]));
  assert.throws(() => decode([...legacy, "false"]));
});

test("every reply the forest gave is one the browser can read", () => {
  assert.ok(corpus.length > 50);
  for (const reply of corpus) assert.doesNotThrow(() => read(reply.endpoint, reply.status)(reply.body), filed(reply));
  assert.equal(new Set(corpus.map(filed)).size, corpus.length, "one example of each shape");
});

test("the forest keeps its record across regrowth and one map position per glade", () => {
  const forests = corpus.filter(r => r.endpoint === "forest" && r.status === 200)
    .map(r => Schema.decodeUnknownSync(Forest)(r.body));
  assert.ok(forests.some(f => f.past.length && f.over), "an ending");
  assert.ok(forests.some(f => f.past.length && f.age !== null), "a new forest after loss");
  for (const f of forests) {
    assert.equal(f.record !== null, f.past.length > 0);
    assert.equal(f.standing !== null, f.age !== null);
    assert.equal(f.spots.length, f.glades.length);
    if (f.doused) assert.equal(f.doused.length, f.glades.length);
    assert.deepEqual(f.lights?.map(Boolean), f.glades.map((lit, i) => !f.over && (lit || !!f.doused?.[i])),
      "only fires and fireflies in a living forest can be followed, in map order");
    assert.deepEqual(f.stages?.map(Boolean), f.glades.map(lit => !f.over && lit), "every burning fire says how it burns");
    f.urgencies?.forEach((near, i) => near === null || assert.equal(f.stages![i], "embers", "only embers near the trees"));
  }
});

test("the corpus holds the keeper's refusals as well as its answers", () => {
  const statuses = new Set(corpus.map(reply => reply.status));
  for (const status of [200, 400, 403, 404, 415, 500, 503]) assert.ok(statuses.has(status), String(status));
  assert.ok(corpus.some(reply => reply.status === 200 && (reply.body as { failed?: boolean }).failed), "a refusal given as an answer");
});

test("a refusal is read as a refusal, and an answer is not read as one", () => {
  assert.doesNotThrow(() => read("say", 500)({ reply: "Something went wrong at my end. Try again." }));
  assert.doesNotThrow(() => read("feedback", 415)({ received: false }));
  assert.throws(() => read("say", 503)({ reply: 7 }));
  assert.throws(() => read("say", 503)([]));
  assert.throws(() => read("forest", 200)({ reply: "The forest needs to restart." }));
});

test("the corpus covers each kind of answer", () => {
  const heard = new Set(corpus.map(reply => reply.endpoint));
  for (const endpoint of ["forest", "enter", "say", "command", "teach", "invent", "confirm", "preview", "undo", "name", "listen", "book", "feedback"]) {
    assert.ok(heard.has(endpoint), endpoint);
  }
  const fields = new Set(corpus.flatMap(reply => Object.keys(reply.body as object)));
  const homes = corpus.flatMap(reply => (reply.body as { campsites?: Record<string, unknown>[] }).campsites ?? []);
  assert.ok(homes.some(home => home.fire === null) && homes.some(home => home.fire), "a fire, and none");
  for (const field of ["receipt", "arrival_memory", "memory", "echoes", "question", "proposal", "reading", "hearth",
    "undo", "issue", "stale", "lookup", "name_needed", "provenance", "pages"]) {
    assert.ok(fields.has(field), field);
  }
});

test("a reply of another shape is refused", () => {
  const forest = corpus.find(reply => reply.endpoint === "forest")!.body as Record<string, unknown>;
  const {lights, stages, urgencies, ...older} = forest;
  assert.doesNotThrow(() => read("forest")(older), "older keepers sent no lights and never said how a fire burns");
  assert.throws(() => read("forest")({ ...forest, lights: [true] }));
  assert.throws(() => read("forest")({ ...forest, stages: ["cold"] }));
  assert.throws(() => read("forest")({ ...forest, urgencies: ["near"] }));
  assert.throws(() => read("forest")({ ...forest, campsites: null }));
  assert.throws(() => read("forest")({ ...forest, last: { id: "7" } }));
  assert.throws(() => read("say")({ reply: 3 }));
  assert.throws(() => read("say")({ reply: "", issue: "7" }));
  assert.throws(() => read("feedback")({}));
});

test("the keeper's own question and drawing survive the round trip", () => {
  const asked = { words: "dewbell", mark: "m", request: "r", inventing: false, later: [1] };
  assert.deepEqual(Schema.decodeUnknownSync(Reply)({ reply: "", question: asked }).question, asked);
});

test("the closed sets are the ones the game defines", () => {
  const game = JSON.parse(execFileSync("python3", ["-B", "-c",
    "import json, world; print(json.dumps({'terrain': sorted(world.TERRAIN), 'fire': sorted(world.FIRE_TEXT)}))"],
    { cwd: new URL("..", import.meta.url), encoding: "utf8" }));
  assert.deepEqual([...Terrain.literals].sort(), game.terrain);
  assert.deepEqual([...Fire.literals].sort(), game.fire);
});
