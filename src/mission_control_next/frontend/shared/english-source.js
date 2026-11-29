/* Offers English source preparation and downloads in Workbench. */
import { action } from "./api-client.js";
import { button, dialog, el, link } from "./ui.js";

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
// The download at the end of a check. The check itself always runs on the project in its original
// language; an English copy is only made here, when someone asks for it, after the checks finish.
export function sourceDownload(label, run) {
  const original = "/api/journey-artifact?assessment=current&id=" + encodeURIComponent(run.state.downloads.zip);
  const anchor = link(label, original);
  anchor.title = "Download the project in its original language or in English";
  anchor.addEventListener("click", event => {
    event.preventDefault();
    const { dialog: box, body } = dialog("Download the project", { returnFocus: anchor });
    body.classList.add("confirm-step", "download-language");
    body.append(el("p", "Portsmith checked this project in its original language. That is the copy the results describe."));
    const asChecked = button("Original language", () => { box.close(); location.assign(original); });
    asChecked.title = "The project exactly as Portsmith checked it, with any changes you accepted";
    const english = button("In English", async () => {
      const ready = await prepareEnglish(run.root.id, run.project_id, run.candidate_revision);
      box.close();
      location.assign(original + "&translation=" + encodeURIComponent(ready.translation));
    });
    english.title = "The same project with its comments and names translated to English, made now that the checks are finished";
    const footer = el("footer", null, "baseline-footer");
    footer.append(asChecked, english);
    body.append(
      el("p", "The English copy is made now, after the checks. Its comments and names are translated and nothing else changes. Making it sends the source to the connected model.", "confirm-consequence"),
      footer);
  });
  return anchor;
}
