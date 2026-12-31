import { $ } from "./dom.ts";
import { many, sprig } from "./art.ts";
import { rand } from "./campsite-model.ts";
import { data, post } from "./session.ts";
import { prose } from "./telling.ts";
import type { Moment as Told, NewMeaning, Story, Volume } from "./contract.ts";

// A moment whose words were withdrawn is left out of the book.
type Moment = Told & { readonly words: string };
const recalled = (memory: Story["memory"]) => (memory?.moments ?? []).filter((m): m is Moment => m.words !== null);
import type { Action, Conversation, Source } from "./conversation.ts";

// What the book asks of the dialogue.
export type BookDialogue = {
  act(action: Action, text: string, source: Source): unknown;
};

// Two fronds shelter a spark at the close of a chapter.
const frond = `<path d="M80 23Q56 32 26 16M55 25Q50 19 49 13M42 23L32 26"/>
  <path fill="currentColor" stroke="none" d="M71 25Q61 24 59 14Q68 16 71 25M64 26Q57 35 46 31Q51 26 64 26M48 24Q37 21 35 11Q44 14 48 24M32 19Q22 20 14 12Q26 11 32 19"/>
  <circle cx="48" cy="11" r="2"/><circle cx="30" cy="27" r="1.5"/>`;
const seal = `<svg class="seal" viewBox="0 0 180 40" aria-hidden="true">
  <g stroke="#96bbb0" fill="none" color="#96bbb0">${frond}<g transform="translate(180 0) scale(-1 1)">${frond}</g></g>
  <path fill="#ffda94" d="M90 3Q91 17 100 19Q91 20 90 32Q89 20 80 19Q89 17 90 3"/>
  <circle fill="#ffda94" cx="90" cy="36" r="1.4"/></svg>`;

// The thread and its fine roots are decorative. Each passage is also a native disclosure.
const root = `<svg class="root" viewBox="0 0 32 46" aria-hidden="true">
  <path d="M10 0 Q8 12 11 19 T10 46 M11 19 Q13 12 23 10 M16 13 L16 8
    M11 24 Q10 29 3 33 M11 27 Q14 34 21 35 M16 33 L17 39"
    stroke="currentColor" stroke-width=".9" fill="none" stroke-linecap="round"/>
  <circle cx="11" cy="20" r="2.8" fill="#ffda94"/>
  <circle cx="24" cy="10" r="1.3" fill="currentColor"/></svg>`;

// Forests are told in order, the way a story counts them.
const ORDINAL = ["first","second","third","fourth","fifth","sixth","seventh","eighth","ninth","tenth"];
const nth = (n: number) => ORDINAL[n-1] ? `the ${ORDINAL[n-1]} forest` : `forest ${n}`;

function telling(m: Moment,words: string) {
  if (m.nested) return `These words were woven into “${m.words}”. `+prose(m.change,m.who);
  return (m.words===words ? "" : `I heard “${m.words}”. `)+prose(m.change,m.who);
}

// A new meaning says who gave it and what the words meant before.
const renewed = (c: NewMeaning) => c.through === null
  ? `${c.who} changed these words ${c.where}. They mean “${c.meaning}”.`
  : `${c.who} changed “${c.through}” ${c.where}, and these words changed with it. They mean “${c.meaning}”.`;

