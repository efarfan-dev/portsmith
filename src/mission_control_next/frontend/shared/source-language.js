/* Stores the Workbench source-language choice for later visits. */
const preferences = new Map();
function key(journey) { return "portsmith.english-source." + journey; }

export function englishChoice(journey) {
  if (preferences.has(journey)) return preferences.get(journey);
  try { const saved = JSON.parse(localStorage.getItem(key(journey)));
    return saved && saved.format !== 2 ? {project:saved.project, revision:null} : saved; }
  catch { return null; }
}
export function chooseEnglish(journey, choice) {
  preferences.set(journey, choice);
  try {
    if (choice) localStorage.setItem(key(journey), JSON.stringify(choice));
    else localStorage.removeItem(key(journey));
  } catch { /* In-memory selection still applies to this tab. */ }
  document.dispatchEvent(new CustomEvent("source-language", {detail:journey}));
}
