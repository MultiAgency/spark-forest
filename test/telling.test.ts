import assert from "node:assert/strict";
import test from "node:test";
import { prose } from "../web/src/telling.ts";

test("one speaker's actions join into a sentence, whatever their name holds", () => {
  for (const who of ["Wren", "Mr. Fern", "Mr. Fern (an agent)"]) {
    assert.equal(prose(`${who} added kindling. ${who} sparked the fire. ${who} added a log.`, who),
      `${who} added kindling, sparked the fire, and added a log.`);
    assert.equal(prose(`${who} added a log.`, who, true), "They added a log.");
  }
});

test("what follows the actions is told as it was", () => {
  const sky = "The sky answered “dewbell”, spoken at St. Moss, Birch and Fern.";
  assert.equal(prose(`Mr. Fern added a log. The lichen turned gold. ${sky}`, "Mr. Fern"),
    `Mr. Fern added a log. The lichen turned gold. ${sky}`);
  assert.equal(prose("The lichen turned gold.", "Wren"), "The lichen turned gold.");
});
