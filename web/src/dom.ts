// The elements index.html always provides, by id. test/page.test.ts keeps this true.
type Page = unknown
  & Record<"borrow" | "clearWish" | "closeWish" | "folio" | "listen" | "makeWish" | "placard" | "send" | "sendWish" | "shut" | "sound" | "suggest" | "undo" | "visit" | "where", HTMLButtonElement>
  & Record<"report", HTMLDetailsElement>
  & Record<"visitorField", HTMLLabelElement>
  & Record<"book" | "wish", HTMLDialogElement>
  & Record<"choices" | "ideas" | "job" | "keeper" | "line" | "map" | "mapNotes" | "memory" | "memoryArt" | "memoryUse" | "memoryWords" | "news" | "paper" | "picks" | "result" | "rings" | "scene" | "steps" | "view", HTMLDivElement>
  & Record<"form" | "search", HTMLFormElement>
  & Record<"query" | "visitor", HTMLInputElement>
  & Record<"hint" | "wishStatus", HTMLParagraphElement>
  & Record<"connection", HTMLSpanElement>
  & Record<"text" | "wishNote", HTMLTextAreaElement>
  & Record<"glades" | "wishMeteor" | "woods", SVGGElement>
  & Record<"forest" | "wishLight", SVGSVGElement>;

// The scene draws a few elements of its own, which come and go.
type Find = { <Id extends keyof Page>(id: Id): Page[Id]; (id: "spirit" | "carried"): SVGGElement | null };

export const $ = ((id: string) => document.getElementById(id)) as Find;
export const wait = (ms: number) => new Promise(r => setTimeout(r, ms));
export const motionPreference=matchMedia("(prefers-reduced-motion: reduce)");
