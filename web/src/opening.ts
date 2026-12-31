import { $ } from "./dom.ts";
import { asked, visitorName } from "./visitor.ts";

// The way in, for a browser nobody has asked for a name: the cover, then the name everyone will see. Someone who
// followed a link to a campsite is only asked the name. This arrives ahead of the rest of the game, which is found
// behind it, so nothing heavier may be imported here.
const opening = $("opening"), visitor = $("visitor");

// The campsite a link leads to. Names that collide with the health check or file paths are kept in the fragment,
// so the server serves the game.
export const addressed = (() => {
  if (location.pathname === "/") return new URLSearchParams(location.hash.slice(1)).get("campsite");
  try { return decodeURIComponent(location.pathname.slice(1)); } catch { return ""; }
})();

// The name last settled on. What is being typed is not a name until it is.
let name = visitorName();
export const goingBy = () => name;

function show(at: "cover" | "name") {
  opening.dataset.at = at;
  if (!opening.open) opening.showModal();
  if (at === "cover") return;
  visitor.value = name;
  // A phone would raise its keyboard over the notice, so there the question is read first.
  (matchMedia("(pointer: fine)").matches ? visitor : $("askName")).focus();
}

export const welcomed = new Promise<void>(resolve => {
  let waiting = !asked();
  function settle(chosen: string) {
    name = chosen.trim();
    // On the forest, a visitor with a name sees it and can change it. Someone who gave none is left in peace.
    $("going").textContent = name && `Going by ${name} · Change`;
    waiting = false;
    opening.dataset.again = "";
    opening.close();
    resolve();
  }
  $("play").onclick = $("going").onclick = () => show("name");
  $("skip").onclick = () => settle("");
  $("naming").onsubmit = event => { event.preventDefault(); settle(visitor.value); };
  // Escape gives up a change of name. The first time, there is no way round the question.
  opening.onclose = () => { if (waiting) show(opening.dataset.at === "name" ? "name" : "cover"); };
  if (waiting) show(addressed ? "name" : "cover");
  else settle(name);
});
