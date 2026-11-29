/* Shows source and editable plan drafts in the older Workspace. */
import { clear, details, el, json, run } from "../shared/ui.js";

export function createWorkspaceSource(workspaceContext) {
  async function openSource(
    path,
    line,
    revision = workspaceContext.model.project.revision.id,
    sourceProject = workspaceContext.project,
  ) {
    workspaceContext.showStep(0);
    const sourceView =
      sourceProject === workspaceContext.project && revision === workspaceContext.model.project.revision.id
        ? workspaceContext.model.project
        : await workspaceContext.api.get(
            "/api/project?" +
              new URLSearchParams({ id: sourceProject, revision }),
          );
    if (!sourceView.manifest.files.some((file) => file.path === path)) {
      workspaceContext.notice(
        "That compiler path refers to the preserved parent revision or generated source. Inspect its exact execution evidence.",
      );
      return;
    }
    workspaceContext.$("#source-select").value = path;
    const response = await fetch(workspaceContext.api.sourceURL(sourceProject, path, revision));
    if (!response.ok) throw new Error("Saved source unavailable.");
    const text = await response.text();
    workspaceContext.$("#viewed-source").textContent =
      `${path} · referenced project ${sourceProject} · exact saved revision ${revision}`;
    const code = clear(workspaceContext.$("#source-code"));
    text.split("\n").forEach((value, i) => {
      const row = el("span", null, "source-line");
      row.dataset.key = "source-L" + (i + 1);
      row.id = workspaceContext.namespace + "-source-L" + (i + 1);
      row.append(
        el("span", String(i + 1), "line-no"),
        document.createTextNode(value),
      );
      code.append(row);
    });
    code.closest("details").open = true;
    if (line) {
      workspaceContext.onContext({
        model: workspaceContext.model,
        stage: workspaceContext.selectedStep,
        source: { path, line, revision },
        client: workspaceContext.api,
        provider: workspaceContext.provider,
      });
      workspaceContext.$("#source-L" + line)?.scrollIntoView({ block: "center" });
    }
  }

  function renderDraft(value) {
    workspaceContext.draft = value;
    const box = clear(workspaceContext.$("#draft-content"));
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
    const advice = [...(workspaceContext.model.project.test_advice || [])]
      .reverse()
      .find((r) => r.kind === "advice-result");
    if (workspaceContext.model.presentation.recovery_required) return;
    const primary = workspaceContext.$("#primary-action");
    if (advice?.document.proposal.state === "needs_information") {
      primary.textContent = "Answer test questions";
      primary.onclick = () =>
        run(primary, () => workspaceContext.clarification(advice, true, primary));
      workspaceContext.$("#next-detail").textContent =
        `${workspaceContext.providerName} needs more information before it can suggest meaningful tests. Your source has not changed.`;
    } else if (
      (value.missing_configuration || []).some((x) =>
        x.startsWith("Suitable existing tests absent."),
      )
    ) {
      primary.textContent = `Suggest tests with ${workspaceContext.providerName}`;
      primary.onclick = () =>
        run(primary, async () => {
          const prepared = await workspaceContext.api.action(
            "prepare-test-advice",
            workspaceContext.requestArgs(),
          );
          return workspaceContext.sourceConsent(prepared, false, primary);
        });
      workspaceContext.$("#next-detail").textContent =
        `No suitable tests were supplied. Review what will be shared with ${workspaceContext.providerName} to suggest checks. Later execution needs separate review.`;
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
          workspaceContext.showStep(0);
          workspaceContext.$("#options").closest("details").open = true;
          workspaceContext.$("#options").focus();
        }
      };
      workspaceContext.$("#next-detail").textContent = connectionMissing
        ? "Connect GitHub and choose your execution repository in Settings. The project and test plan stay saved here."
        : "Review the items below and supply the required build settings. Nothing has run.";
    }
  }
  return {
    openSource,
    renderDraft,
  };
}
