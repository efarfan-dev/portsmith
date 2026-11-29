/* Connects the older Workspace form and refresh controls to its saved workflow. */
import { icon } from "../shared/icons.js";
import { sourceConsentGate } from "../shared/consent.js";
import { actorInput, approvalInput, button, clear, details, dialog, el, json, link, run } from "../shared/ui.js";
import { mountMemory } from "./memory.js";
import { setAnalysisOnly } from "../shared/environments.js";

export function createWorkspaceStart(workspaceContext) {
  async function start() {
    if (!workspaceContext.project) {
      location.href = "/";
      return;
    }
    mountMemory(workspaceContext.project, () => workspaceContext.model, { $: workspaceContext.$, api: workspaceContext.api });
    workspaceContext.capabilities = await workspaceContext.api.state();
    setAnalysisOnly(workspaceContext.capabilities.analysis_only_platforms);
    workspaceContext.$("#configuration-form").oninput = () => {
      workspaceContext.configurationDirty = true;
      workspaceContext.$("#configuration-status").textContent =
        "Unsaved changes. Save environments to use them in a plan.";
      try {
        sessionStorage.setItem(
          workspaceContext.formDraftKey,
          JSON.stringify({
            revision: workspaceContext.model.project.revision.id,
            values: Object.fromEntries(
              workspaceContext.formFields.map((name) => [name, workspaceContext.$("#" + name).value]),
            ),
          }),
        );
      } catch {
        /* Keep the form usable without browser storage. */
      }
    };
    workspaceContext.$("#stage-select").onchange = () =>
      workspaceContext.showStep(Number(workspaceContext.$("#stage-select").value), true);
    workspaceContext.$("#previous-step").onclick = () =>
      workspaceContext.showStep(Math.max(0, workspaceContext.selectedStep - 1), true);
    workspaceContext.$("#detect-memory").onclick = () =>
      run(workspaceContext.$("#detect-memory"), async () => {
        const value = await workspaceContext.api.get("/api/system-info?detect=true");
        workspaceContext.$("#host-memory").textContent = value.detected
          ? `This computer: ${value.installed_GiB} GiB installed RAM. Inventory only.`
          : value.state;
      });
    workspaceContext.$("#refresh-workspace").append(icon("refresh"));
    workspaceContext.$("#refresh-workspace").onclick = () =>
      run(workspaceContext.$("#refresh-workspace"), workspaceContext.reload);
    workspaceContext.$("#load-source").onclick = () =>
      run(workspaceContext.$("#load-source"), () => workspaceContext.openSource(workspaceContext.$("#source-select").value));
    workspaceContext.$("#configuration-form").onsubmit = (e) => {
      e.preventDefault();
      run(e.submitter, workspaceContext.saveConfiguration);
    };
    for (const operation of ["dependency-context", "dependency-documents"])
      workspaceContext.$("#" + operation).onclick = () =>
        run(workspaceContext.$("#" + operation), async () => {
          const value = await workspaceContext.api.action(operation, {
            project: workspaceContext.project,
            revision: workspaceContext.model.project.revision.id,
          });
          clear(workspaceContext.$("#dependency-content")).append(json(value));
          workspaceContext.notice(
            "Dependency context loaded. Documentation fetch does not install packages or establish build success.",
          );
        });
    workspaceContext.$("#export-source").onclick = () =>
      run(workspaceContext.$("#export-source"), async () => {
        if (workspaceContext.model.downloads?.source_id) {
          location.href = workspaceContext.api.downloadURL(workspaceContext.model.downloads.source_id);
          return;
        }
        const r = await workspaceContext.api.action("prepare-export", {
          project: workspaceContext.project,
          revision: workspaceContext.model.project.revision.id,
          verification_plan: workspaceContext.model.verified ? workspaceContext.model.verification.plan.id : null,
        });
        await workspaceContext.reload("artifact");
        location.href = workspaceContext.api.downloadURL(r.export_id);
      });
    workspaceContext.$("#export-report").onclick = () =>
      run(workspaceContext.$("#export-report"), async () => {
        if (workspaceContext.model.downloads?.report_id) {
          location.href = workspaceContext.api.downloadURL(workspaceContext.model.downloads.report_id, "report");
          return;
        }
        const r = await workspaceContext.api.action("generate-report", {
          project: workspaceContext.project,
          revision: workspaceContext.model.project.revision.id,
        });
        await workspaceContext.reload("artifact");
        workspaceContext.notice(
          "PDF generated from saved actual evidence. Its status remains explicit.",
        );
      });
    workspaceContext.$("#cache-button").onclick = () =>
      run(workspaceContext.$("#cache-button"), async () => {
        const result = await workspaceContext.api.action("check-build-cache", {
          project: workspaceContext.project,
          revision: workspaceContext.model.project.revision.id,
          scope: workspaceContext.$("#cache-scope").value,
        });
        clear(workspaceContext.$("#cache-content")).append(json(result));
        if (result.hit)
          workspaceContext.$("#cache-content").append(
            link(
              "Download validated cached build artifact (not a fresh test)",
              workspaceContext.api.downloadURL(result.cache_id, "cache"),
            ),
          );
        for (const candidate of result.candidates || []) {
          workspaceContext.$("#cache-content").append(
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
                    await workspaceContext.api.action("reuse-build-cache", {
                      plan: workspaceContext.model.build.plan.id,
                      identifier: candidate.cache_id,
                      actor: actor.value.trim(),
                    });
                    d.close();
                    await workspaceContext.reload();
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
    workspaceContext.$("#annotation-button").onclick = () =>
      run(workspaceContext.$("#annotation-button"), async () => {
        const paths = workspaceContext.$("#annotation-paths")
          .value.split("\n")
          .map((x) => x.trim())
          .filter(Boolean);
        const prepared = await workspaceContext.api.action("prepare-annotations", {
          project: workspaceContext.project,
          revision: workspaceContext.model.project.revision.id,
          paths: paths.length ? paths : null,
        });
        const { dialog: d, body } = dialog("Optional English reading view", {
          returnFocus: workspaceContext.$("#annotation-button"),
        });
        body.append(
          el(
            "p",
            `This sends the displayed saved source to your selected ${workspaceContext.providerName} connection for English annotations. Identifiers, strings, tests, compiler inputs and exported code remain unchanged.`,
          ),
          details("Exact source-sharing scope", json(prepared)),
        );
        const actor = actorInput(body);
        const consent = approvalInput(
          body,
          `Request English annotations through my selected ${workspaceContext.providerName} connection.`,
        );
        const b = button(
          "Request annotations",
          async () => {
            if (!consent.checked) return;
            await workspaceContext.api.action("request-annotations", {
              project: workspaceContext.project,
              revision: workspaceContext.model.project.revision.id,
              paths: Object.keys(prepared.context.files),
              approved_source_hash: prepared.source_sharing_sha256,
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
          submit: b,
          client: workspaceContext.api,
          providerName: workspaceContext.providerName,
        });
      });
    await workspaceContext.reload();
    if (workspaceContext.disposed) return;
    workspaceContext.$("#refresh-workspace").disabled = false;
    // Reads never start work. Only an existing durable claim can be resumed here.
    workspaceContext.timer = setInterval(async () => {
      if (workspaceContext.polling || workspaceContext.disposed) return;
      workspaceContext.polling = true;
      try {
        const events = await workspaceContext.api.get(
          "/api/events?" + new URLSearchParams({ project: workspaceContext.project }),
        );
        workspaceContext.onActivity(workspaceContext.model, events);
        if (
          events.length &&
          workspaceContext.selectedStep === workspaceContext.model.presentation.current_step - 1
        ) {
          workspaceContext.$("#state-label").textContent = events
            .map((e) => e.state || "Working")
            .join(" · ");
          workspaceContext.root.dataset.state = "running";
        } else if (workspaceContext.selectedStep === workspaceContext.model.presentation.current_step - 1) {
          workspaceContext.$("#state-label").textContent = workspaceContext.currentStatus();
          workspaceContext.root.dataset.state = workspaceContext.model.presentation.stages[workspaceContext.selectedStep].status;
        }

        workspaceContext.$("#activity").textContent = events.length
          ? events
              .map((e) => `${e.role || "Task"}: ${e.state || "Running"}`)
              .join(" · ")
          : workspaceContext.model.running_plan
            ? "Monitoring the saved GitHub attempt"
            : "No active backend task";
        if (workspaceContext.model.running_plan) {
          await workspaceContext.api.action("resume", {
            plan_id: workspaceContext.model.running_plan,
            timeout_seconds: 0,
          });
          if (!document.querySelector("dialog[open]")) await workspaceContext.reload("poll");
        } else if (workspaceContext.clearPollingFailure) {
          // Recover a failed storage read without resuming a completed task.
          await workspaceContext.reload("poll");
        }
        const operations = await workspaceContext.api.get(
          "/api/model-operations?" + new URLSearchParams({ project: workspaceContext.project }),
        );
        workspaceContext.renderActiveOperations(operations);
        if (
          operations.some(
            (o) => o.outcome && !workspaceContext.seenOperations.has(o.operation.id),
          )
        ) {
          if (!document.querySelector("dialog[open]")) {
            await workspaceContext.reload("poll");
            operations.forEach((o) => {
              if (o.outcome) workspaceContext.seenOperations.add(o.operation.id);
            });
          }
        }
      } catch (error) {
        workspaceContext.clearPollingFailure = workspaceContext.notice(
          "Progress is temporarily unavailable. Reopen the same saved project; no job or model request was retried. " +
            error.message,
          true,
        );
      } finally {
        workspaceContext.polling = false;
      }
    }, 4000);
  }
  return {
    start,
  };
}
