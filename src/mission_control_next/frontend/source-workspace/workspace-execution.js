/* Presents plans, captured output, and execution controls in the older Workspace. */
import { openEvidence } from "./evidence.js";
import { capturedStages } from "../shared/readable.js";
import { changedSection } from "../shared/view-tools.js";
import { actorInput, approvalInput, button, clear, details, dialog, el, json, link, stat } from "../shared/ui.js";

export function createWorkspaceExecution(workspaceContext) {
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
    const cached = projection === "build" && workspaceContext.model.cached_build;
    const phase = { baseline: 1, analysis: 2, build: 5, verification: 6 }[
      projection
    ];
    if (
      !changedSection(box, [
        saved,
        projection,
        workspaceContext.model.presentation.stages[phase].status,
        workspaceContext.model.project.workflow_branch,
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
      workspaceContext.model.presentation.stages[
        { baseline: 1, analysis: 2, build: 5, verification: 6 }[projection]
      ].status;
    if (
      workspaceContext.model.project.workflow_branch &&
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
          const prepared = await workspaceContext.api.action("prepare-execution-cancellation", {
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
              const value = await workspaceContext.api.action("cancel-execution", {
                identifier: prepared.review.id,
                approved_hash: prepared.review_sha256,
                actor: actor.value.trim(),
              });
              d.close();
              workspaceContext.notice(value.state);
              await workspaceContext.reload();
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
              workspaceContext.openSource(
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
        button("Evidence", (opener) => openEvidence(saved, opener, workspaceContext.api)),
      );
  }
  return {
    execution,
  };
}
