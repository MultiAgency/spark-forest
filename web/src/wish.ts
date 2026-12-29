import * as Effect from "effect/Effect";
import { Wish } from "./contract.ts";
import { $, motionPreference } from "./dom.ts";
import { hear, settle } from "./keeper.ts";
import { sound } from "./sound.ts";
import { burst } from "./effects.ts";

// A star crosses the campsite's night sky as the paper opens, above the paper and never behind it.
// When the wish is sent, a light rises from it and leaves the sky.
function wishLight(dialog: HTMLDialogElement) {
  if (motionPreference.matches) return;
  const view = $("view").getBoundingClientRect(), paper = dialog.getBoundingClientRect();
  const sky = Math.max(46, Math.min(paper.top - 28, view.top + view.height * .22));
  const x = view.left + view.width * .06, distance = view.width * .86;
  const drop = Math.min(sky - 16, distance * .2), angle = Math.atan2(drop, distance) * 180 / Math.PI;
  $("wishMeteor").animate([0, .15, .5, .85, 1].map((t, i) => ({
    transform:`translate(${x + distance * t}px,${sky - drop * (1 - t)}px) rotate(${angle}deg) scale(${[.2, .9, 1.5, .9, .3][i]})`,
    opacity:[0, .95, 1, .7, 0][i], offset:t
  })), {duration:1500, easing:"cubic-bezier(.3,.1,.4,1)"});
}
function release(from: Element) {
  if (motionPreference.matches) return;
  const box = from.getBoundingClientRect(), x = box.left + box.width / 2, y = box.top;
  burst(x, y + box.height / 2, "star", from.closest("dialog")!);
  $("wishMeteor").animate([
    {transform:`translate(${x}px,${y}px) rotate(-90deg) scale(.3)`, opacity:0},
    {transform:`translate(${x}px,${y - 70}px) rotate(-90deg) scale(1.6)`, opacity:1, offset:.25},
    {transform:`translate(${x + 30}px,${-60}px) rotate(-80deg) scale(.6)`, opacity:0}
  ], {duration:1300, easing:"cubic-bezier(.5,0,.7,1)"});
}

// Feedback is independent of the campsite, including during a failed first visit.
export function initWish() {
  const dialog = $("wish"), note = $("wishNote"), status = $("wishStatus");
  const send = $("sendWish"), clear = $("clearWish");
  let receipt: string | null | undefined;

  function update(message = "") {
    const tooLong = [...note.value].length > 500;
    send.disabled = note.readOnly || !note.value.trim() || tooLong;
    clear.disabled = note.readOnly || !note.value;
    status.textContent = tooLong ? "Keep your wish to 500 characters or fewer." : message;
  }
  const edited = () => {
    receipt = null;
    update();
  };
  note.oninput = edited;
  clear.onclick = () => {
    note.value = "";
    edited();
    note.focus();
  };
  send.onclick = async () => {
    if (send.disabled) return;
    note.readOnly = true;
    update("Sending…");
    let message = "We couldn’t confirm delivery. Try sending again.";
    // A fresh receipt per wish. Keep it in memory only for an unchanged retry,
    // which the visitor chooses: the same receipt cannot deliver a wish twice.
    receipt ??= Array.from(crypto.getRandomValues(new Uint8Array(16)),
      byte => byte.toString(16).padStart(2, "0")).join("");
    const delivered = await settle(hear(Wish, "/api/feedback", 10000, {
      method:"POST", credentials:"omit", redirect:"error",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({text:note.value, receipt})
    }).pipe(Effect.map(wish => wish.received), Effect.orElseSucceed(() => false)));
    if (delivered) {
      release(send);
      sound?.chime();
      note.value = "";
      receipt = null;
      message = "Thank you. Your wish reached the forest team.";
    }
    note.readOnly = false;
    update(message);
  };
  $("closeWish").onclick = () => dialog.close();
  dialog.onclose = () => {
    $("wishLight").getAnimations({subtree:true}).forEach(a => a.cancel());
    if (!note.value) update();
  };
  $("makeWish").onclick = () => {
    dialog.showModal();
    wishLight(dialog);
  };
  $("makeWish").hidden = false;
}
