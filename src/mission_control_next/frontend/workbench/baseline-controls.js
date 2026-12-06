/* Shows the baseline commands, case choices, and approval controls in Workbench. */
import * as api from "../shared/api-client.js";
import { el, button, link, dialog } from "../shared/ui.js";
import { icon } from "../shared/icons.js";
import { formatCommand } from "./workbench-view.js";
import { evidenceDialog } from "./evidence-dialog.js";

function checkRows(plan) {
  if (plan.baseline_cases) return plan.baseline_cases;
  // Retained runs keep the membership of their approved plan.
  const declared = plan.inspection.tests.declarations.filter(d => d.system === "ctest");
  const suite = declared.map(d => {
    const name = d.arguments[d.arguments.includes("NAME") ? d.arguments.indexOf("NAME")+1 : 0];
    return {id:"ctest:"+name, name, path:d.path, line:d.line};
  });
  return plan.checks.flatMap(c => c.command[0] === "{ctest}" && suite.length
    ? suite.filter(test=>c.command.length === 1 || c.command.slice(1).includes(test.name))
    : [{...c,id:"input:"+c.name,stdin:c.inputs.stdin}]);
}

function checkSource(value, item) {
  const url = api.sourceURL(value.project_id, item.path, value.root.revision_id);
  const full = link("Open full source in a new tab", url);
  full.target = "_blank";
  full.rel = "noopener";
  if (!item.line) {
    full.textContent = item.path;
    full.setAttribute("aria-label", item.path + " (opens in a new tab)");
    return full;
  }
  const source = el("details", null, "check-source");
  const location = el("summary");
  location.append(el("span",item.path.split("/").at(-1) + ":" + item.line,"source-filename"),
    el("span","Line " + item.line,"compact-source-line"));
  location.title = item.path + ":" + item.line;
  location.setAttribute("aria-label","Preview " + location.title);
  const preview = el("pre");
  preview.setAttribute("aria-label", "Source at line " + item.line);
  source.append(location, el("small",item.path,"source-path"), preview, full);
  let loaded = false, reading = false;
  source.ontoggle = async () => {
    if (!source.open || loaded || reading) return;
    reading = true;
    preview.textContent = "Reading source…";
    try {
      const lines = (await api.text(url)).split(/\r?\n/);
      const start = Math.max(1, item.line - 1), end = Math.min(lines.length, item.line + 1);
      preview.replaceChildren();
      for (let index = start; index <= end; index++) {
        const line = el("span", index + "  " + lines[index - 1]);
        if (index === item.line) line.className = "selected-line";
        preview.append(line);
      }
      if (!preview.children.length) preview.textContent = "This line is unavailable in the saved source.";
      loaded = true;
    } catch (error) {
      preview.textContent = error.message + " Reopen the source location to retry.";
    } finally { reading = false; }
  };
  return source;
}

export function reviewCommands(commands, title = "Exact commands", {preview = false} = {}) {
  const box = el("details", null, "review-commands command-inspector");
  const heading = el("summary");
  heading.append(icon("terminal"), el("span", title), el("small", String(commands.length)), icon("chevron"));
  const list = el("ol");
  const stepNames = {configure: "Configure build", build: "Build project",
    "existing_ctest_suite-inventory": "Discover tests", existing_ctest_suite: "Run test suite"};
  const sequence = preview ? el("span", null, "command-sequence") : null;
  for (const [index, command] of commands.entries()) {
    const row = el("li");
    const step = el("details", null, "command-step");
    const summary = el("summary");
    const name = Object.hasOwn(stepNames, command.name) ? stepNames[command.name] : command.name || command.argv[0];
    if (preview && index < 4) {
      if (index) sequence.append(icon("chevron"));
      sequence.append(el("span",name));
    }
    summary.append(el("span", String(index + 1).padStart(2, "0"), "command-index"),
      el("strong", name), icon("chevron"));
    const code = el("pre", null, "command-code");
    code.append(el("code", formatCommand(command.argv)));
    step.append(summary, code);
    if (command.stdin) step.append(el("small", "Standard input"), el("pre", command.stdin, "command-code"));
    row.append(step);
    list.append(row);
  }
  if (preview) {
    if (commands.length > 4) sequence.append(el("span","+"+(commands.length-4)+" more"));
    heading.lastElementChild.before(sequence);
  }
  box.append(heading, list);
  return box;
}

