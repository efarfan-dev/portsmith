/* Renders the manual Workspace step header and active operations. */
import { workflowStatus } from "../shared/view-tools.js";
import { actorInput, approvalInput, button, details, dialog, el, json, run } from "../shared/ui.js";

export function createWorkspaceSteps(workspaceContext) {
  function showStep(index, focus = false) {
    workspaceContext.selectedStep = index;
    if (workspaceContext.model) renderTaskHeader(index);
    workspaceContext.anchors.forEach((id, i) => {
      workspaceContext.$("#" + id).hidden = i !== index;
      const b = workspaceContext.$("#stage-nav").children[i]?.firstChild;
      b?.classList.toggle("active", i === index);
      if (i === index) b?.setAttribute("aria-current", "step");
      else b?.removeAttribute("aria-current");
    });
    workspaceContext.$("#previous-step").hidden = index === 0;
    if (focus && workspaceContext.model)
      try {
        sessionStorage.setItem(
          "mc-stage:" + workspaceContext.project + ":" + workspaceContext.namespace,
          JSON.stringify({ revision: workspaceContext.model.project.revision.id, index }),
        );
      } catch {}
    if (focus) {
      const heading = workspaceContext.$("#next-title");
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });
    }
  }

  const currentStatus = () => workflowStatus(workspaceContext.model, workspaceContext.provider);
  function renderTaskHeader(index) {
    const current = workspaceContext.model.presentation.current_step - 1;
    const stage = workspaceContext.model.presentation.stages[index];
    workspaceContext.$("#next-title").textContent = [
      "Inspect project",
      "Record baseline",
      "Analyze target",
      "Prepare repair",
      "Review changes",
      "Build target",
      "Verify behavior",
    ][index];
    workspaceContext.$("#state-label").textContent =
      index === current
        ? currentStatus()
        : workspaceContext.stateLabels[stage.status] || stage.status;
    workspaceContext.$("#next-detail").textContent =
      index === current
        ? workspaceContext.provider === "claude"
          ? workspaceContext.model.presentation.next_message.replaceAll("Codex", "Claude")
          : workspaceContext.model.presentation.next_message
        : `${["Saved source and inspection.", "Saved original-platform baseline.", "Saved compiler findings.", "Saved repair proposal and context.", "Saved patch decision.", "Saved target build evidence.", "Saved frozen-test comparisons."][index]} Current task: ${["upload", "baseline", "analysis", "repair", "review", "build", "verification"][current]}.`;
    const primary = workspaceContext.$("#primary-action");
    primary.hidden =
      index === current &&
      !workspaceContext.model.primary &&
      !workspaceContext.model.presentation.recovery_required;
    if (index !== current) {
      primary.textContent = "Return to current step";
      primary.disabled = false;
      primary.onclick = () => showStep(current, true);
    } else {
      primary.textContent =
        workspaceContext.model.primary?.kind === "configure"
          ? "Save environments"
          : workspaceContext.model.primary?.kind === "prepare-export" && workspaceContext.model.verified
            ? "Download verified source ZIP"
            : workspaceContext.model.presentation.action_label || "No action needed";
      primary.disabled =
        !workspaceContext.model.primary && !workspaceContext.model.presentation.recovery_required;
      primary.onclick = () =>
        run(primary, () =>
          workspaceContext.model.presentation.recovery_required
            ? workspaceContext.reload()
            : workspaceContext.perform(workspaceContext.model.primary, primary),
        );
    }
    workspaceContext.root.dataset.state = stage.status;
    workspaceContext.$("#stage-select").value = String(index);
    workspaceContext.$("#stage-count").textContent = `${index + 1} of 7`;
  }

  const operationRows = new Map();
  function renderActiveOperations(operations) {
    const box = workspaceContext.$("#active-operations"),
      pending = operations.filter((o) => !o.outcome),
      ids = new Set(pending.map((o) => o.operation.id));
    for (const [id, row] of operationRows)
      if (!ids.has(id)) {
        if (row.contains(document.activeElement))
          workspaceContext.$("#primary-action").focus({ preventScroll: true });
        row.remove();
        operationRows.delete(id);
      }
    for (const operation of pending) {
      const id = operation.operation.id;
      let row = operationRows.get(id);
      if (!row) {
        row = el("div", null, "active-operation");
        row.append(el("p", operation.state));
        operationRows.set(id, row);
        box.append(row);
      }
      row.firstChild.textContent = operation.state;
      if (operation.active && !row.querySelector("button"))
        row.append(
          button("Cancel request", async () => {
            const { dialog: d, body } = dialog("Cancel this model request", {
              returnFocus: workspaceContext.$("#primary-action"),
            });
            body.append(
              el(
                "p",
                "The saved context and attempt stay retained. A remote response may already be in progress; cancellation will not retry or switch providers.",
              ),
              details("Exact request", json(operation.operation)),
            );
            const actor = actorInput(body);
            const consent = approvalInput(
              body,
              "Cancel this exact model operation.",
            );
            const cancel = button(
              "Cancel request",
              async () => {
                if (!consent.checked || !actor.value.trim())
                  throw new Error(
                    "Identify the actor and cancellation decision.",
                  );
                await workspaceContext.api.action("cancel-model-operation", {
                  identifier: operation.operation.id,
                  actor: actor.value.trim(),
                });
                d.close();
                await workspaceContext.reload();
              },
              "danger",
            );
            cancel.disabled = true;
            const enable = () =>
              (cancel.disabled = !consent.checked || !actor.value.trim());
            actor.oninput = enable;
            consent.onchange = enable;
            body.append(cancel);
          }),
        );
      else if (!operation.active) row.querySelector("button")?.remove();
    }
  }
  return {
    currentStatus,
    renderActiveOperations,
    renderTaskHeader,
    showStep,
  };
}
