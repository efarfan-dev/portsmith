/* Saves settings and dispatches reviewed actions in the older Workspace. */
import { sourceConsentGate } from "../shared/consent.js";
import { actorInput, approvalInput, button, details, dialog, el, json } from "../shared/ui.js";

export function createWorkspaceActions(workspaceContext) {
  let savingConfiguration = false;
  async function saveConfiguration() {
    if (savingConfiguration || !workspaceContext.$("#configuration-form").reportValidity())
      return;
    savingConfiguration = true;
    try {
      await workspaceContext.api.action("configure-project", {
        project: workspaceContext.project,
        revision: workspaceContext.model.project.revision.id,
        original: workspaceContext.$("#original").value,
        target: workspaceContext.$("#target").value,
        options: JSON.parse(workspaceContext.$("#options").value),
        target_options: JSON.parse(workspaceContext.$("#target-options").value),
        target_memory_gib: workspaceContext.$("#target-memory").value
          ? Number(workspaceContext.$("#target-memory").value)
          : null,
      });
      workspaceContext.draft = null;
      workspaceContext.configurationDirty = false;
      try {
        sessionStorage.removeItem(workspaceContext.formDraftKey);
      } catch {
        /* Optional form draft. */
      }
      workspaceContext.selectedStep = null;
      await workspaceContext.reload();
    } finally {
      savingConfiguration = false;
    }
  }

  async function perform(action, returnFocus) {
    if (!action) return;
    if (action.kind === "repair-status") return workspaceContext.reload();
    if (action.kind === "configure") {
      workspaceContext.showStep(0);
      await saveConfiguration();
      return;
    }
    if (action.kind === "findings") {
      workspaceContext.showStep(workspaceContext.model.presentation.current_step - 1, true);
      return;
    }
    if (action.kind === "execution-review")
      return workspaceContext.executionReview(action.plan, workspaceContext.reload, returnFocus);
    if (action.kind === "patch-review")
      return workspaceContext.patchReview(action.repair, returnFocus);
    if (action.kind === "clarification")
      return workspaceContext.clarification(action.repair, false, returnFocus);
    const args = { ...action.arguments };
    if (action.kind === "request-repair-revision") {
      const saved = await workspaceContext.api.action("open-repair", {
        identifier: args.identifier,
      });
      const { dialog: d, body } = dialog("Review revised repair request", {
        returnFocus,
      });
      body.append(
        el(
          "p",
          `Send the retained source, prior proposal and your recorded feedback to ${workspaceContext.providerName} for a new proposal. This does not accept a patch or approve execution.`,
        ),
        details("Exact retained context and feedback", json(saved)),
      );
      const actor = actorInput(body),
        consent = approvalInput(
          body,
          "Send this revised repair request through my selected provider.",
        );
      const submit = button(
        "Request revised proposal",
        async () => {
          await workspaceContext.api.action(action.kind, {
            ...args,
            actor: actor.value.trim(),
            wait: false,
          });
          d.close();
          await workspaceContext.reload();
        },
        "primary",
      );
      sourceConsentGate({
        body,
        actor,
        consent,
        submit,
        client: workspaceContext.api,
        providerName: workspaceContext.providerName,
      });
      return;
    }
    const result = await workspaceContext.api.action(action.kind, args);
    if (action.kind === "prepare-repair")
      return workspaceContext.sourceConsent(result, true, returnFocus);
    if (action.kind === "plan" && !result.id) {
      workspaceContext.renderDraft(result);
      workspaceContext.showStep(1, true);
      return;
    }
    if (action.kind === "promote-repair") {
      workspaceContext.selectedStep = null;
      await workspaceContext.reload();
      workspaceContext.notice(
        "Accepted candidate saved as a child revision. The original source and baseline are preserved.",
      );
      return;
    }
    if (action.kind === "prepare-export") {
      await workspaceContext.reload("artifact");
      location.href = workspaceContext.api.downloadURL(result.export_id);
      return;
    }
    workspaceContext.selectedStep = null;
    await workspaceContext.reload();
  }
  return {
    perform,
    saveConfiguration,
  };
}