export function targetCheckGroups(value) {
  const cases = checkRows(value.plan);
  const section = el("section", null, "review-checks target-checks");
  section.append(el("h3", cases.length + (cases.length === 1 ? " target check" : " target checks")));
  for (const [label, rows] of [
    ["Project checks", cases.filter(item => item.path)],
    ["Command inputs", cases.filter(item => !item.path)],
  ]) {
    if (!rows.length) continue;
    const group = el("details", null, "command-inspector target-group");
    const summary = el("summary");
    summary.append(icon("check"), el("span", label), el("small", String(rows.length)), icon("chevron"));
    group.append(summary, checkList(value, {cases: rows}));
    section.append(group);
  }
  return section;
}

export function checkList(value, {removeCase, explain, cases = checkRows(value.plan), selected = false} = {}) {
  const list = el("ul", null, "baseline-check-list");
  if (selected) list.setAttribute("aria-label", "Selected baseline checks");
  for (const [index,item] of cases.entries()) {
    const row = el("li"), info = el("div",null,"baseline-case");
    info.append(el("strong",item.name));
    if (item.path) info.append(checkSource(value,item));
    else {
      info.append(el("span",item.behavior));
      info.append(el("code",item.command.map(arg => arg.startsWith("{") ? arg : JSON.stringify(arg)).join(" ") +
        (item.stdin ? "  ·  stdin " + JSON.stringify(item.stdin) : "")));
    }
    if (selected) {
      const mark = el("span",null,"check-included");
      mark.setAttribute("aria-hidden","true");
      mark.append(icon("check"));
      row.append(mark);
    }
    row.append(info);
    const actions = el("div",null,"case-actions");
    if (explain && item.id && value.plan_record_id && value.plan.baseline_cases) {
      const ask = button("Explain", opener => explain(opener,index,value),"quiet chat-entry");
      ask.setAttribute("aria-label","Explain "+item.name);
      actions.append(ask);
    }
    if (removeCase) {
      const remove = button("Remove", () => removeCase(item.id),"quiet delete-project");
      remove.setAttribute("aria-label","Remove "+item.name);
      const ownTests = Boolean(value.plan.own_tests_only);
      remove.disabled = cases.length <= (ownTests ? 1 : 5);
      if (remove.disabled) remove.title = ownTests ? "Keep at least one of the project's tests." : "A baseline needs at least five checks.";
      actions.append(remove);
    }
    if (actions.children.length) row.append(actions);
    list.append(row);
  }
  return list;
}

function scopeFact(label, value) {
  const entry = el("div");
  entry.append(el("dt", label), el("dd", value));
  return entry;
}

function baselineScope(value, platform) {
  const scope = value.execution_scope;
  const section = el("section", null, "baseline-run-scope");
  const platformName = el("div", null, "baseline-platform");
  platformName.append(el("small", "Original platform"), el("h3", platform));
  const destination = el("dl", null, "baseline-destination");
  destination.append(scopeFact("Source sent to GitHub", scope.repository || "Unconfigured"),
    scopeFact("Runner", scope.runner || "Unconfigured"));
  const sharing = el("p", null, "baseline-sharing");
  sharing.append(icon("lock"), el("span", recipient(value)));
  section.append(platformName, destination, sharing);
  return section;
}

