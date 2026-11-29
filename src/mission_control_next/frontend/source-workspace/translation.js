/* Shows saved source translations and their review on the older Workspace page. */
// Source translations accepted in the past, shown as they were saved.
//
// Portsmith used to offer translating a project's source before checking it. That is no longer
// offered: English is a reading view in a run's Files tab and an option when downloading the
// finished project (see shared/english-source.js). Nothing here can start or change a translation.
import * as defaultAPI from "../shared/api-client.js";
import { $ as find, button, clear, details, dialog, el, json, link } from "../shared/ui.js";

export function renderTranslations(model, options = {}) {
  const $ = options.$ || find,
    api = options.api || defaultAPI;
  const project = model.project.project.id;
  const box = clear($("#translation-results"));
  const saved = model.translations || [];
  $("#earlier-translations").hidden = !saved.length && !model.project.translation_promotion;
  if (model.project.translation_promotion)
    box.append(el("p", "This version of the source is an English translation accepted earlier.", "success"));
  for (const one of saved) {
    const row = el("article");
    row.append(el("h3", one.state));
    const proposal = one.proposal?.document,
      response = proposal?.response;
    if (response) row.append(el("p", response.explanation));
    row.append(
      button("View translation request provenance", async (returnFocus) => {
        const value = await api.get(
          "/api/codex-context?" +
            new URLSearchParams({ project, request: one.request.id, revision: one.request.revision_id }),
        );
        const { body } = dialog("Preserved translation context", { returnFocus });
        body.append(json(value));
      }),
    );
    if (response?.decision === "patch") {
      row.append(
        details("Source-linked translation diff", el("pre", proposal.diff, "code")),
        details("Static checks recorded at the time", json(proposal.static_validation)),
      );
      for (const edit of response.edits)
        row.append(link(`Original source: ${edit.path}`, api.sourceURL(project, edit.path, one.request.revision_id)));
    }
    if (one.failure) row.append(details("Saved translation failure", json(one.failure.document)));
    box.append(row);
  }
}