export function initBook(conversation: Conversation, dialogue: BookDialogue) {
  // The book requests a snapshot only when opened. Reading a passage never sends a turn.
  const book = $("book"), paper = $("paper"), sections = [...book.querySelectorAll<HTMLButtonElement>("nav button")];
  let volume: Volume | null | undefined, opening = 0;
  function landscape(n: number) {
    const pines = many(27, i => {
      const x = i*16, h = Math.round(16+rand(n*61+i)*44+Math.abs(x-210)/10);
      return `<path transform="translate(${x} 98) scale(${h/60})" d="M0 -60L-9 -35L-5 -37L-15 -17L-9 -20L-21 0H21L9 -20L15 -17L5 -37L9 -35Z"/>`;
    });
    return `<svg aria-hidden="true" viewBox="0 0 420 100">
      <defs><linearGradient id="dusk${n}" x2="0" y2="1"><stop stop-color="#182e48"/><stop offset=".66" stop-color="#957b86"/><stop offset="1" stop-color="#f9bc79"/></linearGradient></defs>
      <rect width="420" height="100" rx="6" fill="url(#dusk${n})"/>
      <circle cx="${110+Math.round(rand(n)*210)}" cy="33" r="16" fill="#ffe4af"/>
      <path fill="#40546c" d="M0 50L60 25L134 64L192 44L237 64L306 34L420 78V99H0Z"/>
      <path fill="#243e52" d="M0 68L117 51L222 79L339 53L420 60V99H0Z"/>
      <g fill="#102531">${pines}</g></svg>`;
  }
  function showPage(index: number) {
    sections.forEach((button,i) => button.setAttribute("aria-pressed", String(index===i)));
    if (!volume) return;
    paper.replaceChildren();
    const add = <Tag extends keyof HTMLElementTagNameMap>(parent: Element,tag: Tag,text: string | null,style="") => {
      const el = document.createElement(tag);
      el.textContent=text; el.className=style; parent.append(el); return el;
    };
    function preview(b: HTMLButtonElement,words: string) {
      b.disabled=!conversation.canSpeak || !!data!.over;
      b.onclick=()=>{
        if (!conversation.canSpeak || data!.over) return;
        book.close();
        dialogue.act("preview",words,"book");
      };
    }
    function word(parent: Element,words: string,seed=volume!.sprigs?.[words]) {
      const b=add(parent,"button",`“${words}”`,"word");
      if (Array.isArray(seed)) b.insertAdjacentHTML("afterbegin",sprig(seed));
      preview(b,words);
    }
    function witness(parent: Element,m: Moment,when="") {
      const scene=add(parent,"div","","witness");
      const earlier=m.forest===volume!.number ? "" : " · "+nth(m.forest);
      add(scene,"small",`${when}${m.title || m.place}${earlier}`);
      const spoken=m.nested
        ? `${m.who} spoke “${m.words}”, with these words woven in.`
        : `${m.who} spoke “${m.words}”.`;
      const outcome=prose(m.change,m.who,true);
      add(scene,"p",outcome ? spoken+" "+outcome : spoken);
    }
    function story(parent: Element,row: Story) {
      const {origin,memory}=row;
      const moments=recalled(memory);
      const page=add(parent,"div","","life");
      if (!data!.over && conversation.canSpeak) {
        preview(add(page,"button","Preview here","tryHere"),row.words);
      }
      const title=add(page,"h3",`“${row.words}”`);
      if (row.sprig) title.insertAdjacentHTML("afterbegin",sprig(row.sprig));
      const trail=add(page,"div","","memory");
      function passage(label: string,line: string) {
        const leaf=add(trail,"details","","leaf");
        const heading=add(leaf,"summary","");
        heading.insertAdjacentHTML("afterbegin",root);
        add(heading,"small",label);
        add(heading,"span",line);
        return add(leaf,"div","","evidence");
      }
      let forest=origin?.forest;
      if (origin) {
        const place=origin.where[0]!.toUpperCase()+origin.where.slice(1);
        const first=passage(place,`${origin.who} taught me to ${origin.meaning}.`);
        for (const note of row.notes) add(first,"p",note);
        for (const part of origin.parents || []) {
          if (part.words === null) continue;
          const branch=add(trail,"div","","branch");
          add(branch,"span","Woven from");
          if (data!.phrases?.includes(part.words)) word(branch,part.words,part.sprig);
          else {
            const name=add(branch,"em",`“${part.words}”`);
            if (part.sprig) name.insertAdjacentHTML("afterbegin",sprig(part.sprig));
          }
        }
      }
      const changes=[...row.changes ?? []];
      function turnings(until=Infinity) {
        while (changes[0] && changes[0].after<until) {
          const c=changes.shift()!;
          const told=passage("A new meaning",renewed(c));
          add(told,"p",`Before that, they meant “${c.was}”.`);
          if (c.woven.length) add(told,"p",`${c.woven.map(w=>`“${w}”`).join(", ")} changed too.`);
        }
      }
      for (const m of moments) {
        turnings(m.issue);
        if (forest && m.forest>forest) {
          add(trail,"p","The woods grew back. The words remained.","regrowth");
        }
        forest=m.forest;
        const source=passage(m.title ? "At "+m.title : "In the "+m.place,telling(m,row.words));
        if (m.nested && m.sprig) source.insertAdjacentHTML("afterbegin",sprig(m.sprig));
        add(source,"p",`${m.who} said “${m.words}”. `+prose(m.change,m.who,true));
        if (m.meaning) add(source,"p",`It meant “${m.meaning}” then.`);
        if (m.taught) add(source,"p","Taught "+m.taught+".");
      }
      turnings();
      if (memory) {
        const places=memory.places;
        add(page,"p",`I heard these words in ${places} campsite${places===1?"":"s"}.`,"reach");
        const related=memory.woven.filter(w=>data!.phrases?.includes(w));
        for (const words of related) {
          const branch=add(trail,"div","","branch");
          add(branch,"span","Woven into");
          word(branch,words,moments.find(m=>m.nested && m.words===words)?.sprig);
        }
      } else add(page,"p","I remember the lesson. I haven’t seen these words change a campsite yet.","reach");
      return page;
    }
    function entry(row: Story) {
      const block=add(paper,"article","");
      word(block,row.words,row.sprig);
      const memory=row.memory;
      const moments=recalled(memory);
      const change=row.changes?.at(-1);
      if (row.meaning) add(block,"p",row.meaning,"mean");
      if (change) {
        const told=add(block,"div","","witness");
        add(told,"small","A new meaning");
        add(told,"p",`${renewed(change)} Before that, they meant “${change.was}”.`);
      }
      if (moments.length) witness(block,moments.at(-1)!,moments.length>1?"Latest · ":"");
      if (!row.origin && !moments.length) {
        for (const note of row.notes) add(block,"p",note,"ink");
        return;
      }
      const fold=add(block,"details","","story");
      const toggle=add(fold,"summary","Follow these words");
      toggle.setAttribute("role","button");
      const label="Follow these words: "+row.words;
      toggle.setAttribute("aria-label",label);
      let scroll: number | undefined, page: HTMLElement | undefined;
      toggle.onclick=event=>{
        // Turn the page and restore its scroll position in the same frame.
        event.preventDefault();
        fold.open=!fold.open;
        if (fold.open) scroll=paper.scrollTop;
        block.classList.toggle("reading",fold.open);
        toggle.textContent=fold.open ? "‹ "+sections[index]!.textContent : "Follow these words";
        if (fold.open) toggle.removeAttribute("aria-label");
        else toggle.setAttribute("aria-label",label);
        if (fold.open) page=story(fold,row);
        else page?.remove();
        paper.scrollTop=fold.open ? 0 : scroll!;
      };
    }

    if (index===0) {
      add(paper,"h3",volume.title || volume.campsite);
      add(paper,"p","What was done here, and the words that did it.","ink");
      if (!volume.pages.length) add(paper,"p","Nothing has been done here yet.");
      for (const row of volume.pages) {
        const block=add(paper,"article","");
        // Withdrawn words leave the passage without a heading.
        if (row.words && row.margin) {
          const heading=add(block,"div","","borrowed");
          word(heading,row.words);
          add(heading,"small",row.margin,"margin");
        } else if (row.words) word(block,row.words);
        add(block,"p",prose(row.line,row.who));
      }
    } else if (index===1) {
      if (volume.words.length) {
        add(paper,"h3","Spells taught or cast here");
        add(paper,"p","Fire takes the trees. It has never taken a word.","ink");
        volume.words.forEach(entry);
      }
      if (conversation.idle && !data!.over && data!.sequence) {
        add(paper,"p",`I remember “${data!.sequence}”. If you have a name for it, say “Let’s call that…”`,"ink");
      } else if (!volume.words.length) {
        add(paper,"p","No spells here yet. What would you like the forest to remember?");
      }
    } else {
      // The time to beat comes first: how long this forest has stood, and the longest any did.
      const {record, standing}=data!, camps=`${data!.glades.length} campsite${data!.glades.length===1 ? "" : "s"}`;
      if (!volume.chapters.length) add(paper,"p","No forest has fallen yet."+(standing ? ` This one has stood ${standing}, with ${camps}.` : ""));
      else if (record) add(paper,"p",(standing ? `This forest has stood ${standing}, with ${camps}. ` : "")+`The longest stood ${record}.`,"ink");
      for (const c of volume.chapters) {
        paper.insertAdjacentHTML("beforeend",landscape(c.number));
        const name=nth(c.number);
        add(paper,"h3",name[0]!.toUpperCase()+name.slice(1));
        const longest=record && c.ending?.score.startsWith(`Stood ${record},`) ? " The longest yet." : "";
        add(paper,"p",`${c.places} campsite${c.places===1?"":"s"} remembered.` +
          (c.ending ? " "+c.ending.score+longest : c.fires==null?"":` ${c.fires} fire${c.fires===1?"":"s"} still burning when the forest fell.`));
        if (c.ending) add(paper,"p",c.ending.line,"ink");
        c.words.forEach(entry);
        if (!c.ending) add(paper,"p","The forest is gone. The spirit remembers.","ink");
        paper.insertAdjacentHTML("beforeend",seal);
      }
    }
    paper.scrollTop=0;
  }
  sections.forEach((button,i)=>button.onclick=()=>showPage(i));
  $("shut").onclick=()=>book.close();
  async function openBook() {
    const turn=++opening;
    volume=null; paper.textContent="Turning the pages…";
    $("report").open=false;
    book.showModal(); showPage(data!.over ? 2 : 0);
    const result=await post("book");
    if (turn!==opening || !book.open) return;
    if (!("pages" in result)) { paper.textContent=result.reply || "The book is unavailable."; return; }
    volume=result;
    showPage(sections.findIndex(b=>b.getAttribute("aria-pressed")==="true"));
  }
  $("folio").onclick=()=>openBook();
}