function executionLimits(limits = {}) {
  const values = el("dl", null, "baseline-limits");
  values.setAttribute("aria-label", "Execution limits");
  const duration = (amount, unit) => amount == null ? "Unreported" : amount + " " + unit;
  values.append(scopeFact("Job limit", duration(limits.job_minutes, "min")),
    scopeFact("Per check", duration(limits.check_seconds, "s")),
    scopeFact("Retries", limits.retries ?? "Unreported"));
  return values;
}

function reviewChecks(opener, value, controls, run) {
  const {envName, mutate, explain, decide, choosePlatform} = controls;
  const lane = opener.closest(".branch-shell");
  const openerSelector = opener.matches(".primary") ? ".baseline-choices .primary" : ".baseline-choices .secondary";
  const currentOpener = () => opener.isConnected ? opener : lane?.querySelector(openerSelector);
  const modal = evidenceDialog(run ? "Review baseline run" : "Manage checks",opener,"baseline-review",
    run ? "terminal" : "settings", value.root.revision_id ? "Source revision "+value.root.revision_id.slice(0,8) : "");
  const footer = el("footer", null, "baseline-footer");
  modal.dialog.append(footer);
  modal.dialog.addEventListener("close", () => {
    if (!opener.isConnected && document.activeElement === document.body) currentOpener()?.focus({preventScroll:true});
  }, {once:true});
  let changing = false, editing = !run;
  async function change(operation, options) {
    if (changing) return;
    changing = true;
    modal.body.inert = true;
    footer.inert = true;
    modal.body.setAttribute("aria-busy","true");
    try {
      value = await mutate(value,operation,options);
      draw();
    } finally {
      changing = false;
      modal.body.inert = false;
      footer.inert = false;
      modal.body.removeAttribute("aria-busy");
      if (modal.dialog.open) (modal.body.querySelector(".generate-check:not(:disabled)") || modal.body.querySelector(".case-actions button"))?.focus();
    }
  }
  function draw() {
    const cases = checkRows(value.plan), count = cases.length, scope = value.execution_scope;
    const most = value.plan.own_tests_only && value.plan.check_limit || 10;
    const toolbar = el("div",null,"check-manager-tools");
    const meter = el("h3");
    meter.append(el("strong",count),count === 1 ? " check selected" : " checks selected");
    meter.setAttribute("aria-live","polite");
    toolbar.append(meter);
    if (run) toolbar.append(button(editing ? "Done editing" : "Edit checks",() => {
      editing = !editing;
      draw();
      modal.body.querySelector(".edit-checks").focus();
    },"quiet edit-checks"));
    const checklist = el("section",null,"review-checks");
    if (editing) {
      const generate = button(value.plan.own_tests_only ? "Add next test" : "Generate a check",() => change("baseline_generate",{}),"secondary generate-check");
      generate.prepend(icon("plus"));
      generate.disabled = count >= most;
      toolbar.append(generate);
    }
    checklist.append(toolbar);
    if (editing) checklist.append(el("p",(value.plan.own_tests_only ? "These checks are the project's own tests. Keep 1–" + most + "." : "Keep 5–10 checks.") + " Adding or removing a check updates this baseline immediately.","helper"));
    checklist.append(checkList(value,{cases,selected:true,removeCase:editing ? id=>change("baseline_delete",{id}) : null,explain}));
    modal.body.replaceChildren();
    footer.replaceChildren();
    if (!run) {
      modal.body.append(checklist);
      if (scope.needs_check_worker) modal.body.append(link("Review helper update in Settings","/settings.html"));
      const review = button("Review baseline run", () => {
        modal.dialog.close();
        reviewChecks(currentOpener() || opener,value,controls,true);
      },"secondary");
      review.append(icon("arrow"));
      footer.append(review);
      return;
    }
    modal.body.append(baselineScope(value, envName(value.plan.original)));
    // The commands the connected build helper will run: the plan's own, and with a helper from v23 on the
    // same ones with what a passing test prints kept up to 64 KiB.
    const commands = scope.commands?.length ? scope.commands : value.plan.commands;
    if (commands?.length) modal.body.append(reviewCommands(commands, "Execution commands",{preview:true}));
    modal.body.append(checklist);
    if (!scope.needs_check_worker && scope.repository && scope.runner && value.plan.commands?.length && !value.plan.missing_configuration.length) {
      const approve = button("Approve and run "+count+(count === 1 ? " check" : " checks"), async () => {
        modal.body.inert = true;
        try {
          if (await decide("baseline_capture", "", undefined, value.decision_hash)) modal.dialog.close();
        } finally {
          modal.body.inert = false;
        }
      }, "primary");
      approve.append(icon("arrow"));
      footer.append(executionLimits(scope.limits || {}), approve);
    } else {
      const issue = scope.needs_check_worker ? "Your build helper is too old to "+(scope.helper_cannot||"run the tests you chose")+". Update it in Settings."
        : !scope.repository ? "To run the baseline, get the GitHub CLI if needed and connect GitHub in Settings."
        : !scope.runner ? "Select an original platform with a configured runner." : value.plan.missing_configuration.join(" ");
      footer.append(el("p", issue || "Execution commands are unavailable for this plan."),
        value.plan.original === "unknown" ? choosePlatform(modal.dialog) : link("Open Settings", "/settings.html"));
    }
  }
  draw();
}

