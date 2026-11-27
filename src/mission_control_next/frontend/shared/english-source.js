import { action } from "./api-client.js";
import { link, notice } from "./ui.js";

import { englishChoice, chooseEnglish } from "./source-language.js";
export { englishChoice, chooseEnglish } from "./source-language.js";
const pending = new Map();

export async function prepareEnglish(journey, project, revision) {
  const choice = englishChoice(journey);
  if (choice?.translation && choice.revision === revision) return choice;
  const id = project + "/" + revision;
  if (!pending.has(id)) {
    pending.set(id, action("english-source", {project, revision})
      .then(({translation}) => ({project, revision, translation, format:2})).finally(() => pending.delete(id)));
  }
  return pending.get(id);
}
export function sourceDownload(label, run) {
  const original = "/api/journey-artifact?assessment=current&id=" + encodeURIComponent(run.state.downloads.zip);
  const anchor = link(label, original);
  const journey = run.root.id;
  function url(choice) { return original + "&translation=" + encodeURIComponent(choice.translation); }
  function sync() {
    const choice = englishChoice(journey);
    if (choice && choice.revision !== run.candidate_revision) {
      anchor.removeAttribute("href");
      anchor.setAttribute("role", "button");
      anchor.tabIndex = 0;
    } else {
      anchor.href = choice ? url(choice) : original;
      anchor.removeAttribute("role");
      anchor.removeAttribute("tabindex");
    }
  }
  sync();
  anchor.dataset.sourceJourney = journey;
  anchor.updateSourceLanguage = sync;
  anchor.onkeydown = event => {
    if (!anchor.hasAttribute("href") && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      anchor.click();
    }
  };
  anchor.addEventListener("click", async event => {
    const choice = englishChoice(journey);
    sync();
    if (!choice || choice.revision === run.candidate_revision) return;
    event.preventDefault();
    try {
      anchor.setAttribute("aria-busy", "true");
      const updated = await prepareEnglish(journey, run.project_id, run.candidate_revision);
      if (!englishChoice(journey)) return;
      chooseEnglish(journey, updated);
      location.assign(url(updated));
    } catch (error) { notice(error.message, true); }
    finally { anchor.removeAttribute("aria-busy"); }
  });
  return anchor;
}
document.addEventListener("source-language", () => {
  for (const node of document.querySelectorAll("a[data-source-journey]")) node.updateSourceLanguage?.();
});

