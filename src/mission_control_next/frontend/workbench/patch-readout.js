/* Shows the proposed file edits and line counts in Workbench. */
export function lineDelta(hunk) {
  let added = 0, removed = 0;
  for (const line of hunk.text.split("\n").slice(1)) {
    if (line[0] === "+") added++;
    if (line[0] === "-") removed++;
  }
  return {added, removed};
}

export function reviewEdit(hunks, index) {
  const hunk = hunks[index];
  const {added, removed} = lineDelta(hunk);
  const count = new Set(hunks.map(item => item.path)).size;
  return {
    path: hunk.path,
    position: hunks.length === 1 ? "1 proposed edit" : "Edit " + (index + 1) + " of " + hunks.length,
    scope: count > 1 ? count + " files" : "",
    added, removed,
    selected: Math.min(3, index),
    layers: Math.min(4, hunks.length),
  };
}