function recipient(value) {
  if (!value.provider_selected) return "Analysis runs locally. Connecting a provider lets you approve sharing source.";
  return "Analysis sends the source and project memory to "+(value.selected_provider === "claude" ? "Claude" : "Codex")+".";
}

// "Skip baseline" reads like a small step back, but with a model connected the run carries
// straight on and sends the source to that model at once. That deserves one clear question
// first. With no model connected nothing leaves the computer, so it goes ahead as before.
function skipBaseline(opener, value, decide) {
  if (!value.provider_selected) return decide("baseline_skip");
  const model = value.selected_provider === "claude" ? "Claude" : "Codex";
  const modal = dialog("Skip the baseline run?", {returnFocus:opener});
  modal.dialog.classList.add("confirm-step");
  modal.body.append(
    el("p", "Without a baseline, Portsmith has no record of how the project behaves on the original platform to compare against."),
    el("p", "Skipping carries straight on to the next step: the source and project memory are sent to " + model + " for a repair proposal, which uses one of this run's repair attempts.", "confirm-consequence"));
  const footer = el("footer", null, "baseline-footer");
  const keep = button("Keep the baseline", () => modal.dismiss(), "quiet");
  const go = button("Skip and send to " + model, async () => {
    if (await decide("baseline_skip")) modal.dialog.close();
  }, "primary");
  footer.append(keep, go);
  modal.dialog.append(footer);
  keep.focus();
}

export function baselineDecision(box, controls) {
  const {value,decide} = controls;
  const count = checkRows(value.plan).length;
  const unknown = value.plan.original === "unknown";
  const brief = el("div", null, "baseline-brief");
  const copy = el("div", null, "baseline-copy");
  const heading = count ? "Record "+count+" baseline "+(count === 1 ? "check" : "checks") : "Set up baseline checks";
  copy.append(el("h2", heading));
  if (unknown) copy.append(el("p", "Choose the original platform to record a baseline."));
  if (value.provider_selected) copy.append(el("p",recipient(value),"baseline-recipient"));
  brief.append(copy);
  box.append(brief);
  const choices = el("div",null,"baseline-choices");
  const review = button("Review baseline run",opener=>reviewChecks(opener,value,controls,true),"primary");
  review.append(icon("arrow"));
  choices.append(review, button("Manage checks",opener=>reviewChecks(opener,value,controls,false),"secondary"),
    button("Skip baseline",opener=>skipBaseline(opener,value,decide),"quiet"));
  box.append(choices);
}
