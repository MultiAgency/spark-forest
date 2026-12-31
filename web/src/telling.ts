// Join a single speaker's consecutive actions for reading: “Wren sparked the fire and put out the fire.”
// The rest of the passage, such as a color or the sky's answer, follows as it was told.
const list = Intl.ListFormat && new Intl.ListFormat("en");
export function prose(line: string, who: string, continuing=false) {
  if (!list || !line.startsWith(who+" ") || !line.endsWith(".")) return line;
  // A name can hold a full stop, so divide at the speaker and never at the stop alone.
  const actions=line.slice(who.length+1,-1).split(`. ${who} `), last=actions.pop()!, end=last.indexOf(". ");
  const [action,rest]=end<0 ? [last,""] : [last.slice(0,end),last.slice(end)];
  return (continuing ? "They" : who)+" "+list.format([...actions,action])+rest+".";
}
