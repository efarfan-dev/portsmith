/* Renders the saved workflow and its visible panels in the older Workspace. */
import { changedSection } from "../shared/view-tools.js";
import { button, clear, details, el, json, link, platforms, run } from "../shared/ui.js";
import { lockEnvironment, mountEnvironment } from "../shared/environments.js";

export function createWorkspaceRender(workspaceContext) {
  async function render() {
    const view = workspaceContext.model.project;
    workspaceContext.$("#stage-content").hidden = false;
    const presentation = workspaceContext.model.presentation;
    workspaceContext.$("#project-title").textContent = presentation.summary.name;
    workspaceContext.$("#project-name-label").textContent =
      `Revision ${view.revision.id.slice(0, 8)}`;

    workspaceContext.$("#project-identity").textContent =
      `Saved name: ${view.project.name}\nProject ${workspaceContext.project} · revision ${view.revision.id}\nSource ${view.revision.tree_sha256}`;
    const recordedModel =
      workspaceContext.model.repair?.response?.document.metadata?.model ||
      workspaceContext.model.comparison?.provider_settings?.model;
    workspaceContext.$("#overall-status").textContent =
      workspaceContext.providerName + (recordedModel ? " · " + recordedModel : "");
    workspaceContext.$("#environment-summary").textContent =
      `Runs now: ${workspaceContext.environmentName(workspaceContext.model.settings.original)}. Target: ${workspaceContext.environmentName(workspaceContext.model.settings.target)}.`;
    if (!workspaceContext.configurationDirty) {
      platforms(
        workspaceContext.$("#original"),
        workspaceContext.capabilities.execution_platforms,
        workspaceContext.model.settings.original,
      );
      platforms(
        workspaceContext.$("#target"),
        workspaceContext.capabilities.execution_platforms,
        workspaceContext.model.settings.target,
      );
      mountEnvironment(
        "original",
        workspaceContext.capabilities.execution_platforms,
        workspaceContext.model.settings.original,
        undefined,
        workspaceContext.$,
      );
      mountEnvironment(
        "target",
        workspaceContext.capabilities.execution_platforms,
        workspaceContext.model.settings.target,
        undefined,
        workspaceContext.$,
      );
      workspaceContext.$("#options").value = JSON.stringify(workspaceContext.model.settings.options, null, 2);
      workspaceContext.$("#target-options").value = JSON.stringify(
        workspaceContext.model.settings.target_options || {},
        null,
        2,
      );
      workspaceContext.$("#target-memory").value = workspaceContext.model.settings.target_memory_gib ?? "";
    }
    if (!workspaceContext.restoredDraft) {
      workspaceContext.restoredDraft = true;
      try {
        const saved = JSON.parse(sessionStorage.getItem(workspaceContext.formDraftKey));
        if (saved?.revision === view.revision.id) {
          for (const name of workspaceContext.formFields)
            if (saved.values[name] !== undefined)
              workspaceContext.$("#" + name).value = saved.values[name];
          for (const prefix of ["original", "target"]) {
            const pending =
              saved.values[prefix + "-os"] !== undefined
                ? {
                    os: saved.values[prefix + "-os"],
                    cpu: saved.values[prefix + "-cpu"],
                  }
                : undefined;
            mountEnvironment(
              prefix,
              workspaceContext.capabilities.execution_platforms,
              saved.values[prefix],
              pending,
              workspaceContext.$,
            );
          }
          workspaceContext.configurationDirty = true;
        }
      } catch {
        /* Browser storage is optional. */
      }
    }
    workspaceContext.$("#configuration-status").textContent = workspaceContext.configurationDirty
      ? "Unsaved changes. Save environments to use them in a plan."
      : "Saved choices are restored when you reopen this project.";
    workspaceContext.$("#options").disabled = !!workspaceContext.model.baseline;
    workspaceContext.$("#original").disabled = !!workspaceContext.model.baseline;
    lockEnvironment("original", !!workspaceContext.model.baseline, workspaceContext.$);
    const nav = clear(workspaceContext.$("#stage-nav"));
    const stageSelect = clear(workspaceContext.$("#stage-select"));
    presentation.stages.forEach((stage, i) => {
      const item = el("li");
      const b = button(
        `${i + 1} ${["Upload", "Baseline", "Analyze", "Repair", "Review", "Build", "Verify"][i]}`,
        () => workspaceContext.showStep(i, true),
        "quiet",
      );
      const status =
        i === presentation.current_step - 1
          ? workspaceContext.currentStatus()
          : workspaceContext.stateLabels[stage.status];
      const receipt =
        i === 1 ? workspaceContext.model.baseline : i === 2 ? workspaceContext.model.analysis : null;
      const displayedStatus =
        workspaceContext.model.project.workflow_branch &&
        receipt?.result &&
        !receipt.plan.workflow_branch
          ? i === 1
            ? "Reused frozen baseline"
            : "Reused compiler evidence"
          : status;
      b.title = displayedStatus;
      b.setAttribute(
        "aria-label",
        `Step ${i + 1}: ${stage.name}. ${displayedStatus}`,
      );
      if (["completed", "not_needed"].includes(stage.status))
        b.classList.add("done");
      if (stage.status === "waiting") b.classList.add("waiting");
      stageSelect.append(
        new Option(`${i + 1}. ${stage.name} · ${displayedStatus}`, String(i)),
      );
      item.append(b);
      nav.append(item);
      item.dataset.state = stage.status;
      b.append(el("span", displayedStatus, "stage-status"));
    });
    workspaceContext.$("#state-label").textContent =
      `${presentation.status === "ready" ? "Next step" : "Step"} ${presentation.current_step} of 7 · ${presentation.status_label}`;
    workspaceContext.$("#next-title").textContent =
      presentation.stages[presentation.current_step - 1].name;
    workspaceContext.$("#next-detail").textContent = presentation.next_message;
    const primary = workspaceContext.$("#primary-action");
    primary.textContent =
      workspaceContext.model.primary?.kind === "configure"
        ? "Save environments"
        : presentation.action_label || "No action needed";
    primary.disabled = !workspaceContext.model.primary && !presentation.recovery_required;
    primary.onclick = () =>
      run(primary, () =>
        presentation.recovery_required
          ? workspaceContext.reload()
          : workspaceContext.perform(workspaceContext.model.primary, primary),
      );
    const inspection = clear(workspaceContext.$("#inspection-summary"));
    const summary = presentation.summary;
    inspection.append(
      el(
        "p",
        `${summary.build_system} · ${summary.source_count} source files · ${summary.file_count} files kept`,
      ),
      el("p", summary.tests, "helper"),
    );
    if (summary.missing.length) {
      const list = el("ul");
      for (const message of summary.missing) list.append(el("li", message));
      inspection.append(
        details(
          workspaceContext.model.baseline
            ? "Notes from the initial inspection"
            : "Items to review",
          list,
        ),
      );
    }
    const inspectionDetails = clear(workspaceContext.$("#inspection-details"));
    const notes = el("ul");
    for (const note of summary.notes) notes.append(el("li", note));
    if (summary.notes.length)
      inspectionDetails.append(details("Build and test notes", notes));
    inspectionDetails.append(
      details("View technical inspection", json(view.inspection)),
    );
    workspaceContext.showStep(workspaceContext.selectedStep ?? presentation.current_step - 1);
    const selectedSource = workspaceContext.$("#source-select").value;
    clear(workspaceContext.$("#source-select"));
    for (const name of workspaceContext.sourceNames())
      workspaceContext.$("#source-select").append(new Option(name, name));
    if (workspaceContext.sourceNames().includes(selectedSource))
      workspaceContext.$("#source-select").value = selectedSource;
    workspaceContext.execution(
      workspaceContext.$("#baseline-content"),
      workspaceContext.model.baseline || view.baselines?.at(-1),
      "baseline",
    );
    workspaceContext.execution(workspaceContext.$("#analysis-content"), workspaceContext.model.analysis, "analysis");
    workspaceContext.execution(workspaceContext.$("#build-content"), workspaceContext.model.build, "build");
    workspaceContext.execution(workspaceContext.$("#verification-content"), workspaceContext.model.verification, "verification");
    if (
      changedSection(workspaceContext.$("#repair-content"), [
        workspaceContext.model.repair,
        view.source_promotion,
        workspaceContext.model.verified,
        workspaceContext.model.analysis?.analysis?.compilation.succeeded,
      ])
    ) {
      const repair = clear(workspaceContext.$("#repair-content"));
      const review = clear(workspaceContext.$("#review-content"));
      if (workspaceContext.model.repair) {
        const r = workspaceContext.model.repair;
        if (view.source_promotion)
          repair.append(
            el(
              "p",
              view.source_promotion
                ? workspaceContext.model.verified
                  ? "Accepted changes · passed the saved checks"
                  : "Accepted changes saved · not verified yet"
                : workspaceContext.stateLabels[workspaceContext.model.presentation.stages[3].status],
              "badge",
            ),
          );
        if (r.proposal) {
          repair.append(
            el("p", r.proposal.document.response.explanation),
            details(
              "Saved behavior contract and actual clarification answers",
              json(r.request.document.user_answers),
            ),
            details(
              "Exact proposed diff",
              el(
                "pre",
                r.proposal.document.diff ||
                  (r.proposal.document.response.decision === "needs_information"
                    ? "Answer the questions before a patch can be proposed."
                    : "No source changes were proposed."),
                "code",
              ),
            ),
            details(
              "Behavior and comparison implications",
              json(r.proposal.document.response.comparison),
            ),
          );
          review.append(
            el("p", r.proposal.document.response.explanation),
            el(
              "p",
              r.review
                ? "Decision: " + r.review.document.decision.replaceAll("_", " ")
                : r.proposal.document.response.decision === "no_change"
                  ? "No source changes were proposed. No patch decision is required."
                  : r.proposal.document.response.decision ===
                      "needs_information"
                    ? "Answer the questions before reviewing a patch."
                    : "A patch is waiting for your review.",
            ),
          );
          if (r.proposal.document.response.decision === "patch" && r.review)
            review.append(
              button(
                r.review ? "View reviewed patch" : "Review changes",
                (opener) => workspaceContext.patchReview(r, opener),
              ),
            );
        }
        if (r.failure)
          repair.append(details("View failure details", json(r.failure)));
      } else
        repair.append(
          el(
            "p",
            workspaceContext.model.project.source_promotion
              ? "Accepted source is saved; see its parent proposal and evidence."
              : workspaceContext.model.analysis?.analysis?.compilation.succeeded
                ? "No source repair required for this analyzed revision."
                : "No source proposal exists.",
            "muted",
          ),
        );
      if (!workspaceContext.model.repair)
        review.append(
          el(
            "p",
            workspaceContext.model.analysis?.analysis?.compilation.succeeded
              ? "No patch is needed for this target check."
              : "No patch is available for review yet.",
            "muted",
          ),
        );
    }
    clear(workspaceContext.$("#test-provenance")).append(json(view.test_advice || []));
    workspaceContext.$("#test-provenance").closest("details").hidden = !(view.test_advice || [])
      .length;
    const dl = clear(workspaceContext.$("#downloads"));
    const older = workspaceContext.model.exports.filter(
      (record) =>
        ![workspaceContext.model.downloads?.source_id, workspaceContext.model.downloads?.report_id].includes(
          record.id,
        ),
    );
    if (older.length) {
      const history = details(
        "Earlier artifacts and partial assessments",
        el("div"),
      );
      dl.append(history);
      for (const record of older) {
        const pdf = record.kind === "pdf-report",
          meta = record.document.metadata || {};
        history.lastChild.append(
          link(
            (pdf ? "Report" : "Source ZIP") +
              " · " +
              (meta.verified
                ? "earlier verified version"
                : "unverified / partial") +
              " · " +
              record.id.slice(0, 8),
            workspaceContext.api.downloadURL(record.id, pdf ? "report" : "export"),
          ),
        );
      }
    }
    workspaceContext.$("#export-source").hidden = false;
    workspaceContext.$("#export-source").textContent = workspaceContext.model.verified
      ? "Download verified source ZIP"
      : workspaceContext.model.project.revision.parent_id
        ? "Download accepted source ZIP · unverified"
        : "Download original source ZIP · unverified";
    workspaceContext.$("#export-report").textContent = workspaceContext.model.downloads?.report_id
      ? "Download report"
      : "Create report";
    clear(workspaceContext.$("#annotations"));
    for (const saved of workspaceContext.model.annotation_views || []) {
      workspaceContext.$("#annotations").append(el("p", saved.state, "helper"));
      if (saved.failure || saved.error)
        workspaceContext.$("#annotations").append(json(saved.failure?.document || saved.error));
      if (!saved.result) continue;
      const reply = saved.result.document.reply;
      workspaceContext.$("#annotations").append(
        el("p", reply.overview),
        details("Reading-view limitations", json(reply.limitations)),
      );
      for (const item of reply.annotations) {
        const row = el("div", null, "annotation");
        row.append(
          button(
            `${item.path}:${item.line}`,
            () => workspaceContext.openSource(item.path, item.line),
            "quiet",
          ),
          el("p", item.english),
        );
        workspaceContext.$("#annotations").append(row);
      }
    }

    workspaceContext.renderTaskHeader(workspaceContext.selectedStep ?? presentation.current_step - 1);
    if (workspaceContext.draft || workspaceContext.model.test_plan) workspaceContext.renderDraft(workspaceContext.draft || workspaceContext.model.test_plan);
    else {
      clear(workspaceContext.$("#draft-content"));
      if (workspaceContext.model.planning_error)
        workspaceContext.$("#draft-content").append(
          el(
            "p",
            "The build plan needs attention: " + workspaceContext.model.planning_error,
            "error",
          ),
        );
    }
  }
  return {
    render,
  };
}
