// Exercise real user activation and the Web Audio graph in a disposable forest.
import assert from "node:assert/strict";
import { chromium, type Browser, type Page } from "playwright";
import { acquainted, arrive, light, ready, speak, unfamiliar, withForest } from "./browser.ts";
import type { ForestHandle } from "./browser.ts";

// One envelope scheduled on a voice, and how long its tail lasts.
type Note = { hz: number; peak: number; time: number; ms?: number };
type Voice = OscillatorNode | BiquadFilterNode;
// Both overloads of connect in one signature, as the wrapper passes them on.
type Connect = { connect(this: AudioNode, destination: AudioNode | AudioParam, ...args: number[]): AudioNode }["connect"];

// What observeAudio and signal hang on the page. Its scripts read them bare.
declare global {
  var contexts: AudioContext[];
  var tones: Note[];
  var crackles: Note[];
  // Unset until signal first finds the page's sound.
  var meter: AnalyserNode;
}

function observeAudio() {
  window.contexts = [];
  window.tones = [];
  window.crackles = [];
  window.AudioContext = class extends AudioContext {
    constructor(...args: ConstructorParameters<typeof AudioContext>) {
      super(...args);
      contexts.push(this);
    }
  };

  // Record the actual envelopes scheduled on each voice, excluding birdsong.
  const voices = new WeakMap<AudioParam, Voice | Note>();
  for (const node of [OscillatorNode, BiquadFilterNode]) {
    const connect: Connect = node.prototype.connect;
    node.prototype.connect = function (this: Voice, destination: AudioNode | AudioParam, ...args: number[]) {
      if (destination instanceof GainNode) voices.set(destination.gain, this);
      return connect.call(this, destination, ...args);
    };
  }
  const attack = AudioParam.prototype.linearRampToValueAtTime;
  AudioParam.prototype.linearRampToValueAtTime = function (peak, time) {
    const source = voices.get(this) as Voice | undefined;
    if (source) {
      const hz = source.frequency.value;
      const note = {hz, peak, time};
      voices.set(this, note);
      if (source instanceof BiquadFilterNode) crackles.push(note);
      else if (hz < 2200) tones.push(note);
    }
    return attack.call(this, peak, time);
  };
  const decay = AudioParam.prototype.exponentialRampToValueAtTime;
  AudioParam.prototype.exponentialRampToValueAtTime = function (value, end) {
    const note = voices.get(this) as Note | undefined;
    if (note) note.ms = Math.round(1000 * (end - note.time) + 5);
    return decay.call(this, value, end);
  };
}

async function signal(p: Page, audible: boolean) {
  // A context can say it is running before its clock has started, and nothing sounds until then.
  await p.waitForFunction(on => { const last = contexts.at(-1); return last?.state === (on ? "running" : "closed") && (!on || last.currentTime > 0); }, audible);
  const {peaks, clock} = await p.evaluate(async () => {
    const {sound} = await import("/sound.mjs");
    if (sound && window.meter?.context !== sound.ctx) {
      window.meter = sound.ctx.createAnalyser();
      sound.master.connect(meter); // No second connection to the speakers.
    }
    meter.fftSize = 512;
    const samples = new Float32Array(meter.fftSize), peaks: number[] = [];
    // Read only if the check fails: whether the audio clock ran while the meter listened.
    const reading = () => ({state:meter.context.state, audio:meter.context.currentTime, wall:performance.now()});
    const began = reading();
    for (let i=0; i<8; i++) {
      await new Promise(resolve => setTimeout(resolve, 40));
      meter.getFloatTimeDomainData(samples);
      peaks.push(Math.max(...samples.map(Math.abs)));
    }
    return {peaks, clock:{began, ended:reading(), contexts:contexts.map(context => context.state)}};
  });
  const heard = `. Audio clock ${clock.began.audio.toFixed(3)} s to ${clock.ended.audio.toFixed(3)} s over ${
    Math.round(clock.ended.wall - clock.began.wall)} ms, ${clock.began.state} to ${clock.ended.state}; contexts ${
    clock.contexts.join(", ")}; peaks ${peaks.join(", ")}`;
  if (audible) assert(peaks.some(value => value > 0), "Silent master" + heard);
  else assert(peaks.every(value => value === 0), "Audio survived mute" + heard);
}

