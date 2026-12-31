// Shared browser actions. Interrupted-turn tests need to submit without waiting for a reply.
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import fs from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import type { Page } from "playwright";
import type { Mode } from "../web/src/conversation.ts";

// What a script may ask of its forest. Every part is optional.
export interface ForestOptions {
  // Python run after the game is imported and its clock replaced.
  readonly setup?: string;
  // Environment for the server, beside PORT.
  readonly env?: Readonly<Record<string, string>>;
  // Words the forest already knows, and what each means, as if someone had taught them long ago.
  readonly words?: Readonly<Record<string, string>>;
  // The Python statement that starts serving.
  readonly serve?: string;
  // Keep the save on disk, so restart() finds it again.
  readonly disk?: boolean;
}

// The running forest, as a script holds it.
export interface ForestHandle {
  readonly url: string;
  readonly dir: string;
  readonly advance: (seconds: number) => void;
  readonly restart: () => Promise<void>;
  readonly running: () => boolean;
  readonly inspect: (code: string) => string;
}

export type Play = (forest: ForestHandle) => Promise<void>;
export type Shoot = (page: Page, name: string) => Promise<Buffer | void>;

// A visitor the spirit has already met. Only a first-arrival check begins as a stranger.
export async function acquainted(visitor: Pick<Page, "addInitScript">): Promise<void> {
  await visitor.addInitScript(() => {
    // The spirit has come out for this visitor, and their spellbook has turned up.
    try {
      localStorage.setItem("spark-met", "true");
      localStorage.setItem("spark-deeds", '["lit","kept","home"]');
      // They came in without giving a name, unless they have given one since.
      if (localStorage.getItem("spark-visitor") === null) localStorage.setItem("spark-visitor", '""');
    } catch { /* A visit without storage stays a stranger. */ }
  });
}

// Come in as a newcomer does: past the cover, and past the question of a name, with or without an answer.
export async function comeIn(page: Page, name = ""): Promise<void> {
  await page.locator("#play").click();
  if (name) await page.fill("#visitor", name);
  await page.locator(name ? "#goOn" : "#skip").click();
}

export function ready(page: Page, mode?: Mode): Promise<void> {
  const selector = '#form[aria-busy="false"]' + (mode ? `[data-mode="${mode}"]` : "");
  return page.locator(selector).waitFor({state:"attached"});
}

export async function submit(page: Page, text: string): Promise<void> {
  // Before a campsite's first fire there is nowhere to write: its dead campfire is the spark.
  if (text === "spark" && await page.locator("#form").isHidden()) return page.locator("#pit").click();
  await page.fill("#text", text);
  await page.press("#text", "Enter");
}

export async function speak(page: Page, text: string, mode: Mode="say"): Promise<string> {
  await submit(page, text);
  try {
    await ready(page, mode);
  } catch (cause) {
    throw new Error(`Expected ${mode}. Spirit replied “${await page.innerText("#line")}”`, {cause});
  }
  return page.innerText("#line");
}

// Say words the spirit has not been taught, and come to teaching them. By a fire it offers putting that out as the
// meaning first, and Edit turns that into a lesson to write.
export async function unfamiliar(page: Page, words: string): Promise<void> {
  await submit(page, words);
  await page.locator('#form[aria-busy="false"]:is([data-mode="teach"], [data-mode="confirm"])').waitFor();
  if (await page.locator('#form[data-mode="confirm"]').count()) await speak(page, "Edit", "teach");
}

// Wait for something the page's own modules know. waitForFunction takes an async function's promise for a yes and
// waits for nothing, so anything that must import is asked again from here.
export async function until<A>(page: Page, holds: (arg: A) => Promise<boolean>, arg: A, what: string): Promise<void> {
  for (const end = Date.now() + 15000; Date.now() < end; await delay(50)) {
    if (await (page.evaluate as (ask: typeof holds, arg: A) => Promise<boolean>).call(page, holds, arg)) return;
  }
  assert.fail(`Never came about: ${what}`);
}

// Only words act. A journey about something else starts where these have already been made.
export const WORDS = {hush:"put out the fire", frost:"turn silver", acorn:"turn copper"};

// One word lights a fire. Returns what the spirit said to it.
export function light(page: Page): Promise<string> {
  return speak(page, "spark");
}

// Take a path, then go down from the forest into its campsite.
export async function arrive(page: Page, title: string): Promise<void> {
  await submit(page, title);
  await ready(page, "say");
}

const docker = (...args: string[]) => execFileSync("docker", args, {encoding:"utf8"}).trim();
const root = path.resolve(import.meta.dirname, "..");
const image = process.env.SPARK_TEST_IMAGE || "spark-forest:2.4.0";

