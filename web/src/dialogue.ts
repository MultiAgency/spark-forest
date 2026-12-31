import { $ } from "./dom.ts";
import { createControls, fireLine } from "./controls.ts";
import { celebrate, clearSparks, flickerLichen, recall } from "./effects.ts";
import { rememberSpell } from "./campsite.ts";
import { sprig } from "./art.ts";
import { goingBy } from "./opening.ts";
import { goBy } from "./visitor.ts";
import { data, mine, post, arrive, loadLesson, noteOwnTurn, ownTurn } from "./session.ts";
import { sound } from "./sound.ts";
import { type Action, type Conversation, type Lesson, type Prompt, type Settled, type Source } from "./conversation.ts";
import type { Campsite, Forest, Proposal, Sprig, Trace } from "./contract.ts";
import type { ForestMap } from "./map.ts";

export type Dialogue = ReturnType<typeof createDialogue>;
type Forester = {
  readonly refresh: (find?: string) => Promise<Forest | undefined>;
  readonly entered: (returning: boolean) => Promise<void>;
};
const lesson = (p: Prompt): Lesson | null => p.mode === "name" || p.mode === "teach" ? p : null;

// A return belongs to the place. Anyone could have left these things here.
function homecoming(c: Campsite) {
  if (c.sparks) return "Sparks are drifting out past the fire pit.";
  if (c.aurora) return "Look up. The sky is dancing.";
  return "The fire’s warm. Come sit with me.";
}

