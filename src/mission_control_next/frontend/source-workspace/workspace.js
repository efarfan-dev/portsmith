/* Runs the manual review and execution controls on the older Workspace page. */
import * as defaultAPI from "../shared/api-client.js";
import { prepareView, restoreReadingPosition, saveReadingPosition } from "../shared/view-tools.js";
import { notice as globalNotice } from "../shared/ui.js";
import { createReviewDialogs, executionReview as sharedExecutionReview } from "../workbench/reviews.js";
import { renderTranslations } from "./translation.js";
import { createWorkspaceSteps } from "./workspace-steps.js";
import { createWorkspaceExecution } from "./workspace-execution.js";
import { createWorkspaceSource } from "./workspace-source.js";
import { createWorkspaceActions } from "./workspace-actions.js";
import { createWorkspaceRender } from "./workspace-render.js";
import { createWorkspaceStart } from "./workspace-start.js";
export function createWorkflow(
  root,
  {
    project,
    client = defaultAPI,
    provider = "codex",
    namespace = "workflow",
    revision = null,
    onModel = () => {},
    onActivity = () => {},
    onContext = () => {},
  } = {},
) {
  const workspaceContext = {
    get $() { return $; },
    get anchors() { return anchors; },
    get api() { return api; },
    get capabilities() { return capabilities; },
    set capabilities(next) { capabilities = next; },
    get clarification() { return clarification; },
    get clearPollingFailure() { return clearPollingFailure; },
    set clearPollingFailure(next) { clearPollingFailure = next; },
    get configurationDirty() { return configurationDirty; },
    set configurationDirty(next) { configurationDirty = next; },
    get currentStatus() { return steps.currentStatus; },
    get disposed() { return disposed; },
    get draft() { return draft; },
    set draft(next) { draft = next; },
    get environmentName() { return environmentName; },
    get execution() { return executions.execution; },
    get executionReview() { return executionReview; },
    get formDraftKey() { return formDraftKey; },
    get formFields() { return formFields; },
    get model() { return model; },
    get namespace() { return namespace; },
    get notice() { return notice; },
    get onActivity() { return onActivity; },
    get onContext() { return onContext; },
    get openSource() { return source.openSource; },
    get patchReview() { return patchReview; },
    get perform() { return actions.perform; },
    get polling() { return polling; },
    set polling(next) { polling = next; },
    get project() { return project; },
    get provider() { return provider; },
    get providerName() { return providerName; },
    get reload() { return reload; },
    get renderActiveOperations() { return steps.renderActiveOperations; },
    get renderDraft() { return source.renderDraft; },
    get renderTaskHeader() { return steps.renderTaskHeader; },
    get requestArgs() { return requestArgs; },
    get restoredDraft() { return restoredDraft; },
    set restoredDraft(next) { restoredDraft = next; },
    get root() { return root; },
    get saveConfiguration() { return actions.saveConfiguration; },
    get seenOperations() { return seenOperations; },
    get selectedStep() { return selectedStep; },
    set selectedStep(next) { selectedStep = next; },
    get showStep() { return steps.showStep; },
    get sourceConsent() { return sourceConsent; },
    get sourceNames() { return sourceNames; },
    get stateLabels() { return stateLabels; },
    get timer() { return timer; },
    set timer(next) { timer = next; },
  };

  const api = client;
  const $ = prepareView(root, namespace);
  root.dataset.loading = "true";
  const providerName = provider === "claude" ? "Claude" : "Codex";
  root.setAttribute("aria-label", providerName + " workflow");
  $("#overall-status").textContent = providerName;
  const executionReview = (plan, done, opener) =>
    sharedExecutionReview(plan, done, opener, api);
  let disposed = false,
    timer,
    lastProjection;
  const notice = (message, error = false) => {
    const node = $("#workflow-notice");
    if (!node) return globalNotice(message, error);
    node.textContent = message;
    node.hidden = false;
    node.classList.toggle("error", error);
    return () => {
      if (node.textContent === message) node.hidden = true;
    };
  };
  let model,
    capabilities,
    draft,
    polling = false,
    clearPollingFailure = null,
    configurationDirty = false,
    selectedStep = null;
  let restoredDraft = false;
  const formFields = [
    "original",
    "original-os",
    "original-cpu",
    "target",
    "target-os",
    "target-cpu",
    "options",
    "target-options",
    "target-memory",
  ];
  const formDraftKey = "environment-form:" + project + ":" + namespace;
  const anchors = [
    "inspect",
    "baseline",
    "analysis",
    "repair",
    "review",
    "build",
    "verification",
  ];
  const stateLabels = {
    not_started: "Not started",
    unknown: "Needs review",
    ready: "Ready",
    running: "Running",
    waiting: "Waiting for a decision",
    completed: "Completed",
    failed: "Failed",
    not_needed: "Not needed",
  };
  const steps = createWorkspaceSteps(workspaceContext);

  function environmentName(id) {
    const p = capabilities.execution_platforms[id];
    if (!p) return "Not chosen";
    return `${p.os === "macos" ? "macOS" : "Linux"} · ${p.cpu === "arm64" ? "ARM64" : p.cpu === "x86_64" ? "Intel / AMD 64-bit" : p.cpu}`;
  }
  const sourceNames = () => model.project.manifest.files.map((f) => f.path);
  const requestArgs = () => ({
    project,
    revision: model.project.revision.id,
    platform: model.settings.original,
    options: model.settings.options,
  });

  const { patchReview, clarification, sourceConsent } = createReviewDialogs({
    project,
    client: api,
    providerName,
    getModel: () => model,
    requestArgs,
    reload,
    clearDraft: () => {
      draft = null;
    },
  });

  const executions = createWorkspaceExecution(workspaceContext);

  const source = createWorkspaceSource(workspaceContext);

  const actions = createWorkspaceActions(workspaceContext);

  const page = createWorkspaceRender(workspaceContext);

  const seenOperations = new Set();
  async function reload(reason = "action") {
    await api.state();
    const next = await api.get(
      "/api/workspace?" + new URLSearchParams(revision ? { project, revision } : { project }),
    );
    if (disposed) return;
    const saved = saveReadingPosition(root);
    const projection = JSON.stringify(next);
    model = next;
    if (selectedStep === null)
      try {
        const savedStage = JSON.parse(
          sessionStorage.getItem("mc-stage:" + project + ":" + namespace),
        );
        if (
          savedStage?.revision === model.project.revision.id &&
          Number.isInteger(savedStage.index) &&
          savedStage.index >= 0 &&
          savedStage.index < 7
        )
          selectedStep = savedStage.index;
      } catch {}
    if (reason !== "poll" || projection !== lastProjection) {
      draft = null;
      await page.render();
      renderTranslations(model, { $, api });
      if (reason === "poll") restoreReadingPosition(root, saved);
    }
    root.dataset.loading = "false";
    lastProjection = projection;
    onModel(model, { reason, stage: selectedStep, provider, client: api });
    clearPollingFailure?.();
    clearPollingFailure = null;
  }
  const startup = createWorkspaceStart(workspaceContext);

  const ready = startup.start().catch((error) => {
    notice(error.message, true);
    $("#state-label").textContent = "Could not open project";
    $("#next-title").textContent = "Your saved work has not been changed";
    $("#next-detail").textContent =
      "Check that Portsmith is running, then reopen this project. Settings remains available.";
    const primary = $("#primary-action");
    primary.textContent = "Reopen project";
    primary.disabled = false;
    primary.onclick = () => location.reload();
  });
  return {
    ready,
    reload,
    getModel: () => model,
    showStep: steps.showStep,
    getStage: () => selectedStep,
    client: api,
    provider,
    destroy() {
      disposed = true;
      clearInterval(timer);
    },
  };
}
