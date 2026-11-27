import { sourceConsentGate } from "../shared/consent.js";
import * as defaultAPI from "../shared/api-client.js";
import { memorySummary } from "../source-workspace/memory.js";
import {
  actorInput,
  approvalInput,
  button,
  details,
  dialog,
  el,
  json,
  link,
} from "../shared/ui.js";

export { executionReview } from "./execution-review.js";

function explanationList(title, values) {
  const box = el("div");
  box.append(el("h4", title));
  const list = el("ul");
  for (const v of Array.isArray(values) ? values : values ? [values] : []) {
    const item = el("li");
    if (typeof v === "object" && v !== null) item.append(json(v));
    else item.textContent = String(v);
    list.append(item);
  }
  if (!list.children.length) list.append(el("li", "None stated."));
  box.append(list);
  return box;
}

export function createReviewDialogs({
  project,
  getModel,
  requestArgs,
  reload,
  clearDraft,
  client = defaultAPI,
  providerName = "Codex",
}) {
  const api = client;
  async function patchReview(saved, returnFocus) {
    const proposal = saved.proposal?.document;
    if (!proposal || proposal.response.decision !== "patch")
      throw new Error("No actual source patch is available.");
    const { dialog: d, body } = dialog(
      saved.request.kind === "translation-request"
        ? "Review translation changes"
        : "Review changes",
      { returnFocus },
    );
    if (saved.request.workflow_branch)
      body.append(
        el(
          "p",
          `${providerName} branch · comparison ${saved.request.workflow_branch.session_id.slice(0, 8)}`,
          "helper",
        ),
      );
    body.append(
      el(
        "p",
        `Proposed changes to version ${saved.request.revision_id.slice(0, 8)}. Original files stay saved.`,
        "mono wrap",
      ),
      el("p", proposal.response.explanation),
      el("pre", proposal.diff, "code"),
      details(
        "Project version and review identity",
        json({
          project,
          base_revision: saved.request.revision_id,
          review: proposal.review_sha256,
        }),
      ),
      explanationList("Effect on behavior", proposal.response.behavior_effects),
      explanationList("Limitations", proposal.response.limitations),
      explanationList("Assumptions", proposal.response.assumptions),
      details(
        "Comparison policy: separately reviewed if changed",
        json(proposal.response.comparison),
      ),
      details(
        "Provider request provenance",
        json({
          request: saved.request.id,
          response: saved.response.id,
          model: saved.response.document.metadata.model,
          client: saved.response.document.metadata.client,
          source: saved.request.document.source_sharing_sha256,
          clarification: saved.request.document.user_answers,
        }),
      ),
      el(
        "p",
        saved.review
          ? "This is the retained decision for this exact patch. Build and frozen-test verification remain separate."
          : "Accepting saves your choice. The next step saves a new version while preserving the original. It still needs a separately approved target build and tests.",
        "warning",
      ),
    );
    if (saved.review) {
      body.append(
        el("p", "Recorded decision: " + saved.review.document.decision),
      );
      return;
    }
    body.append(
      button("Download proposed source ZIP", async () => {
        const value = await api.action("prepare-candidate-export", {
          identifier: saved.request.id,
        });
        location.href = api.downloadURL(value.export_id);
      }),
    );
    const sources = el("div", null, "button-row");
    for (const edit of proposal.response.edits) {
      const source = link(
        "Original " + edit.path,
        api.sourceURL(project, edit.path, saved.request.revision_id),
      );
      source.target = "_blank";
      source.rel = "noopener";
      sources.append(source);
    }
    body.append(details("Original source files", sources));
    if (saved.review) {
      body.append(
        details("Saved decision", json(saved.review)),
        el(
          "p",
          "This decision is retained with its actor and exact proposal identity. A new proposal needs its own review.",
          "helper",
        ),
      );
      return;
    }
    const actor = actorInput(body);
    const feedback = el("textarea");
    feedback.placeholder =
      "Optional note for this decision";
    feedback.rows = 3;
    const fl = el("label", "Feedback");
    fl.append(feedback);
    body.append(fl);
    const consent = approvalInput(
      body,
      "I have reviewed this patch and its effect on behavior.",
    );
    const row = el("div", null, "button-row");
    for (const [choice, label, cls] of [
      ["accept", "Accept changes", "primary"],
      ["reject", "Reject patch", "danger"],
    ]) {
      const b = button(
        label,
        async () => {
          if (!consent.checked || !actor.value.trim())
            throw new Error(
              "Review the exact patch and identify the decision actor.",
            );
          await api.action("review-repair", {
            identifier: saved.request.id,
            approved_hash: proposal.review_sha256,
            decision: choice,
            actor: actor.value.trim(),
            feedback: feedback.value,
          });
          d.close();
          await reload();
        },
        cls,
      );
      b.disabled = true;
      row.append(b);
    }
    const enable = () =>
      row
        .querySelectorAll("button")
        .forEach((b) => (b.disabled = !consent.checked || !actor.value.trim()));
    actor.oninput = enable;
    consent.onchange = enable;
    body.append(row);
  }

  async function clarification(saved, isTest = false, returnFocus) {
    const questions = isTest
      ? saved.document.proposal.questions
      : saved.proposal.document.response.questions;
    const { dialog: d, body } = dialog(
      isTest
        ? "Test-planning clarification"
        : saved.request.kind === "translation-request"
          ? "Translation clarification"
          : "Repair behavior clarification",
      { returnFocus },
    );
    const answers = {};
    for (const q of questions) {
      const label = el("label", q.question);
      const input = el("textarea");
      input.rows = 3;
      input.required = true;
      label.append(input);
      body.append(label, el("p", q.why_required, "helper"));
      answers[q.id] = input;
    }
    const actor = actorInput(body);
    const consent = approvalInput(
      body,
      `Send these clarification answers through my selected ${providerName} connection.`,
    );
    const submit = button(
      `Save answers and ask ${providerName}`,
      async () => {
        const values = Object.fromEntries(
          Object.entries(answers).map(([k, v]) => [k, v.value]),
        );
        if (Object.values(values).some((x) => !x.trim()))
          throw new Error("Answer each essential question.");
        if (!consent.checked || !actor.value.trim())
          throw new Error(
            "Identify the actor and consent to this exact clarification request.",
          );
        if (isTest)
          await api.action("suggest-tests", {
            source_actor: actor.value.trim(),
            wait: false,
            ...requestArgs(),
            approved_source_hash: saved.document.source_sharing_sha256,
            answers: values,
          });
        else if (saved.request.kind === "translation-request")
          await api.action("request-translation", {
            project,
            revision: saved.request.revision_id,
            paths: saved.request.document.context.editable_paths,
            approved_source_hash: saved.request.document.source_sharing_sha256,
            actor: actor.value.trim(),
            wait: false,
            answers: values,
          });
        else
          await api.action("request-repair", {
            project,
            revision: saved.request.revision_id,
            analysis_plan:
              saved.request.document.context.target_analysis.plan_id,
            approved_source_hash: saved.request.document.source_sharing_sha256,
            actor: actor.value.trim(),
            wait: false,
            answers: values,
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
      submit,
      client: api,
      providerName,
    });
  }

  async function sourceConsent(prepared, isRepair = false, returnFocus) {
    const model = getModel();
    const { dialog: d, body } = dialog(
      isRepair
        ? `Ask ${providerName} for a repair`
        : `Ask ${providerName} to suggest tests`,
      { returnFocus },
    );
    body.append(
      el(
        "p",
        isRepair
          ? `The application will use your selected ${providerName} connection to propose an exact repair or ask essential questions. No patch will be applied.`
          : `The application will use your selected ${providerName} connection to suggest input/purpose checks and a separate harness when needed. It will not invent baseline outputs.`,
      ),
      el(
        "p",
        model.presentation.summary.name +
          " · version " +
          model.project.revision.id.slice(0, 8),
      ),
      details(
        "Files and exact source-sharing scope",
        json(isRepair ? prepared.context : prepared),
      ),
      details(
        "Source version and sharing identity",
        json({
          project,
          revision: model.project.revision.id,
          source_sharing_sha256: prepared.source_sharing_sha256,
        }),
      ),
    );
    if (prepared.context?.memory)
      body.append(
        details(
          "Previous evidence included in this request",
          memorySummary(prepared.context.memory, api),
        ),
      );
    const actor = actorInput(body);
    const consent = approvalInput(
      body,
      `Send this exact source context through my selected ${providerName} connection.`,
    );
    const b = button(
      `Send to ${providerName}`,
      async () => {
        if (!consent.checked || !actor.value.trim())
          throw new Error(
            "Identify the actor and approve the exact source-sharing scope.",
          );
        if (isRepair)
          await api.action("request-repair", {
            project,
            revision: model.project.revision.id,
            analysis_plan: prepared.analysis_plan_id,
            approved_source_hash: prepared.source_sharing_sha256,
            actor: actor.value.trim(),
            wait: false,
          });
        else
          await api.action("suggest-tests", {
            ...requestArgs(),
            wait: false,
            source_actor: actor.value.trim(),
            approved_source_hash: prepared.source_sharing_sha256,
          });
        d.close();
        clearDraft();
        await reload();
      },
      "primary",
    );
    sourceConsentGate({
      body,
      actor,
      consent,
      submit: b,
      client: api,
      providerName,
    });
  }

  return { patchReview, clarification, sourceConsent };
}
