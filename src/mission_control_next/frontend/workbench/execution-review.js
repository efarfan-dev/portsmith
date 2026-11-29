/* Shows the exact execution plan and review controls in Workbench. */
import * as defaultAPI from "../shared/api-client.js";
import { cpuName, osName } from "../shared/environments.js";
import { icon } from "../shared/icons.js";
import { command } from "../shared/readable.js";
import { approvalInput, button, details, dialog, el, json, notice } from "../shared/ui.js";

const phases = {
  original: "Record the original baseline",
  "target-analysis": "Analyze the target platform",
  "target-build": "Build the target revision",
  "target-verify": "Verify the target results",
};

function fact(list, label, value) {
  const row = el("div");
  row.append(el("dt",label), el("dd",value));
  list.append(row);
}

function disclosure(label, body, count) {
  const group = el("details", null, "review-disclosure");
  const summary = el("summary");
  summary.append(el("span", label));
  if (count !== undefined) summary.append(el("small", String(count)));
  summary.append(icon("chevron"));
  group.append(summary, body);
  return group;
}

function scopeDetails(doc, plan) {
  const scope = el("section", null, "review-scope");
  scope.setAttribute("aria-label", "Execution details");
  const commands = el("ol", null, "review-commands");
  for (const step of doc.commands) {
    const item = el("li");
    item.append(el("strong",step.name), el("pre",command(step.argv),"code"));
    if (step.stdin) item.append(el("small","Standard input"), el("pre",step.stdin,"code"));
    commands.append(item);
  }
  const inputs = el("div",null,"review-inputs");
  for (const check of doc.checks) {
    inputs.append(details(check.name, json(check)));
  }
  const runner = doc.request.capture_plan.runner;
  const rules = el("div");
  const installs = doc.commands.some(step => step.phase === "dependency");
  rules.append(el("p", installs ? "Dependency setup is included in the command list." : "Dependency installation is off."),
    json({configuration:doc.configuration, limits:runner.limits, scope:doc.scope || doc.authorization}));
  const identity = json({project:doc.project_id, revision:plan.revision_id, tree:doc.source_tree_sha256,
    platform:doc.platform, toolchain:runner.toolchain, worker:doc.request.source_revision, review:doc.review_sha256});
  const advanced = el("div",null,"review-advanced");
  advanced.append(details("Dependencies and limits",rules),details("Revision and identifiers",identity));
  scope.append(disclosure("Commands",commands,doc.commands.length),disclosure("Checks and inputs",inputs),
    disclosure("Execution settings and identifiers",advanced));
  return scope;
}

export async function executionReview(plan, onComplete, returnFocus, api = defaultAPI, {recheck = false} = {}) {
  const doc = plan.document;
  const {dialog:modal, body, dismiss} = dialog(recheck ? "Recheck repaired source" : phases[doc.request.phase] || "Review GitHub operation", {returnFocus});
  modal.classList.add("execution-review");
  const status = el("p","Loading the saved execution plan…","review-status");
  status.setAttribute("role","status");
  body.append(status);
  let saved, view;
  try {
    [saved, view] = await Promise.all([
      api.action("open-execution",{plan_id:plan.id}),
      api.get("/api/project?"+new URLSearchParams({id:doc.project_id, revision:plan.revision_id})),
    ]);
  } catch (error) {
    if (modal.open) {
      status.setAttribute("role","alert");
      status.textContent = "Could not load the execution plan. " + error.message;
    }
    return;
  }
  if (!modal.open) return;
  const runner = doc.request.capture_plan.runner;
  const limits = runner.limits;
  const header = modal.querySelector(".dialog-heading h2");
  const heading = el("div",null,"review-title");
  header.replaceWith(heading);
  const context = [view.project.name.replace(" (pending execution)",""), "revision "+plan.revision_id.slice(0,8)];
  if (plan.workflow_branch) context.push((plan.workflow_branch.provider === "claude" ? "Claude" : "Codex")+" · "+plan.workflow_branch.session_id.slice(0,8));
  heading.append(header, el("p",context.join(" · ")));
  const facts = el("dl",null,"review-facts");
  fact(facts,"Platform",osName(doc.platform.os)+" "+cpuName(doc.platform.cpu,doc.platform.os));
  if (runner.runner) fact(facts,"GitHub runner",runner.runner);
  fact(facts,"Repository",doc.request.repository);
  const ownership = doc.connection?.repository?.owner;
  const owner = typeof ownership === "string" ? ownership : ownership?.login || ownership?.name;
  const terms = el("p", "GitHub Actions usage counts toward "+(owner ? owner+"’s" : "the repository owner’s")+" plan.", "review-billing");
  const duration = el("p",limits.job_minutes+" min per job · "+limits.check_seconds+" s per check · "+limits.retries+" automatic "+(limits.retries === 1 ? "retry" : "retries"),"review-limits");
  body.replaceChildren();
  if (recheck) body.append(el("p","Run the saved checks against this repair on the original platform.","review-intro"));
  body.append(facts, duration, scopeDetails(doc,plan), terms);
  if (saved.claim || saved.result) {
    body.append(el("p",saved.result ? "This run already has a saved result." : "This run has already been submitted. Follow its progress in the workbench.","review-status"));
    return;
  }
  const expires = () => doc.request.expires_at * 1000 <= Date.now();
  const target = !["plan","analysis-plan"].includes(plan.kind);
  const expirationText = "The review window has expired. Close this dialog and reopen the run action to review a fresh request.";
  if (expires() && !target) {
    body.append(el("p",expirationText,"review-status warning"));
    return;
  }
  if (expires()) body.append(el("p","This request expired. The server will confirm the scope still matches before renewing it.","review-status"));
  const authorization = el("div",null,"review-authorization");
  const label = el("label","Approver name");
  const actor = el("input");
  actor.type = "text"; actor.required = true; actor.autocomplete = "name";
  label.append(actor);
  authorization.append(label);
  const approve = approvalInput(authorization,"I approve these commands, inputs, repository and limits for one run.");
  function lockDecision(name) {
    actor.value = name;
    actor.readOnly = true;
    approve.checked = true;
    approve.closest("label").hidden = true;
    authorization.append(el("p","Approval saved for this scope.","review-status"));
  }
  if (saved.decision) lockDecision(saved.decision.document.actor);
  body.append(authorization);

  const footer = el("footer",null,"review-actions");
  let recorded = Boolean(saved.decision);
  const submit = button(recorded ? "Run approved operation" : "Approve and run once", async () => {
    const approver = actor.value.trim();
    if (!approve.checked || !approver) throw new Error("Enter your name and confirm the scope to continue.");
    if (expires() && !target) throw new Error(expirationText);
    if (!recorded) {
      await api.action("review-execution",{plan:plan.id,approved_hash:doc.review_sha256,actor:approver});
      recorded = true;
      lockDecision(approver);
      submit.textContent = "Run approved operation";
    }
    const current = expires() ? await api.action("renew-target-review",{plan:plan.id}) : plan;
    const operation = plan.kind === "plan" ? "execute-baseline" : plan.kind === "analysis-plan" ? "execute-analysis" : "execute-target";
    await api.action(operation,{[target ? "plan" : "plan_id"]:current.id,approved_hash:current.document.review_sha256,actor:approver,wait:false});
    modal.close();
    await onComplete();
    notice("Execution submitted. Follow the run in the workbench.");
  },"primary");
  const update = () => { submit.disabled = !actor.value.trim() || !approve.checked; };
  actor.addEventListener("input",update);
  approve.addEventListener("change",update);
  update();
  footer.append(button("Cancel",dismiss,"quiet"),submit);
  modal.append(footer);
}
