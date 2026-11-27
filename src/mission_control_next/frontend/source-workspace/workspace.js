import { icon } from "../shared/icons.js";
import { openEvidence } from "./evidence.js";
import { capturedStages } from "../shared/readable.js";
import { sourceConsentGate } from "../shared/consent.js";
import * as defaultAPI from "../shared/api-client.js";
import {
  workflowStatus,
  changedSection,
  prepareView,
  saveReadingPosition,
  restoreReadingPosition,
} from "../shared/view-tools.js";
import {
  button,
  clear,
  details,
  dialog,
  el,
  json,
  link,
  notice as globalNotice,
  platforms,
  run,
  stat,
  actorInput,
  approvalInput,
} from "../shared/ui.js";
import {
  executionReview as sharedExecutionReview,
  createReviewDialogs,
} from "../workbench/reviews.js";
import { mountTranslation, renderTranslations } from "./translation.js";
import { mountMemory } from "./memory.js";
import { mountEnvironment, lockEnvironment } from "../shared/environments.js";
export function createWorkflow(
  root,
  {
    project,
    client = defaultAPI,
    provider = "codex",
    namespace = "workflow",
    revision = null,
    onPromotion = null,
    onModel = () => {},
    onActivity = () => {},
    onContext = () => {},
  } = {},
) {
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
  function showStep(index, focus = false) {
    selectedStep = index;
    if (model) renderTaskHeader(index);
    anchors.forEach((id, i) => {
      $("#" + id).hidden = i !== index;
      const b = $("#stage-nav").children[i]?.firstChild;
      b?.classList.toggle("active", i === index);
      if (i === index) b?.setAttribute("aria-current", "step");
      else b?.removeAttribute("aria-current");
    });
    $("#previous-step").hidden = index === 0;
    if (focus && model)
      try {
        sessionStorage.setItem(
          "mc-stage:" + project + ":" + namespace,
          JSON.stringify({ revision: model.project.revision.id, index }),
        );
      } catch {}
    if (focus) {
      const heading = $("#next-title");
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });
    }
  }

  const currentStatus = () => workflowStatus(model, provider);
  function renderTaskHeader(index) {
    const current = model.presentation.current_step - 1;
    const stage = model.presentation.stages[index];
    $("#next-title").textContent = [
      "Inspect project",
      "Record baseline",
      "Analyze target",
      "Prepare repair",
      "Review changes",
      "Build target",
      "Verify behavior",
    ][index];
    $("#state-label").textContent =
      index === current
        ? currentStatus()
        : stateLabels[stage.status] || stage.status;
    $("#next-detail").textContent =
      index === current
        ? provider === "claude"
          ? model.presentation.next_message.replaceAll("Codex", "Claude")
          : model.presentation.next_message
        : `${["Saved source and inspection.", "Saved original-platform baseline.", "Saved compiler findings.", "Saved repair proposal and context.", "Saved patch decision.", "Saved target build evidence.", "Saved frozen-test comparisons."][index]} Current task: ${["upload", "baseline", "analysis", "repair", "review", "build", "verification"][current]}.`;
    const primary = $("#primary-action");
    primary.hidden =
      index === current &&
      !model.primary &&
      !model.presentation.recovery_required;
    if (index !== current) {
      primary.textContent = "Return to current step";
      primary.disabled = false;
      primary.onclick = () => showStep(current, true);
    } else {
      primary.textContent =
        model.primary?.kind === "configure"
          ? "Save environments"
          : model.primary?.kind === "prepare-export" && model.verified
            ? "Download verified source ZIP"
            : model.presentation.action_label || "No action needed";
      primary.disabled =
        !model.primary && !model.presentation.recovery_required;
      primary.onclick = () =>
        run(primary, () =>
          model.presentation.recovery_required
            ? reload()
            : perform(model.primary, primary),
        );
    }
    root.dataset.state = stage.status;
    $("#stage-select").value = String(index);
    $("#stage-count").textContent = `${index + 1} of 7`;
  }

  const operationRows = new Map();
  function renderActiveOperations(operations) {
    const box = $("#active-operations"),
      pending = operations.filter((o) => !o.outcome),
      ids = new Set(pending.map((o) => o.operation.id));
    for (const [id, row] of operationRows)
      if (!ids.has(id)) {
        if (row.contains(document.activeElement))
          $("#primary-action").focus({ preventScroll: true });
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
              returnFocus: $("#primary-action"),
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
                await api.action("cancel-model-operation", {
                  identifier: operation.operation.id,
                  actor: actor.value.trim(),
                });
                d.close();
                await reload();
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

  function comparisonTable(comparison) {
    const box = el("div");
    const table = el("table");
    const head = el("thead"),
      header = el("tr"),
      body = el("tbody");
    for (const title of ["Check", "Original", "Target", "Comparison"]) {
      const cell = el("th", title);
      cell.scope = "col";
      header.append(cell);
    }
    head.append(header);
    for (const check of comparison.checks || []) {
      const names = check.expected?.names || [check.name];
      for (const name of names) {
        const row = el("tr");
        const describe = (value) =>
          !value
            ? "No result"
            : value.names
              ? value.names.includes(name)
                ? value.passed
                  ? "Suite passed"
                  : "Suite did not pass"
                : "Missing test"
              : "Exit " + value.exit_code;
        for (const text of [
          name,
          describe(check.expected),
          describe(check.actual),
          check.matched ? "Matched" : "Did not match",
        ])
          row.append(el("td", text));
        body.append(row);
      }
    }
    table.append(head, body);
    box.append(table, el("p", comparison.policy, "helper"));
    return box;
  }

  function execution(box, saved, projection) {
    const cached = projection === "build" && model.cached_build;
    const phase = { baseline: 1, analysis: 2, build: 5, verification: 6 }[
      projection
    ];
    if (
      !changedSection(box, [
        saved,
        projection,
        model.presentation.stages[phase].status,
        model.project.workflow_branch,
        cached,
      ])
    )
      return;
    clear(box);
    if (cached)
      box.append(
        el(
          "p",
          `Cached artifact reuse; no fresh build. Receipt belongs to project ${saved.plan.document.project_id}, revision ${saved.plan.revision_id}. Current behavior still requires separately reviewed verification.`,
          "warning",
        ),
      );
    if (!saved) {
      box.append(
        el(
          "p",
          "Not run yet. Follow the next action above when you are ready.",
          "muted",
        ),
      );
      return;
    }
    const status =
      model.presentation.stages[
        { baseline: 1, analysis: 2, build: 5, verification: 6 }[projection]
      ].status;
    if (
      model.project.workflow_branch &&
      ["baseline", "analysis"].includes(projection) &&
      !saved.plan.workflow_branch
    )
      box.append(
        el(
          "p",
          `Reused ${projection === "baseline" ? "original baseline" : "unchanged-source compiler evidence"} · receipt ${saved.plan.id.slice(0, 8)}. No job or model was rerun for this branch.`,
          "helper",
        ),
      );
    if (saved.claim && !saved.result)
      box.append(
        el(
          "p",
          saved.last_error
            ? "Progress is unavailable. Check your connections, then check this same task. Your source is saved; no new task will be submitted."
            : !saved.run
              ? "Confirming this saved request with GitHub. No second job will be submitted."
              : saved.run.status === "queued"
                ? "Queued on GitHub. You can leave and reopen this project safely."
                : saved.run.status === "completed"
                  ? "GitHub has finished. Importing the saved logs and results."
                  : "Running on GitHub. You can leave and reopen this project safely.",
        ),
      );
    if (status === "failed")
      box.append(
        el(
          "p",
          "This operation did not pass. Your saved source and original observations are preserved. Read the logs below before deciding what to do next.",
          "warning",
        ),
      );
    if (saved.claim && !saved.result)
      box.append(
        button("Review cancellation", async (returnFocus) => {
          const prepared = await api.action("prepare-execution-cancellation", {
            plan_id: saved.plan.id,
          });
          const { dialog: d, body } = dialog(
            "Cancel this existing GitHub run",
            {
              returnFocus,
            },
          );
          if (!prepared.ready) {
            body.append(el("p", prepared.state));
            return;
          }
          body.append(
            el("p", prepared.scope.notice),
            details(
              "Exact run, repository and cancellation scope",
              json(prepared.scope),
            ),
          );
          const actor = actorInput(body),
            consent = approvalInput(
              body,
              "Request cancellation of this exact saved run once.",
            );
          const submit = button(
            "Request cancellation",
            async () => {
              const value = await api.action("cancel-execution", {
                identifier: prepared.review.id,
                approved_hash: prepared.review_sha256,
                actor: actor.value.trim(),
              });
              d.close();
              notice(value.state);
              await reload();
            },
            "danger",
          );
          submit.disabled = true;
          const enable = () =>
            (submit.disabled = !consent.checked || !actor.value.trim());
          actor.oninput = consent.onchange = enable;
          body.append(submit);
        }),
      );
    const result = saved.result?.document;
    const data = saved[projection] || result?.summary;
    const run = result?.run || saved.run;
    if (run?.html_url) box.append(link("GitHub run " + run.id, run.html_url));
    if (data) {
      const outcomes = {
        dependency_setup_failure:
          "Dependency setup failed. This does not establish a source compatibility problem.",
        configuration_failure:
          "Build configuration failed. Review the setup and linker/compiler settings.",
        source_compilation_failure:
          "The compiler reported source errors for this target.",
        linker_failure:
          "Linking failed. Read the missing symbol or library details below.",
        execution_resource_or_cleanup_failure:
          "The execution could not finish safely within its limits. This is not a verified source finding.",
        ir_generation_failure:
          "LLVM IR could not be generated. See the saved build outcome and analysis logs separately.",
      };
      if (outcomes[data.outcome])
        box.append(el("p", outcomes[data.outcome], "warning"));
      const grid = el("div", null, "stat-grid");
      if (data.compilation)
        grid.append(
          stat(
            "Compilation",
            data.compilation.succeeded ? "Succeeded" : "Failed / not completed",
          ),
          stat("Build exit", data.compilation.exit_code),
        );
      if ("verified" in data)
        grid.append(
          stat(
            "Frozen behavior comparison",
            data.verified ? "Verified for frozen inputs" : "Not verified",
          ),
        );
      if (data.sanitizers)
        grid.append(stat("Sanitizers", data.sanitizers.state));
      box.append(grid);
      if (data.llvm_ir)
        box.append(
          el(
            "p",
            `LLVM IR: ${data.llvm_ir.available_count} available. ${data.llvm_ir.explanation}`,
            "helper",
          ),
        );
      for (const finding of data.findings || []) {
        const row = el(
          "div",
          null,
          "finding " + (finding.severity.includes("error") ? "error" : ""),
        );
        const loc = finding.location;
        row.append(
          el("p", finding.severity + ": " + finding.message),
          el(
            "span",
            loc
              ? `${loc.original_path || loc.raw_path}:${loc.line ?? ""}:${loc.column ?? ""}`
              : "See raw log",
            "mono",
          ),
        );
        if (loc?.original_path)
          row.append(
            button("Open source line", () =>
              openSource(
                loc.original_path,
                loc.line,
                saved.plan.revision_id,
                saved.plan.document.project_id,
              ),
            ),
          );
        box.append(row);
      }
      if (data.comparison) {
        box.append(comparisonTable(data.comparison));
        box.append(
          details(
            "Frozen comparison: actual observations and retained assertions",
            json(data.comparison),
          ),
        );
      }
      box.append(
        details(
          "Compiler/runtime environment, dependencies and sanitizer evidence",
          json({
            environment: data.environment,
            dependencies: data.dependencies,
            sanitizers: data.sanitizers,
          }),
        ),
        details(
          "Coverage / limitations",
          json(data.coverage || data.scope || saved.plan.document.scope || {}),
        ),
        details(
          "Original captured commands, streams and exit codes",
          capturedStages(data.stages || []),
        ),
      );
    }
    if (saved.last_error)
      box.append(details("Saved recovery problem", json(saved.last_error)));
    if (saved.result)
      box.append(
        button("Evidence", (opener) => openEvidence(saved, opener, api)),
      );
  }

  async function openSource(
    path,
    line,
    revision = model.project.revision.id,
    sourceProject = project,
  ) {
    showStep(0);
    const sourceView =
      sourceProject === project && revision === model.project.revision.id
        ? model.project
        : await api.get(
            "/api/project?" +
              new URLSearchParams({ id: sourceProject, revision }),
          );
    if (!sourceView.manifest.files.some((file) => file.path === path)) {
      notice(
        "That compiler path refers to the preserved parent revision or generated source. Inspect its exact execution evidence.",
      );
      return;
    }
    $("#source-select").value = path;
    const response = await fetch(api.sourceURL(sourceProject, path, revision));
    if (!response.ok) throw new Error("Saved source unavailable.");
    const text = await response.text();
    $("#viewed-source").textContent =
      `${path} · referenced project ${sourceProject} · exact saved revision ${revision}`;
    const code = clear($("#source-code"));
    text.split("\n").forEach((value, i) => {
      const row = el("span", null, "source-line");
      row.dataset.key = "source-L" + (i + 1);
      row.id = namespace + "-source-L" + (i + 1);
      row.append(
        el("span", String(i + 1), "line-no"),
        document.createTextNode(value),
      );
      code.append(row);
    });
    code.closest("details").open = true;
    if (line) {
      onContext({
        model,
        stage: selectedStep,
        source: { path, line, revision },
        client: api,
        provider,
      });
      $("#source-L" + line)?.scrollIntoView({ block: "center" });
    }
  }

  function renderDraft(value) {
    draft = value;
    const box = clear($("#draft-content"));
    box.append(el("h3", "Review the build and test plan"));
    const missing = value.missing_configuration || [];
    if (missing.length) {
      box.append(el("p", "The plan needs more information:", "warning"));
      const list = el("ul");
      for (const message of missing) list.append(el("li", message));
      box.append(list);
    }
    const configuration = value.configuration || {};
    box.append(
      el(
        "p",
        `Build: ${configuration.build?.system || "Review build configuration"}. Tests and commands are listed below.`,
      ),
    );
    const checks = el("ul");
    for (const check of value.checks || []) {
      const row = el("li");
      row.append(
        el("strong", check.name),
        el("p", check.behavior),
        details(
          "Inputs",
          json({ command: check.command, stdin: check.inputs?.stdin }),
        ),
      );
      checks.append(row);
    }
    if (checks.children.length) box.append(checks);
    if (value.test_assumptions?.length) {
      const assumptions = el("ul");
      for (const text of value.test_assumptions)
        assumptions.append(el("li", text));
      box.append(details("Test assumptions", assumptions));
    }
    box.append(
      details(
        "Discovered configuration, dependencies and proposed commands",
        json(value),
      ),
    );
    const advice = [...(model.project.test_advice || [])]
      .reverse()
      .find((r) => r.kind === "advice-result");
    if (model.presentation.recovery_required) return;
    const primary = $("#primary-action");
    if (advice?.document.proposal.state === "needs_information") {
      primary.textContent = "Answer test questions";
      primary.onclick = () =>
        run(primary, () => clarification(advice, true, primary));
      $("#next-detail").textContent =
        `${providerName} needs more information before it can suggest meaningful tests. Your source has not changed.`;
    } else if (
      (value.missing_configuration || []).some((x) =>
        x.startsWith("Suitable existing tests absent."),
      )
    ) {
      primary.textContent = `Suggest tests with ${providerName}`;
      primary.onclick = () =>
        run(primary, async () => {
          const prepared = await api.action(
            "prepare-test-advice",
            requestArgs(),
          );
          return sourceConsent(prepared, false, primary);
        });
      $("#next-detail").textContent =
        `No suitable tests were supplied. Review what will be shared with ${providerName} to suggest checks. Later execution needs separate review.`;
    } else if (missing.length) {
      const connectionMissing = missing.some((x) =>
        x.includes("GitHub account"),
      );
      primary.textContent = connectionMissing
        ? "Open Settings"
        : "Review build settings";
      primary.onclick = () => {
        if (connectionMissing)
          document.getElementById("settings-button").click();
        else {
          showStep(0);
          $("#options").closest("details").open = true;
          $("#options").focus();
        }
      };
      $("#next-detail").textContent = connectionMissing
        ? "Connect GitHub and choose your execution repository in Settings. The project and test plan stay saved here."
        : "Review the items below and supply the required build settings. Nothing has run.";
    }
  }

  let savingConfiguration = false;
  async function saveConfiguration() {
    if (savingConfiguration || !$("#configuration-form").reportValidity())
      return;
    savingConfiguration = true;
    try {
      await api.action("configure-project", {
        project,
        revision: model.project.revision.id,
        original: $("#original").value,
        target: $("#target").value,
        options: JSON.parse($("#options").value),
        target_options: JSON.parse($("#target-options").value),
        target_memory_gib: $("#target-memory").value
          ? Number($("#target-memory").value)
          : null,
      });
      draft = null;
      configurationDirty = false;
      try {
        sessionStorage.removeItem(formDraftKey);
      } catch {
        /* Optional form draft. */
      }
      selectedStep = null;
      await reload();
    } finally {
      savingConfiguration = false;
    }
  }

  async function perform(action, returnFocus) {
    if (!action) return;
    if (action.kind === "repair-status") return reload();
    if (action.kind === "configure") {
      showStep(0);
      await saveConfiguration();
      return;
    }
    if (action.kind === "findings") {
      showStep(model.presentation.current_step - 1, true);
      return;
    }
    if (action.kind === "execution-review")
      return executionReview(action.plan, reload, returnFocus);
    if (action.kind === "patch-review")
      return patchReview(action.repair, returnFocus);
    if (action.kind === "clarification")
      return clarification(action.repair, false, returnFocus);
    const args = { ...action.arguments };
    if (action.kind === "request-repair-revision") {
      const saved = await api.action("open-repair", {
        identifier: args.identifier,
      });
      const { dialog: d, body } = dialog("Review revised repair request", {
        returnFocus,
      });
      body.append(
        el(
          "p",
          `Send the retained source, prior proposal and your recorded feedback to ${providerName} for a new proposal. This does not accept a patch or approve execution.`,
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
          await api.action(action.kind, {
            ...args,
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
        submit,
        client: api,
        providerName,
      });
      return;
    }
    const result = await api.action(action.kind, args);
    if (action.kind === "prepare-repair")
      return sourceConsent(result, true, returnFocus);
    if (action.kind === "plan" && !result.id) {
      renderDraft(result);
      showStep(1, true);
      return;
    }
    if (action.kind === "promote-repair") {
      selectedStep = null;
      await reload();
      notice(
        "Accepted candidate saved as a child revision. The original source and baseline are preserved.",
      );
      return;
    }
    if (action.kind === "prepare-export") {
      await reload("artifact");
      location.href = api.downloadURL(result.export_id);
      return;
    }
    selectedStep = null;
    await reload();
  }

  async function render() {
    const view = model.project;
    $("#stage-content").hidden = false;
    const presentation = model.presentation;
    $("#project-title").textContent = presentation.summary.name;
    $("#project-name-label").textContent =
      `Revision ${view.revision.id.slice(0, 8)}`;

    $("#project-identity").textContent =
      `Saved name: ${view.project.name}\nProject ${project} · revision ${view.revision.id}\nSource ${view.revision.tree_sha256}`;
    const recordedModel =
      model.repair?.response?.document.metadata?.model ||
      model.comparison?.provider_settings?.model;
    $("#overall-status").textContent =
      providerName + (recordedModel ? " · " + recordedModel : "");
    $("#environment-summary").textContent =
      `Runs now: ${environmentName(model.settings.original)}. Target: ${environmentName(model.settings.target)}.`;
    if (!configurationDirty) {
      platforms(
        $("#original"),
        capabilities.execution_platforms,
        model.settings.original,
      );
      platforms(
        $("#target"),
        capabilities.execution_platforms,
        model.settings.target,
      );
      mountEnvironment(
        "original",
        capabilities.execution_platforms,
        model.settings.original,
        undefined,
        $,
      );
      mountEnvironment(
        "target",
        capabilities.execution_platforms,
        model.settings.target,
        undefined,
        $,
      );
      $("#options").value = JSON.stringify(model.settings.options, null, 2);
      $("#target-options").value = JSON.stringify(
        model.settings.target_options || {},
        null,
        2,
      );
      $("#target-memory").value = model.settings.target_memory_gib ?? "";
    }
    if (!restoredDraft) {
      restoredDraft = true;
      try {
        const saved = JSON.parse(sessionStorage.getItem(formDraftKey));
        if (saved?.revision === view.revision.id) {
          for (const name of formFields)
            if (saved.values[name] !== undefined)
              $("#" + name).value = saved.values[name];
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
              capabilities.execution_platforms,
              saved.values[prefix],
              pending,
              $,
            );
          }
          configurationDirty = true;
        }
      } catch {
        /* Browser storage is optional. */
      }
    }
    $("#configuration-status").textContent = configurationDirty
      ? "Unsaved changes. Save environments to use them in a plan."
      : "Saved choices are restored when you reopen this project.";
    $("#options").disabled = !!model.baseline;
    $("#original").disabled = !!model.baseline;
    lockEnvironment("original", !!model.baseline, $);
    const nav = clear($("#stage-nav"));
    const stageSelect = clear($("#stage-select"));
    presentation.stages.forEach((stage, i) => {
      const item = el("li");
      const b = button(
        `${i + 1} ${["Upload", "Baseline", "Analyze", "Repair", "Review", "Build", "Verify"][i]}`,
        () => showStep(i, true),
        "quiet",
      );
      const status =
        i === presentation.current_step - 1
          ? currentStatus()
          : stateLabels[stage.status];
      const receipt =
        i === 1 ? model.baseline : i === 2 ? model.analysis : null;
      const displayedStatus =
        model.project.workflow_branch &&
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
    $("#state-label").textContent =
      `${presentation.status === "ready" ? "Next step" : "Step"} ${presentation.current_step} of 7 · ${presentation.status_label}`;
    $("#next-title").textContent =
      presentation.stages[presentation.current_step - 1].name;
    $("#next-detail").textContent = presentation.next_message;
    const primary = $("#primary-action");
    primary.textContent =
      model.primary?.kind === "configure"
        ? "Save environments"
        : presentation.action_label || "No action needed";
    primary.disabled = !model.primary && !presentation.recovery_required;
    primary.onclick = () =>
      run(primary, () =>
        presentation.recovery_required
          ? reload()
          : perform(model.primary, primary),
      );
    const inspection = clear($("#inspection-summary"));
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
          model.baseline
            ? "Notes from the initial inspection"
            : "Items to review",
          list,
        ),
      );
    }
    const inspectionDetails = clear($("#inspection-details"));
    const notes = el("ul");
    for (const note of summary.notes) notes.append(el("li", note));
    if (summary.notes.length)
      inspectionDetails.append(details("Build and test notes", notes));
    inspectionDetails.append(
      details("View technical inspection", json(view.inspection)),
    );
    showStep(selectedStep ?? presentation.current_step - 1);
    const selectedSource = $("#source-select").value;
    clear($("#source-select"));
    for (const name of sourceNames())
      $("#source-select").append(new Option(name, name));
    if (sourceNames().includes(selectedSource))
      $("#source-select").value = selectedSource;
    execution(
      $("#baseline-content"),
      model.baseline || view.baselines?.at(-1),
      "baseline",
    );
    execution($("#analysis-content"), model.analysis, "analysis");
    execution($("#build-content"), model.build, "build");
    execution($("#verification-content"), model.verification, "verification");
    if (
      changedSection($("#repair-content"), [
        model.repair,
        view.source_promotion,
        model.verified,
        model.analysis?.analysis?.compilation.succeeded,
      ])
    ) {
      const repair = clear($("#repair-content"));
      const review = clear($("#review-content"));
      if (model.repair) {
        const r = model.repair;
        if (view.source_promotion)
          repair.append(
            el(
              "p",
              view.source_promotion
                ? model.verified
                  ? "Accepted changes · passed the saved checks"
                  : "Accepted changes saved · not verified yet"
                : stateLabels[model.presentation.stages[3].status],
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
                (opener) => patchReview(r, opener),
              ),
            );
        }
        if (r.failure)
          repair.append(details("View failure details", json(r.failure)));
      } else
        repair.append(
          el(
            "p",
            model.project.source_promotion
              ? "Accepted source is saved; see its parent proposal and evidence."
              : model.analysis?.analysis?.compilation.succeeded
                ? "No source repair required for this analyzed revision."
                : "No source proposal exists.",
            "muted",
          ),
        );
      if (!model.repair)
        review.append(
          el(
            "p",
            model.analysis?.analysis?.compilation.succeeded
              ? "No patch is needed for this target check."
              : "No patch is available for review yet.",
            "muted",
          ),
        );
    }
    clear($("#test-provenance")).append(json(view.test_advice || []));
    $("#test-provenance").closest("details").hidden = !(view.test_advice || [])
      .length;
    const dl = clear($("#downloads"));
    const older = model.exports.filter(
      (record) =>
        ![model.downloads?.source_id, model.downloads?.report_id].includes(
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
            api.downloadURL(record.id, pdf ? "report" : "export"),
          ),
        );
      }
    }
    $("#export-source").hidden = false;
    $("#export-source").textContent = model.verified
      ? "Download verified source ZIP"
      : model.project.revision.parent_id
        ? "Download accepted source ZIP · unverified"
        : "Download original source ZIP · unverified";
    $("#export-report").textContent = model.downloads?.report_id
      ? "Download report"
      : "Create report";
    clear($("#annotations"));
    for (const saved of model.annotation_views || []) {
      $("#annotations").append(el("p", saved.state, "helper"));
      if (saved.failure || saved.error)
        $("#annotations").append(json(saved.failure?.document || saved.error));
      if (!saved.result) continue;
      const reply = saved.result.document.reply;
      $("#annotations").append(
        el("p", reply.overview),
        details("Reading-view limitations", json(reply.limitations)),
      );
      for (const item of reply.annotations) {
        const row = el("div", null, "annotation");
        row.append(
          button(
            `${item.path}:${item.line}`,
            () => openSource(item.path, item.line),
            "quiet",
          ),
          el("p", item.english),
        );
        $("#annotations").append(row);
      }
    }

    renderTaskHeader(selectedStep ?? presentation.current_step - 1);
    if (draft || model.test_plan) renderDraft(draft || model.test_plan);
    else {
      clear($("#draft-content"));
      if (model.planning_error)
        $("#draft-content").append(
          el(
            "p",
            "The build plan needs attention: " + model.planning_error,
            "error",
          ),
        );
    }
  }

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
      await render();
      renderTranslations(model, { patchReview, clarification }, reload, {
        onPromotion, $,
        api,
        providerName,
      });
      if (reason === "poll") restoreReadingPosition(root, saved);
    }
    root.dataset.loading = "false";
    lastProjection = projection;
    onModel(model, { reason, stage: selectedStep, provider, client: api });
    clearPollingFailure?.();
    clearPollingFailure = null;
  }
  async function start() {
    if (!project) {
      location.href = "/";
      return;
    }
    mountMemory(project, () => model, { $, api });
    mountTranslation(project, () => model, reload, { $, api, providerName });
    capabilities = await api.state();
    $("#configuration-form").oninput = () => {
      configurationDirty = true;
      $("#configuration-status").textContent =
        "Unsaved changes. Save environments to use them in a plan.";
      try {
        sessionStorage.setItem(
          formDraftKey,
          JSON.stringify({
            revision: model.project.revision.id,
            values: Object.fromEntries(
              formFields.map((name) => [name, $("#" + name).value]),
            ),
          }),
        );
      } catch {
        /* Keep the form usable without browser storage. */
      }
    };
    $("#stage-select").onchange = () =>
      showStep(Number($("#stage-select").value), true);
    $("#previous-step").onclick = () =>
      showStep(Math.max(0, selectedStep - 1), true);
    $("#detect-memory").onclick = () =>
      run($("#detect-memory"), async () => {
        const value = await api.get("/api/system-info?detect=true");
        $("#host-memory").textContent = value.detected
          ? `This computer: ${value.installed_GiB} GiB installed RAM. Inventory only.`
          : value.state;
      });
    $("#refresh-workspace").append(icon("refresh"));
    $("#refresh-workspace").onclick = () =>
      run($("#refresh-workspace"), reload);
    $("#load-source").onclick = () =>
      run($("#load-source"), () => openSource($("#source-select").value));
    $("#configuration-form").onsubmit = (e) => {
      e.preventDefault();
      run(e.submitter, saveConfiguration);
    };
    for (const operation of ["dependency-context", "dependency-documents"])
      $("#" + operation).onclick = () =>
        run($("#" + operation), async () => {
          const value = await api.action(operation, {
            project,
            revision: model.project.revision.id,
          });
          clear($("#dependency-content")).append(json(value));
          notice(
            "Dependency context loaded. Documentation fetch does not install packages or establish build success.",
          );
        });
    $("#export-source").onclick = () =>
      run($("#export-source"), async () => {
        if (model.downloads?.source_id) {
          location.href = api.downloadURL(model.downloads.source_id);
          return;
        }
        const r = await api.action("prepare-export", {
          project,
          revision: model.project.revision.id,
          verification_plan: model.verified ? model.verification.plan.id : null,
        });
        await reload("artifact");
        location.href = api.downloadURL(r.export_id);
      });
    $("#export-report").onclick = () =>
      run($("#export-report"), async () => {
        if (model.downloads?.report_id) {
          location.href = api.downloadURL(model.downloads.report_id, "report");
          return;
        }
        const r = await api.action("generate-report", {
          project,
          revision: model.project.revision.id,
        });
        await reload("artifact");
        notice(
          "PDF generated from saved actual evidence. Its status remains explicit.",
        );
      });
    $("#cache-button").onclick = () =>
      run($("#cache-button"), async () => {
        const result = await api.action("check-build-cache", {
          project,
          revision: model.project.revision.id,
          scope: $("#cache-scope").value,
        });
        clear($("#cache-content")).append(json(result));
        if (result.hit)
          $("#cache-content").append(
            link(
              "Download validated cached build artifact (not a fresh test)",
              api.downloadURL(result.cache_id, "cache"),
            ),
          );
        for (const candidate of result.candidates || []) {
          $("#cache-content").append(
            button(
              "Review matching cached target artifact",
              async (returnFocus) => {
                const { dialog: d, body } = dialog(
                  "Reuse exact cached target build",
                  {
                    returnFocus,
                  },
                );
                body.append(
                  json(candidate),
                  el(
                    "p",
                    "This preserves the real target-build receipt and reuses its exact artifact. It is not a fresh build or behavior check. Frozen verification still requires a separate execution review.",
                  ),
                );
                const actor = actorInput(body),
                  consent = approvalInput(
                    body,
                    "Select this exact artifact and complete input key.",
                  );
                const b = button(
                  "Reuse validated artifact",
                  async () => {
                    if (!consent.checked || !actor.value.trim())
                      throw new Error(
                        "Identify the actor and exact artifact selection.",
                      );
                    await api.action("reuse-build-cache", {
                      plan: model.build.plan.id,
                      identifier: candidate.cache_id,
                      actor: actor.value.trim(),
                    });
                    d.close();
                    await reload();
                  },
                  "primary",
                );
                b.disabled = true;
                const enable = () =>
                  (b.disabled = !consent.checked || !actor.value.trim());
                actor.oninput = enable;
                consent.onchange = enable;
                body.append(b);
              },
            ),
          );
        }
      });
    $("#annotation-button").onclick = () =>
      run($("#annotation-button"), async () => {
        const paths = $("#annotation-paths")
          .value.split("\n")
          .map((x) => x.trim())
          .filter(Boolean);
        const prepared = await api.action("prepare-annotations", {
          project,
          revision: model.project.revision.id,
          paths: paths.length ? paths : null,
        });
        const { dialog: d, body } = dialog("Optional English reading view", {
          returnFocus: $("#annotation-button"),
        });
        body.append(
          el(
            "p",
            `This sends the displayed saved source to your selected ${providerName} connection for English annotations. Identifiers, strings, tests, compiler inputs and exported code remain unchanged.`,
          ),
          details("Exact source-sharing scope", json(prepared)),
        );
        const actor = actorInput(body);
        const consent = approvalInput(
          body,
          `Request English annotations through my selected ${providerName} connection.`,
        );
        const b = button(
          "Request annotations",
          async () => {
            if (!consent.checked) return;
            await api.action("request-annotations", {
              project,
              revision: model.project.revision.id,
              paths: Object.keys(prepared.context.files),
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
          submit: b,
          client: api,
          providerName,
        });
      });
    await reload();
    if (disposed) return;
    if (new URLSearchParams(location.search).get("view") === "translation") {
      const focus = $("#translation-prepare");
      for (let node = focus; node; node = node.parentElement)
        if (node.tagName === "DETAILS") node.open = true;
      focus.focus();
      focus.scrollIntoView({ block: "center" });
    }
    $("#refresh-workspace").disabled = false;
    // Reads never start work. Only an existing durable claim can be resumed here.
    timer = setInterval(async () => {
      if (polling || disposed) return;
      polling = true;
      try {
        const events = await api.get(
          "/api/events?" + new URLSearchParams({ project }),
        );
        onActivity(model, events);
        if (
          events.length &&
          selectedStep === model.presentation.current_step - 1
        ) {
          $("#state-label").textContent = events
            .map((e) => e.state || "Working")
            .join(" · ");
          root.dataset.state = "running";
        } else if (selectedStep === model.presentation.current_step - 1) {
          $("#state-label").textContent = currentStatus();
          root.dataset.state = model.presentation.stages[selectedStep].status;
        }

        $("#activity").textContent = events.length
          ? events
              .map((e) => `${e.role || "Task"}: ${e.state || "Running"}`)
              .join(" · ")
          : model.running_plan
            ? "Monitoring the saved GitHub attempt"
            : "No active backend task";
        if (model.running_plan) {
          await api.action("resume", {
            plan_id: model.running_plan,
            timeout_seconds: 0,
          });
          if (!document.querySelector("dialog[open]")) await reload("poll");
        } else if (clearPollingFailure) {
          // Recover a failed storage read without resuming a completed task.
          await reload("poll");
        }
        const operations = await api.get(
          "/api/model-operations?" + new URLSearchParams({ project }),
        );
        renderActiveOperations(operations);
        if (
          operations.some(
            (o) => o.outcome && !seenOperations.has(o.operation.id),
          )
        ) {
          if (!document.querySelector("dialog[open]")) {
            await reload("poll");
            operations.forEach((o) => {
              if (o.outcome) seenOperations.add(o.operation.id);
            });
          }
        }
      } catch (error) {
        clearPollingFailure = notice(
          "Progress is temporarily unavailable. Reopen the same saved project; no job or model request was retried. " +
            error.message,
          true,
        );
      } finally {
        polling = false;
      }
    }, 4000);
  }
  const ready = start().catch((error) => {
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
    showStep,
    getStage: () => selectedStep,
    client: api,
    provider,
    destroy() {
      disposed = true;
      clearInterval(timer);
    },
  };
}