export function createDialogue(conversation: Conversation, map: ForestMap, {refresh, entered}: Forester) {
  const {panel, pending, updateInput, escape} = createControls(
    conversation, map, {act, tell, approve, dismiss}
  );
  let describedFire: Campsite["fire"] | undefined = null, arrivalTrace: Trace | null | undefined = null;
  function tell(line: string, seed?: Sprig | null, trace: Trace | null | undefined = null) {
    clearSparks();
    arrivalTrace = trace;
    describedFire = null;
    const reply = $("line");
    reply.textContent = line;
    if (seed) {
      reply.insertAdjacentHTML("afterbegin",sprig(seed));
      recall(seed, map.near ? mine() : null, conversation.prompt);
    }
    reply.scrollTop = 0;
  }

  function approve(proposal: Proposal | undefined) {
    const p = conversation.prompt;
    if (conversation.canApprove && p.mode === "confirm" && p.proposal === proposal) {
      return act("confirm", "", "button");
    }
  }

  function dismiss() {
    conversation.dismiss();
    tell("I’ll be here.");
    panel();
  }

  function draftLine(prompt: Lesson) {
    if (prompt.mode === "name") return prompt.definition
      ? `What shall we call “${prompt.definition}”?`
      : "What shall we call your spell?";
    return `You were teaching me “${prompt.question.words}”. You can edit the meaning before review.`;
  }

  async function act(action: Action, text?: string, source?: Source, options: { readonly lookup?: string } = {}): Promise<unknown> {
    // Taking a path by its name, or following a light to its fire. Either way the visitor arrives somewhere.
    const arriving = action === "enter" || action === "follow";
    if (!data || !$("connection").hidden || map.burning || (!arriving && (!data.you || data.over))) return;
    const fromButton = document.activeElement?.matches("button:focus-visible");
    const request = conversation.begin(action, text, source);
    if (!request) return;
    // A name is kept only once the forest has accepted it on the way in.
    const visitor = arriving ? goingBy() : null;
    // A spot chosen on the forest is where a new campsite is made. It stays chosen until one is.
    // A light leads to a fire that is already there, so it never carries a spot.
    const spot = action === "enter" ? map.pick : null;
    pending();
    if (!map.near) map.look(true);
    const reply = await post(action, request.text, {...request.extra, ...(spot && {spot}), ...(visitor !== null && {visitor})});
    if (!conversation.receive(request, reply)) return;
    if ("issue" in reply && reply.issue) noteOwnTurn(reply.issue);
    if (fromButton && document.activeElement === document.body) $("line").focus({preventScroll:true});
    if ("lookup" in reply && reply.lookup && options.lookup) {
      panel();
      return map.findPlace(options.lookup);
    }
    if ("mark" in reply) {
      if (visitor !== null) goBy(visitor);
      map.dropPick();
      const returning = arrive(reply.mark) || reply.mark === data.mark;
      $("text").blur();
      pending();
      await entered(returning);
      // With a keyboard to hand, a visitor arrives ready to speak. On a phone that would cover the campsite with
      // keys, so there the spirit's words are where they are.
      if (document.activeElement === document.body) (!matchMedia("(hover:hover)").matches ? $("line") : $("form").hidden ? $("pit") : $("text")).focus({preventScroll:true});
      return;
    }
    if (reply.failed) {
      tell(reply.reply);
      panel();
      return;
    }

    const prompt = conversation.prompt, draft = lesson(prompt);
    // A name was all that was missing: go straight on to reviewing what it means.
    if (action === "invent" && reply.ask && draft?.value) return act("teach", draft.value);
    if (reply.name_needed && action !== "invent" && draft?.definition && !reply.unnamed) {
      tell("I kept your meaning. " + reply.reply);
    } else if (draft && reply.stale && draft.mode === "name") {
      tell(draftLine(draft));
    } else {
      // A cast gets its flower with the settled effect, never twice.
      tell(reply.reply || "", reply.issue ? null : reply.sprig, reply.arrival);
    }
    panel();
    // A borrowed reading starts at the words, before any action. Leave
    // keyboard focus in place when the player asked by typing.
    if (action === "preview" && prompt.mode === "preview" && map.near &&
        !document.querySelector("dialog[open]")) $("line").focus({preventScroll:true});
    if (reply.learned) celebrate(reply.sprig, !!reply.issue);
    const here = mine();
    if (reply.flicker && here && map.near) flickerLichen(here, reply.flicker);
    if (action === "listen") describedFire = mine()?.fire;
    await refresh();
  }

  // A held Enter must not submit the next turn when the spirit replies.
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !e.repeat && !e.isComposing && !e.defaultPrevented &&
        map.near && !document.querySelector("dialog[open]") && escape()) {
      e.preventDefault();
      $("text").focus();
      return;
    }
    if (e.key !== "Enter" || e.isComposing) return;
    if (e.repeat) e.preventDefault();
    else if (e.target === $("text")) {
      e.preventDefault();
      $("form").requestSubmit();
    }
  });

  $("form").onsubmit = event => {
    event.preventDefault();
    const command = conversation.submit(data?.phrases);
    if (!command) {
      return;
    }
    if (command.action === "dismiss") return dismiss();
    if (command.action === "edit") {
      conversation.edit();
      tell("What should I do differently?");
      panel();
      $("text").focus();
      return;
    }
    if (command.action === "confirm") return act("confirm");
    const {action, text} = command;
    if (text && [...text].length > 200) {
      if (conversation.prompt.mode === "confirm") {
        conversation.edit();
        panel();
      }
      tell("Please shorten that to 200 characters or fewer.");
      return;
    }
    if (action === "invent" && [...text].length > 60) {
      tell("Choose a spell name up to 60 characters.");
      return;
    }
    if (action === "find") return act("say", conversation.prompt.value, "lookup", {lookup:text});
    return act(action, text);
  };

  function greet(again = false) {
    const c = mine(), resumed = data && conversation.resumeLesson(data.mark, loadLesson(data.mark)) && lesson(conversation.prompt);
    if (!c || !data) return;
    if (resumed) {
      tell(draftLine(resumed));
    } else if (!c.fire) {
      tell("");
    } else {
      const memory = data.arrival_memory;
      const welcome = again ? `Welcome back to ${c.title}. ${homecoming(c)}` : "";
      if (memory?.words && memory.mark === c.mark && memory.change) {
        // This browser's own turn: the visitor is told what they did, not what “Someone” did.
        const yours = ownTurn(Number(memory.trace.slice(0, memory.trace.indexOf(":"))));
        const you = (line: string) => yours && line.startsWith(memory.who+" ") ? "You"+line.slice(memory.who.length) : line;
        const note = again && memory.woven && you(memory.woven) ||
          `${you(memory.change)} I remember the words ${yours ? "you" : "they"} used.`;
        tell(again ? `${welcome} ${note}` : `${note} ${memory.conditions ?? c.look}`, null, memory.trace);
        if (map.near) rememberSpell(memory.sprig, memory.trace.slice(memory.trace.indexOf(":")+1));
      } else if (again) {
        tell(welcome);
      } else {
        tell(`${c.look.replace(". ", ".\n")}\nWhat shall we do?`);
      }
      if (again || arrivalTrace) describedFire = c.fire;
    }
    // Naming a campsite, or coming back to one, is the way in. The map is one tap away.
    panel(); map.look(true);
  }

  function update(was: Forest | null, finished: Settled | null | false) {
    const c = mine(), prior = was?.campsites.find(o => o.name === data?.you);
    if (!c || !data) return;
    const {mode} = conversation.prompt;
    conversation.forgetStaleAttribution(data.arrival_memory?.trace);
    $("job").textContent = fireLine(c, conversation.prompt);
    updateInput();
    if (finished) {
      if (finished.flicker && map.near) flickerLichen(c, finished.flicker);
      tell(finished.line, finished.sprig);
      if (finished.spell) {
        const name = document.createElement("strong");
        name.textContent = (finished.learned ? "I learned " : "") + `“${finished.spell}”`;
        $("line").prepend(name);
        // The word, what it means, and then what it did here this time.
        if (finished.meaning) {
          const meaning = document.createElement("span");
          meaning.className = "meaning";
          meaning.textContent = finished.meaning;
          name.after(meaning);
        }
        sound?.spell(finished.sprig);
      }
      panel();
      return;
    }
    if (!prior) return;
    const changed = prior.fire !== c.fire;
    if (changed && conversation.fireChanged()) {
      tell("The fire has changed. Ask me again.");
      panel();
      return;
    }
    if (mode !== "say" || conversation.busy) return;
    const newTurn = was?.last?.id !== data.last?.id || was?.last?.status !== data.last?.status;
    if (newTurn && data.last?.change && conversation.idle) {
      tell(data.last.change);
    } else if (changed && !c.fire && !newTurn) {
      // It went out between two looks. Whatever was being said about it is over, and nobody is there to say more.
      tell("The fire has gone out.");
    } else if (changed && prior.fire &&
        (describedFire === prior.fire || $("line").textContent === was?.last?.line || $("line").textContent?.endsWith(prior.look))) {
      tell(c.look);
    } else if (arrivalTrace && arrivalTrace !== data.arrival_memory?.trace) {
      // A withdrawal, or the fading of what it described, can erase the trace while we're still here.
      // Never introduce a second memory on a background poll.
      tell(c.look);
    }
    if (changed || newTurn) panel();
  }

  return {act, tell, greet, panel, update};
}