const notes = (p: Page) => p.evaluate(() => tones.splice(0));
const pitches = (phrase: Note[]) => phrase.map(note => note.hz);
// Each submitted line has its own two-note rise before any lesson audio.
async function afterSubmissions(p: Page, count = 1) {
  const heard = await notes(p);
  for (let i = 0; i < count; i++) {
    assert.deepEqual(heard.splice(0,2).map(({hz,ms}) => [hz,ms]), [[523,320],[784,420]]);
  }
  return heard;
}

async function ending(p: Page, phrase: Note[]) {
  assert.equal(phrase.length, 8, "Expected exactly one four-note phrase with overtones");
  for (let i = 0; i < phrase.length; i += 2) {
    assert(Math.abs(phrase[i+1]!.hz - phrase[i]!.hz * 2.002) < .001);
    assert.equal(phrase[i+1]!.ms, 280);
  }
  // Sample the fundamental shortly after the last attack, while both tails are audible.
  return p.evaluate(async ({hz, time}) => {
    meter.fftSize = 4096;
    meter.smoothingTimeConstant = 0;
    const ctx = meter.context;
    while (ctx.currentTime < time + .24) {
      if (ctx.state !== "running") throw Error("Audio stopped during the phrase");
      await new Promise(resolve => setTimeout(resolve, 5));
    }
    const bins = new Float32Array(meter.frequencyBinCount);
    meter.getFloatFrequencyData(bins);
    return bins[Math.round(hz * meter.fftSize / ctx.sampleRate)];
  }, phrase[6]!);
}

async function spells(p: Page) {
  // The spirit's own magic wakes only by firelight. Learning and casting are both heard by it.
  await light(p);
  await p.waitForSelector('#scene[data-fire="kindling"]');
  await notes(p);
  await unfamiliar(p,"silver drift");
  await speak(p,"wear silver, then turn blue","confirm");
  await speak(p,"Just remember it");
  const learned = await afterSubmissions(p,4); // Name, Edit, definition, approval.
  const soft = await ending(p, learned);
  assert.equal(learned[6]!.ms, 600);

  await speak(p,"what does silver drift mean?","preview");
  assert.deepEqual(pitches(await afterSubmissions(p)), pitches(learned.slice(0,4)));
  await p.getByRole("button",{name:"Cancel",exact:true}).click();
  assert.deepEqual((await notes(p)).map(({hz,ms}) => [hz,ms]), [[330,90]], "Only the Cancel tap");
  await speak(p,"silver drift");
  const cast = await afterSubmissions(p);
  assert.deepEqual(pitches(cast), pitches(learned));
  assert.equal(cast[6]!.ms, 1150);
  assert(learned[6]!.peak < cast[6]!.peak);
  assert(learned[7]!.peak < cast[7]!.peak);
  const full = await ending(p, cast);
  assert(Number.isFinite(soft) && full! > soft! + 4, "Expected a softer ending at the master: "+[soft,full]);
  console.log("Final note (dB), learned and cast",soft,full);

  await speak(p,"silver drift");
  assert.deepEqual(await afterSubmissions(p), [], "Unchanged cast");
  await speak(p,"dawn drift means silver drift, then turn gold","confirm");
  await speak(p,"Yes, try it");
  const together = await afterSubmissions(p,2);
  assert.equal(together.length, 8);
  assert.equal(together[6]!.ms, cast[6]!.ms);
  assert.equal(together[6]!.peak, cast[6]!.peak);
  assert.deepEqual(pitches(together.slice(0,4)), pitches(learned.slice(0,4)));

  // Already gold from the trial before it, so this one changes nothing.
  await speak(p,"still sky means turn gold","confirm");
  await speak(p,"Yes, try it");
  assert.deepEqual(await afterSubmissions(p,2), [], "Unchanged trial");
  // Even a full supply cannot feed a fire four times in one trial.
  await speak(p,"hungry glow means add log, then add log, then add log, then add log","confirm");
  assert.match(await speak(p,"Yes, try it"), /I learned “.*(?:out of logs|no dry wood)/i);
  assert.deepEqual(await afterSubmissions(p,2), [], "Refused trial");
}

async function hearth(p: Page, advance: ForestHandle["advance"]) {
  // Only a fed fire burns long enough to reach embers.
  await light(p);
  await speak(p,"add log");
  await p.waitForSelector('#scene[data-fire="kindling"]');
  // Force one crackle on each tick for both stages. Reload restores randomness.
  await p.evaluate(() => { Math.random = () => .05; crackles.length = 0; });
  await p.waitForFunction(() => crackles.length);
  const blaze = await p.evaluate(() => crackles[0]!);
  advance(2700);
  await p.waitForSelector('#scene[data-fire="embers"]');
  await p.evaluate(() => { crackles.length = 0; });
  await p.waitForFunction(() => crackles.length);
  const ember = await p.evaluate(() => crackles[0]!);
  assert(ember.peak < blaze.peak && ember.hz < blaze.hz);
}

