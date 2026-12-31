// Every browser journey, in order, against the production image. Each forest is
// a disposable container. Name journeys to run fewer: node test/journeys.ts sound
// Or walk one share of them: node test/journeys.ts --part=1/3
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import path from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { part } from "./part.ts";
import { run } from "./run.ts";

const root = path.resolve(import.meta.dirname, "..");
const image = process.env.SPARK_TEST_IMAGE || "spark-forest:2.4.0";
const docker = (...args: string[]) => execFileSync("docker", args, {encoding:"utf8"}).trim();

async function answers(url: string) {
  for (let tries = 0; tries < 90; tries++) {
    const response = await fetch(url, {signal:AbortSignal.timeout(2000)}).catch(() => null);
    await response?.body?.cancel();
    if (response?.ok) return;
    await delay(1000);
  }
  throw Error(`${url} never answered`);
}

// The image as it ships, with its own files and a save in RAM.
async function packaged(env: readonly string[], visit: (url: string) => Promise<void>) {
  const id = docker("run", "--pull=never", "--rm", "-d", "--platform", "linux/amd64", "--tmpfs", "/forest/state",
    "-p", "127.0.0.1::8787", ...env.flatMap(pair => ["-e", pair]), image);
  try {
    const url = "http://" + docker("port", id, "8787/tcp");
    await answers(url + "/healthz");
    await visit(url);
  } finally {
    docker("stop", id);
  }
}

const here = {cwd:root, env:{...process.env, SPARK_TEST_IMAGE:image}};
const node = (script: string, ...args: string[]) => run(process.execPath, [script, ...args], here);
const startup = (url: string, mode: string) => run("python3", ["-B", "scripts/check_startup.py", url, "--mode", mode], here);

const journeys: Record<string, () => Promise<void>> = {
  "startup and private wishes": () => packaged([], async url => {
    await startup(url, "regular");
    await node("test/wishes.ts", url);
  }),
  "rendering and layout": () => node("test/rendering.ts"),
  "the way in": () => node("test/opening.ts"),
  "arrival and map taps": () => node("test/arrival.ts"),
  "following a fire": () => node("test/follow.ts"),
  "packaged field study": () => packaged(["SPARK_STUDY=1"], url => startup(url, "study")),
  "painted campsite and SVG fallback": async () => {
    const study = spawn("python3", ["-Bu", "test/visual/preview.py"], {cwd:root, stdio:"ignore"});
    try {
      await answers("http://127.0.0.1:8797/study");
      await node("test/visual/check.ts");
    } finally {
      study.kill();
    }
  },
  "return and tending": () => node(".agents/skills/spark-forest/scripts/check_return.ts"),
  "discovery by name": () => node("test/discovery-study.ts"),
  "sound": () => node("test/sound.ts"),
  "blocked trial": () => node("test/blocked-trial.ts"),
  "three browser engines": () => node("test/browsers.ts"),
};

const asked = process.argv.slice(2);
const chosen = asked.length === 1 && asked[0]!.startsWith("--part=") ? part(Object.keys(journeys), asked[0]!.slice("--part=".length)) : asked;
for (const name of chosen) assert.ok(name in journeys, `Unknown journey “${name}”. Choose from: ${Object.keys(journeys).join(", ")}.`);
const failed: string[] = [], walked: string[] = [];
for (const [name, journey] of Object.entries(journeys)) {
  if (chosen.length && !chosen.includes(name)) continue;
  walked.push(name);
  const began = Date.now();
  try {
    await journey();
    console.log(`ok    ${name} (${Math.round((Date.now() - began) / 1000)}s)`);
  } catch (error) {
    failed.push(name);
    console.log(`FAIL  ${name}: ${error instanceof Error ? error.message : error}`);
  }
}
// Every journey asked for was walked.
assert.equal(walked.length, new Set(chosen).size || Object.keys(journeys).length);
console.log(`${walked.length - failed.length} of ${walked.length} journeys passed.`);
if (failed.length) {
  console.log(`Failed: ${failed.join(", ")}`);
  process.exitCode = 1;
}
