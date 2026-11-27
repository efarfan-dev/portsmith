const preferences = new Map();
function key(journey) { return "portsmith.english-source." + journey; }

export function englishChoice(journey) {
  if (preferences.has(journey)) return preferences.get(journey);
  try { const saved = JSON.parse(localStorage.getItem(key(journey)));
    return saved && saved.format !== 2 ? {project:saved.project, revision:null} : saved; }
  catch { return null; }
}
export function chooseEnglish(journey, choice) {
  const previous = englishChoice(journey);
  preferences.set(journey, choice);
  try {
    if (choice) localStorage.setItem(key(journey), JSON.stringify(choice));
    else localStorage.removeItem(key(journey));
    const project = choice?.project || previous?.project;
    if (project) {
      const projectKey = "portsmith.source-language." + project;
      if (choice) localStorage.setItem(projectKey, journey);
      else if (localStorage.getItem(projectKey) === journey) localStorage.removeItem(projectKey);
    }
  } catch { /* In-memory selection still applies to this tab. */ }
  document.dispatchEvent(new CustomEvent("source-language", {detail:journey}));
}

export function exportLanguage() {
  const query = new URLSearchParams(location.search);
  const project = query.get("project");
  try {
    const journey = query.get("journey") || localStorage.getItem("portsmith.source-language." + project);
    const choice = journey && englishChoice(journey);
    return choice?.project === project && choice.translation ? choice : null;
  } catch { return null; }
}