async function check(browser: Browser, {url, advance}: ForestHandle) {
  const p = await browser.newPage({reducedMotion:"reduce",hasTouch:true});
  await acquainted(p);
  p.setDefaultTimeout(15000);
  const errors: string[] = [];
  p.on("pageerror", error => errors.push(error.message));
  p.on("console", msg => {
    if (msg.type() === "error" || /autoplay|AudioContext|user gesture|not allowed to start/i.test(msg.text()))
      errors.push(msg.text());
  });
  await p.addInitScript(observeAudio);
  const toggle = p.getByRole("button",{name:"Forest sounds"});
  const pressed = async (on: boolean) => assert.equal(await toggle.getAttribute("aria-pressed"),String(on));
  const count = async (n: number) => assert.equal(await p.evaluate(() => contexts.length), n);
  async function reload(on: boolean) {
    await p.reload();
    // The page comes back to the campsite by itself, so the first trusted gesture that restores sound is still unspent.
    await ready(p,"say");
    await pressed(on);
    await count(0);
  }

  await p.goto(url);
  await ready(p,"enter");
  await arrive(p,"Alder");
  await pressed(false);
  await count(0);
  await toggle.click();
  await signal(p,true);
  await notes(p); // Discard the explicit opt-in chime.
  await spells(p);
  await hearth(p, advance);
  await reload(true);
  await p.dispatchEvent("#text","click");
  await count(0);
  await p.tap("#text");
  await signal(p,true);
  await p.keyboard.press("a");
  await count(1);
  assert.deepEqual(await notes(p), [], "Restoring sound should not chime");
  // Playwright keeps background pages visible. Drive the visibility events
  // by hand and check the real context on each transition.
  const visibility = (hidden: boolean) => p.evaluate(value => {
    Object.defineProperty(document,"hidden",{configurable:true,value});
    document.dispatchEvent(new Event("visibilitychange"));
  }, hidden);
  for (let i=0; i<2; i++) {
    await visibility(true);
    await p.waitForFunction(() => contexts[0]!.state === "suspended");
    await visibility(false);
    await signal(p,true);
    await count(1);
    assert.deepEqual(await notes(p), []);
  }

  await reload(true);
  await p.keyboard.press("Tab");
  await signal(p,true);
  await count(1);
  await reload(true);
  await toggle.click(); // First gesture cancels the saved preference without starting audio.
  await pressed(false);
  await p.click("#text");
  await count(0);
  await toggle.press("Space");
  await signal(p,true);
  for (let i=0; i<6; i++) await p.keyboard.press("Space");
  await signal(p,true);
  assert.equal(await p.evaluate(() => contexts.filter(c => c.state !== "closed").length), 1);
  await notes(p);
  await speak(p,"what does silver drift mean?","preview");
  assert.equal((await afterSubmissions(p)).length, 4, "Duplicate preview after rapid toggles");
  await toggle.click();
  await signal(p,false);
  assert.equal(await p.evaluate(() => localStorage.getItem("spark-sound")), "off");
  await reload(false);
  await p.click("#where");
  await p.fill("#query","Moss");
  await p.click("#find");
  await p.click("#visit");
  await ready(p,"say");
  await p.locator("#placard").filter({hasText:"Moss"}).waitFor();
  await speak(p,"silver drift");
  await count(0);
  await pressed(false);

  // Even if storage fills up, a previous opt-in should not survive mute.
  await toggle.click();
  await p.evaluate(() => {
    Storage.prototype.setItem = () => { throw new DOMException("Full","QuotaExceededError"); };
  });
  await toggle.click();
  await reload(false);
  await p.click("#text");
  await count(0);

  await toggle.click();
  await p.addInitScript(() => Object.defineProperty(window,"localStorage",{
    get() { throw new DOMException("Denied", "SecurityError"); }
  }));
  await reload(false);
  await p.click("#text");
  await count(0);
  await toggle.click();
  await signal(p,true);
  await reload(false);
  assert.deepEqual(errors, []);
}

await withForest({setup:'game.enter("Alder")\ngame.enter("Moss")'}, async forest => {
  const browser = await chromium.launch({
    args:["--enable-unsafe-swiftshader","--autoplay-policy=document-user-activation-required"]});
  try { await check(browser, forest); }
  finally { await browser.close(); }
});
