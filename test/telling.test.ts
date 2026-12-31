import assert from "node:assert/strict";
import test from "node:test";
import { prose } from "../web/src/telling.ts";

test("one speaker's actions join into a sentence, whatever their name holds", () => {
  for (const who of ["Wren", "Mr. Fern", "Mr. Fern (an agent)"]) {
    assert.equal(prose(`${who} sparked the fire. ${who} put out the fire.`, who),
      `${who} sparked the fire and put out the fire.`);
    assert.equal(prose(`${who} put out the fire.`, who, true), "They put out the fire.");
  }
});

test("what follows the actions is told as it was", () => {
  const sky = "The sky answered “dewbell”, spoken at St. Moss, Birch and Fern.";
  assert.equal(prose(`Mr. Fern put out the fire. The lichen turned gold. ${sky}`, "Mr. Fern"),
    `Mr. Fern put out the fire. The lichen turned gold. ${sky}`);
  assert.equal(prose("The lichen turned gold.", "Wren"), "The lichen turned gold.");
});
