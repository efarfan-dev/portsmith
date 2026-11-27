import { sourceConsentGate } from "../shared/consent.js";
import * as defaultAPI from "../shared/api-client.js";
import {
  $ as find,
  button,
  clear,
  details,
  dialog,
  el,
  json,
  link,
  actorInput,
  approvalInput,
  run,
} from "../shared/ui.js";
import { memorySummary } from "./memory.js";

export function mountTranslation(project, getModel, reload, options = {}) {
  const $ = options.$ || find,
    api = options.api || defaultAPI,
    providerName = options.providerName || "Codex";
  $("#translation-prepare").onclick = () =>
    run($("#translation-prepare"), async () => {
      const paths = $("#translation-paths")
        .value.split("\n")
        .map((x) => x.trim())
        .filter(Boolean);
      const prepared = await api.action("prepare-translation", {
        project,
        revision: getModel().project.revision.id,
        paths: paths.length ? paths : null,
      });
      const { dialog: d, body } = dialog("Review source translation request", {
        returnFocus: $("#translation-prepare"),
      });
      body.append(
        el(
          "p",
          "Translate comments and admitted project-local names from any language or mixture of languages into English. Runtime strings, logic, public interfaces, dependencies and tests stay unchanged. Sending requests a proposal only; acceptance and a child revision are separate.",
        ),
      );
      if (!prepared.context.symbol_index.available)
        body.append(
          el(
            "p",
            prepared.context.symbol_index.reason +
              " Only catalogued comments can be proposed; unresolved names require clarification.",
            "warning",
          ),
        );
      for (const reason of prepared.context.symbol_index.translation_blockers || [])
        body.append(el("p", reason, "warning"));
      body.append(
        el(
          "p",
          `${prepared.context.comment_catalog.length} editable comments · ${prepared.context.symbol_index.symbols.length} admitted private names. Protected or ambiguous names are listed in the exact scope.`,
          "helper",
        ),
        details("Exact files, symbols and source-sharing identity", json(prepared)),
        details("Previous project evidence", memorySummary(prepared.context.memory, api)),
      );
      const actor = actorInput(body),
        consent = approvalInput(
          body,
          `Send this exact translation context through my selected ${providerName} connection.`,
        );
      const send = button(
        "Request translation proposal",
        async () => {
          if (!consent.checked || !actor.value.trim())
            throw new Error(
              "Identify the actor and approve the exact translation context.",
            );
          await api.action("request-translation", {
            project,
            revision: prepared.revision_id,
            paths: prepared.context.editable_paths,
            approved_source_hash: prepared.source_sharing_sha256,
            actor: actor.value.trim(),
            wait: false,
          });
          d.close();
          await reload();
        },
        "primary",
      );
      sourceConsentGate({
        body,
        actor,
        consent,
        submit: send,
        client: api,
        providerName,
      });
    });
}

export function renderTranslations(
  model,
  { patchReview, clarification },
  reload,
  options = {},
) {
  const $ = options.$ || find,
    api = options.api || defaultAPI,
    providerName = options.providerName || "Codex";
  const project = model.project.project.id;
  const box = clear($("#translation-results"));
  if (model.project.translation_promotion) {
    box.append(el("p", "Accepted English revision", "success"));
    const journeyId = new URLSearchParams(location.search).get("journey");
    if (journeyId) box.append(button("Continue with English revision", async () => {
      const previous = await api.get("/api/journey?" + new URLSearchParams({ id: journeyId }));
      if (previous.project_id !== project) throw new Error("Open the workbench for this project.");
      const { original, target, task, provider } = previous.root.document;
      const next = await api.action("journey-start", {
        project, revision: model.project.revision.id, original, target, task, provider,
      });
      location.assign("/journey.html?" + new URLSearchParams({ project, journey: next.id }));
    }, "primary"));
  }
  for (const saved of model.translations || []) {
    const row = el("article");
    row.append(el("h3", saved.state));
    const proposal = saved.proposal?.document,
      response = proposal?.response;
    if (response) row.append(el("p", response.explanation));
    row.append(
      button("View translation request provenance", async (returnFocus) => {
        const value = await api.get(
          "/api/codex-context?" +
            new URLSearchParams({
              project,
              request: saved.request.id,
              revision: saved.request.revision_id,
            }),
        );
        const { body } = dialog("Preserved translation context", { returnFocus });
        body.append(json(value));
      }),
    );
    if (response?.decision === "needs_information")
      row.append(
        button("Clarify translation", (opener) => clarification(saved, false, opener)),
      );
    if (response?.decision === "patch") {
      row.append(
        details("Source-linked translation diff", el("pre", proposal.diff, "code")),
        details(
          "Static checks and pending verification",
          json(proposal.static_validation),
        ),
      );
      for (const edit of response.edits)
        row.append(
          link(
            `Original source: ${edit.path}`,
            api.sourceURL(project, edit.path, saved.request.revision_id),
          ),
        );
      if (!saved.review)
        row.append(
          button("Review translation changes", (opener) => patchReview(saved, opener)),
        );
      else if (saved.review.document.decision === "accept")
        row.append(
          button("Save accepted translation as child revision", async () => {
            const child = await api.action("promote-repair", {
              identifier: saved.request.id,
              approved_hash: proposal.review_sha256,
            });
            if (options.onPromotion) options.onPromotion(child);
            else await reload();
          }),
        );
      else if (saved.review.document.decision === "request_changes")
        row.append(
          button("Review translation revision request", async (returnFocus) => {
            const { dialog: d, body } = dialog("Review translation revision request", {
              returnFocus,
            });
            body.append(
              el("p", saved.review.document.feedback),
              details(
                "Retained source context and feedback",
                json(saved.request.document.context),
              ),
            );
            const actor = actorInput(body),
              consent = approvalInput(
                body,
                "Request revision advice using this same exact source context and my saved feedback.",
              );
            const send = button("Request revised translation", async () => {
              if (!consent.checked || !actor.value.trim())
                throw new Error(
                  "Identify the actor and approve the displayed revision request.",
                );
              await api.action("revise-translation", {
                identifier: saved.request.id,
                approved_source_hash: saved.request.document.source_sharing_sha256,
                actor: actor.value.trim(),
                wait: false,
              });
              d.close();
              await reload();
            });
            sourceConsentGate({
              body,
              actor,
              consent,
              submit: send,
              client: api,
              providerName,
            });
          }),
        );
    }
    if (saved.failure)
      row.append(
        details(
          "Saved translation failure; no automatic retry",
          json(saved.failure.document),
        ),
      );
    box.append(row);
  }
}
