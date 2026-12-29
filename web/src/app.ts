import { $ } from "./dom.ts";
import { drawRings } from "./rings.ts";
import { surveyPage } from "./terrain.ts";
import { data, here, mine, snapshot, accept, saveLesson } from "./session.ts";
import { Conversation } from "./conversation.ts";
import { createDialogue } from "./dialogue.ts";
import { createMap } from "./map.ts";
import { initSound } from "./sound.ts";
import { initBook } from "./book.ts";
import { initWish } from "./wish.ts";
import { renderCampsite } from "./campsite.ts";
import { showNews } from "./news.ts";
import type { Forest } from "./contract.ts";
import type { Dialogue } from "./dialogue.ts";

const conversation = new Conversation(draft => saveLesson(data?.mark, draft));
const map = createMap({
  conversation, refresh, invalidate,
  enter: title => dialogue.act("enter", title, "map"),
  follow: light => dialogue.act("follow", light, "map"),
  preview: words => dialogue.act("preview", words, "map"),
  tell: line => dialogue.tell(line)
});
const dialogue: Dialogue = createDialogue(conversation, map, {refresh, entered});
initBook(conversation, dialogue);
initSound(() => ({over:data?.over, hearth:map.near ? mine() : map.selectedPlace()}));

// Keep names that collide with the health check or file paths in the fragment, so the server serves the game.
const addressed = (() => {
  if (location.pathname === "/") return new URLSearchParams(location.hash.slice(1)).get("campsite");
  try { return decodeURIComponent(location.pathname.slice(1)); } catch { return ""; }
})();
function address(title: string | undefined) {
  if (!title) return;
  const name = encodeURIComponent(title);
  const path = title === "healthz" || /\/|\.\w{1,5}$/.test(title)
    ? `/${location.search}#campsite=${name}` : `/${name}${location.search}`;
  if (location.pathname + location.search + location.hash !== path) history.replaceState(null, "", path);
}

// A successful entry may outlive a failed or superseded first poll. Wait for
// the new campsite before enabling the form or offering another entry.
let arrival: { readonly returning: boolean; readonly chosen: boolean } | null = null;
async function entered(returning: boolean, chosen: boolean) {
  map.resetLookup();
  arrival = {returning, chosen};
  await refresh();
  if (arrival) dialogue.tell("I’m looking for the campsite…");
}

// An action or search can supersede a slow background poll. Only the newest
// request may repaint the forest or schedule the next check for completion.
let active: object | null = null, timer: ReturnType<typeof setTimeout> | undefined, failures = 0;
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    if (!conversation.building) clearTimeout(timer);
  } else refresh();
});
function invalidate() {
  active = null;
  clearTimeout(timer);
  if (!document.hidden || conversation.building) {
    timer = setTimeout(refresh, conversation.building && !failures ? 400 : 1500);
  }
}

async function refresh(find = ""): Promise<Forest | undefined> {
  const query = map.query(find);
  if (!query) return;
  clearTimeout(timer);
  const request = active = {};
  try {
    const now = await snapshot({...query, issue:conversation.issueId});
    if (request !== active) return;
    if (!now) {
      if (conversation.castingPreview) {
        conversation.clearCastingPreview();
        if (data) renderCampsite(data, map.near);
      }
      failures++;
      if (!data || failures >= 2) {
        $("connection").hidden = false;
        $("send").disabled = true;
      }
      return;
    }
    failures = 0;
    $("connection").hidden = true;
    const was = data;
    accept(now);
    await render(now, was);
    $("send").disabled = conversation.busy;
    return now;
  } finally {
    if (request === active) invalidate();
  }
}

async function render(now: Forest, was: Forest | null) {
  const book = $("book");
  drawRings(now, !now.you && !now.over);
  $("folio").hidden = !now.you;
  if (book.open && (was?.over?.score !== now.over?.score || !now.you)) book.close();
  const ending = now.over;
  const changed = !!now.over !== !!was?.over;
  const staying = !ending && !!now.you && !arrival && now.mark === was?.mark;
  // Settle the turn before painting, so a refused or superseded cast cannot
  // cover the shared snapshot that tells us its outcome.
  const receipt = now.receipt || now.last;
  const finished = staying && conversation.complete(receipt, now.last);
  // Color the arrival only when the cast is still the latest change here.
  const spell = finished && finished.sprig && now.last?.id === receipt?.id ? finished.sprig : undefined;
  const drawing = conversation.castingPreview || conversation.prompt;
  renderCampsite(now, map.near, staying ? drawing : undefined, spell);
  if (ending && (arrival || changed)) {
    map.resetLookup();
    conversation.reset(true);
    if (was) await map.burn();
    else map.look(false);
    dialogue.panel();
    dialogue.tell(epitaph(now));
  }
  map.render();
  address(mine()?.title);
  if (!ending && now.you) {
    if (!staying) {
      conversation.reset();
      dialogue.greet(arrival?.returning ?? true, arrival?.chosen);
    } else dialogue.update(was, finished);
  } else if (!ending && (arrival || !was || was.you || changed)) {
    conversation.reset(true);
    dialogue.panel();
    map.look(true);
    // A bookmark outlives its campsite when the forest regrows, or starts over with nothing remembered.
    dialogue.tell(here
      ? `The trees are young again. ${now.remembers ? "I still know the old words. " : ""}Where shall we meet?`
      : ORIGIN);
  }
  arrival = null;
  showNews(map, conversation, dialogue);
}

// What a visitor reads before the forest has a name from them.
const ORIGIN = "Sparks fly…\nIdeas remember.\nName a new campsite or join one you know.";

// The end of a forest, measured against the longest any has stood.
function epitaph({over, record, past}: Forest) {
  // The first forest has nothing to measure against.
  if (!over || !record || past.length < 2) return over?.line ?? "";
  return over.line + (over.score.startsWith(`Stood ${record},`)
    ? "\nNo forest has stood longer."
    : `\nThe longest any forest has stood is ${record}.`);
}

refresh().then(() => {
  if (addressed && !data?.over && addressed.toLowerCase() !== mine()?.title?.toLowerCase()) dialogue.act("enter", addressed, "map");
});
surveyPage();
initWish();