// Copy only the game. The host controls its clock, and the save lives in RAM.
// With disk, the save lives in the temporary directory instead and survives
// restart(), which stops the server and starts another on the same port.
export async function withForest({setup="", env={}, words={}, serve="server.serve()", disk=false}: ForestOptions, play: Play): Promise<void> {
  const dir = fs.mkdtempSync(path.join(tmpdir(), "spark-play-"));
  // Named by its directory, so it can be found and removed even if Docker never got it going.
  const id = path.basename(dir);
  let url!: string, now = 1700000000;
  function advance(seconds: number) {
    now += seconds;
    fs.writeFileSync(path.join(dir,"next"), String(now));
    fs.renameSync(path.join(dir,"next"), path.join(dir,"clock"));
  }
  const running = () => !!docker("ps","-q","--filter",`name=^${id}$`);
  // The container outlives its server until here, so a server that dies can still say why.
  function end() {
    if (running()) docker("stop",id);
    docker("rm","-f",id);
  }
  async function start(port="") {
    const fixture = `
import server, game, actions, world, json, time, types, pathlib
game.time = actions.time = world.time = types.SimpleNamespace(
    time=lambda: float(pathlib.Path("clock").read_text()), sleep=time.sleep)
import chronicle
for word, meaning in json.loads(${JSON.stringify(JSON.stringify(words))}).items():
    if any(row["form"] == word + " at {P}" for row in game.SPARK.known()): continue
    assert game.SPARK.confirm(word + " at {P}", [step + " at {P}" for step in meaning.split(", then ")], "long ago")
    chronicle.remember(game.WORLD, dict(ref="long ago", name="long ago"), word + " at {P}", word, meaning, {}, None, False)
${setup}
${serve}
`;
    docker("run","--pull=never","-d","--name",id,"--platform","linux/amd64",
      "-p",`127.0.0.1:${port}:8787`,"-v",dir+":/forest:ro",
      ...(disk ? ["-v",path.join(dir,"state")+":/forest/state"] : ["--tmpfs","/forest/state"]),"-w","/forest",
      "-e","PORT=8787", ...Object.entries(env).flatMap(([k,v]) => ["-e",k+"="+v]),
      ...(process.env.SPARK_TEST_DATA ? ["-e","MK_DATA_DIR="+process.env.SPARK_TEST_DATA] : []),
      image, "python","-Bu","-c",fixture);
    const failed = () => Error(`Test forest failed to start\n${spawnSync("docker", ["logs","--tail","20",id], {encoding:"utf8"}).stderr}`);
    // A container that has already ended has no port to give.
    const address = docker("port", id, "8787/tcp");
    if (!/^127\.0\.0\.1:\d+$/.test(address)) throw failed();
    url = "http://" + address;
    for (let tries=0; ; tries++) {
      const response = await fetch(url+"/healthz", {signal:AbortSignal.timeout(2000)}).catch(()=>null);
      await response?.body?.cancel();
      if (response?.ok) break;
      if (tries>=90 || !running()) throw failed();
      await delay(1000);
    }
  }
  async function restart() {
    assert(disk, "Only a forest saved to disk can restart");
    end();
    await start(new URL(url).port);
  }
  try {
    for (const file of fs.readdirSync(root).filter(f => f.endsWith(".py") || f === "colours.json"))
      fs.copyFileSync(path.join(root,file), path.join(dir,file));
    fs.cpSync(path.join(root,"web"), path.join(dir,"web"), {recursive:true});
    fs.mkdirSync(path.join(dir,"state"));
    advance(0);
    await start();
    execFileSync("python3", ["-B","scripts/check_startup.py",url,"--mode","regular"], {cwd:root});
    await play({url, dir, advance, restart, running, inspect: code => docker("exec",id,"python","-B","-c",code)});
  } finally {
    try {
      end();
      // On Linux a save on disk belongs to the server's user, so the image removes it.
      if (disk) docker("run","--pull=never","--rm","--platform","linux/amd64","-v",dir+":/forest",image,"rm","-rf","/forest/state");
    } finally {
      fs.rmSync(dir, {recursive:true,force:true,maxRetries:5,retryDelay:200});
    }
  }
}

// Screenshots go only to a new directory at an absolute path. A URL or a mistyped
// path then fails before anything is written beside the code.
export function shots(out: string | undefined): Shoot {
  if (!out) return async () => {};
  assert(path.isAbsolute(out), "Pass the screenshot directory as an absolute path");
  fs.mkdirSync(out);
  return (page, name) => page.screenshot({path:path.join(out, name+".png")});
}
