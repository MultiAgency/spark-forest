// Whether the kept corpus is what the keeper says now, given every kind of reply
// a whole replay heard. A replay divided between machines writes down what each
// part heard, and this reads the parts together:
//   node test/replay/corpus.ts heard-1.json heard-2.json …
import fs from "node:fs";
import path from "node:path";
import { filed, type Heard } from "../contracts/shapes.ts";

export const where = path.join(import.meta.dirname, "../contracts/corpus.json");

/** Kinds of reply the corpus lacks, and kinds it holds that were not heard. */
export function compare(heard: Iterable<string>) {
  const now = new Set(heard), kept = new Set((JSON.parse(fs.readFileSync(where, "utf8")) as Heard[]).map(filed));
  return {fresh:[...now].filter(key => !kept.has(key)), gone:[...kept].filter(key => !now.has(key))};
}

export function complain(fresh: readonly string[], gone: readonly string[]): void {
  console.error(`test/contracts/corpus.json is out of date: the keeper gave ${fresh.length} kinds of reply it does not hold` +
    ` and no longer gives ${gone.length} that it does.\n  Review the change, then renew it with: node test/replay/replay.ts --corpus`);
  for (const key of [...fresh.map(key => "+ " + key), ...gone.map(key => "- " + key)].slice(0, 12)) console.error("  " + key.slice(0, 160));
}

if (import.meta.main) {
  const files = process.argv.slice(2);
  if (!files.length) throw Error("Name the files each part of the replay wrote.");
  const {fresh, gone} = compare(files.flatMap(file => JSON.parse(fs.readFileSync(file, "utf8")) as string[]));
  if (fresh.length || gone.length) { complain(fresh, gone); process.exitCode = 1; }
  else console.log("The corpus holds every kind of reply the keeper gave, and no other.");
}
