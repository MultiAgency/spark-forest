// What this browser keeps about its visitor. Small enough to arrive ahead of the rest of the game.
export function recall(name: string): unknown {
  try { return JSON.parse(window.localStorage.getItem(name) ?? "null"); }
  catch { return null; }
}
export function remember(name: string, value: unknown): boolean {
  try { window.localStorage.setItem(name, JSON.stringify(value)); return true; }
  catch { return false; }
}

// A bookmark identifies a place. It conveys no authority and is the same for every visitor.
export function inTab(): string | null {
  try { return window.sessionStorage.getItem("spark-here"); } catch { return null; }
}

// The name this visitor goes by, if any. Everyone sees it; it proves nothing.
export function visitorName(): string {
  const kept = recall("spark-visitor");
  return typeof kept === "string" ? kept : "";
}
// Entering without a name is an answer too, and so is having been somewhere already, if only in this tab.
export const asked = () => typeof (recall("spark-visitor") ?? recall("spark-here") ?? inTab()) === "string";
export function goBy(name: string) {
  remember("spark-visitor", name.trim());
}
