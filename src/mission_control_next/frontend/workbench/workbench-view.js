/* Derives display state and safe controls from the saved Workbench run. */
import { el } from "../shared/ui.js";

export const stages = ["Upload", "Baseline", "Analyze", "Repair", "Review", "Build", "Verify"];

export function progressFor(value) {
  const state = value.state.resume_stage || value.state.stage;
  const target = targetRuns(value.executions, value.candidate_revision).at(-1)?.document;
  const visited = new Set(["Upload"]);
  for (const event of value.events) {
    const observed = {baseline:"Baseline", baseline_running:"Baseline", analyzing:"Analyze",
      proposing:"Repair", changes:"Review", tests:"Review"}[event.document.stage];
    if (observed) visited.add(observed);
  }
  if (target?.stages?.some(s => s.phase === "build" || s.name === "build")) visited.add("Build");
  if (target?.stages?.some(s => s.phase === "check" || s.name.startsWith("check-")) ||
      (value.completed && value.recorded_outcome?.target_status === "Passed")) visited.add("Verify");
  const current = {baseline:"Baseline", baseline_running:"Baseline", analyzing:"Analyze",
    provider_selection:"Analyze", proposing:"Repair", changes:"Review", tests:"Review", inspecting_candidate:"Build",
    testing:(value.state.run || value.state.resume_values?.run)?.status === "completed" ? "Verify" : "Build",
    packaging:value.state.test_result || target ? "Verify" : undefined}[state];
  const attention = value.state.stage === "attention" ? ({baseline_running:"Baseline",proposing:"Repair",analyzing:"Analyze",provider_selection:"Analyze",testing:"Build"})[value.state.resume_stage] : null;
  return stages.map(label=>{
    const active=!value.completed && label===(current || attention);
    const skipped=(label==="Baseline" && !value.original_check_requested && !value.imported_baseline && state!=="baseline" && !value.executions.some(r=>r.document.label==="Original baseline"))
      || (value.completed && ["Build","Verify"].includes(label) && !target && value.target_decision === "skip_tests");
    const failed=label==="Build" && target?.stages?.some(s=>s.phase==="build" && s.exit_code!==0)
      || label==="Verify" && target?.stages?.some(s=>s.phase==="check" && s.exit_code!==0);
    const status=skipped?"Skipped":failed?"Failed":active && (attention || ["baseline","changes","tests"].includes(state))?"Needs your review":active?"Current":visited.has(label)?"Completed":value.completed?"Not observed":"Upcoming";
    return {label,current:active,seen:visited.has(label),status};
  });
}

/* This computer has no system headers of the target, so reading as the target stops at the first one.
   That is not a fault in the project. The comparison of the two computers reads on, so when it read
   the file, a command that only stopped there is not a failure. Analyses made before that check are
   shown as they always were. */
function onlyStoppedAtASystemHeader(analysis, stage) {
  const compared = analysis?.platform_differences;
  const path = stage.name?.startsWith("Syntax inspection: ") && stage.name.slice("Syntax inspection: ".length);
  if (!compared || !path || !(compared.checked_files.includes(path) || compared.part_read_files.includes(path))) return false;
  const errors = (stage.stderr || "").split("\n").filter(line => /: (?:fatal )?error: /.test(line));
  return errors.length > 0 && errors.every(line => / error: '[^']+' file not found/.test(line)) &&
    (analysis.not_checked || []).some(row => row.path === path && row.stage === "syntax" && row.cause === "target-system-header");
}

// What the analysis found, in one sentence. Empty for an analysis made before the two computers were compared.
export function foundSentence(analysis) {
  if (!analysis?.platform_differences) return "";
  const count = analysis.findings.length;
  return count ? "Found " + count + (count === 1 ? " possible problem." : " possible problems.") : "Found nothing to report.";
}

// Only a diagnostic from the current source can describe the current inspection.
export function localDiagnostic(value) {
  const inspection = (value.analyses || []).filter(a => a.source_revision === value.candidate_revision).at(-1);
  if (!inspection) return null;
  const index = inspection.analysis.stages.findIndex(s => Number.isInteger(s.exit_code) && s.exit_code !== 0 &&
    !onlyStoppedAtASystemHeader(inspection.analysis, s));
  if (index < 0) return null;
  const stage = inspection.analysis.stages[index];
  const diagnostic = (stage.stderr || stage.stdout || "").match(/^(.+?):(\d+):(\d+): (?:fatal )?error: ([^\n]+)/m);
  const location = diagnostic ? diagnostic[1].replace(/^\{source\}\//, "") + ":" + diagnostic[2] + ":" + diagnostic[3] : "";
  const missing = diagnostic?.[4].match(/^['<]([^'>]+)['>] file not found\b/);
  return {record:inspection.record_id, index, location, missing:missing?.[1] || "", exit:stage.exit_code};
}

export function canInterrupt(value) {
  return value.active && ["baseline_running","analyzing","proposing","inspecting_candidate","testing","packaging"].includes(value.state.stage);
}

// Display argv as a copyable shell command without losing argument boundaries.
export function formatCommand(argv) {
  return argv.map(part => /^[A-Za-z0-9_@%+=:,./{}-]+$/.test(part) ? part : "'" + part.replaceAll("'", "'\\''") + "'").join(" ");
}

export function importedOutput(document) {
  return (document?.observations || []).flatMap(observation => {
    if (observation.suite) return observation.suite.map(test =>
      test.name + " · " + (test.passed ? "Passed" : "Failed") + "\nCheck definition: " + formatCommand(test.command));
    return [observation.name,observation.stdout,observation.stderr && "[stderr]\n"+observation.stderr,
      "[exit "+observation.exit_code+"]"].filter(Boolean).join("\n");
  }).join("\n\n");
}

export function outputGroups(value, document) {
  const groups = [];
  for (const item of value.analyses || []) {
    const found = foundSentence(item.analysis);
    // The bug checker does not know either computer, so what it reports is not about the move.
    const general = f => f.id?.startsWith("bugcheck-");
    const findings = item.analysis.findings || [], line = f => "• " + (f.message || f.summary || f.path);
    const others = findings.filter(general).map(line);
    const list = [...findings.filter(f => !general(f)).map(line), ...(others.length ? ["Not about the move:", ...others] : [])];
    // What was found comes last, because the terminal opens at its newest line. A list that
    // does not fit opens where it starts, so the first problem is not out of sight.
    const rest = list.length ? list : ["That does not mean there is nothing to find."];
    const note = [item.analysis.limitations.join("\n"), ...(found ? [[found, ...rest].join("\n")] : [])].join("\n\n");
    groups.push({id:item.record_id, label:"Local compiler inspection", stages:item.analysis.stages, note, local:true,
      opensAt:list.length ? found : "",
      unread:new Set(item.analysis.stages.filter(stage => onlyStoppedAtASystemHeader(item.analysis, stage)))});
  }
  if (value.imported_baseline) {
    const capture = value.imported_baseline;
    const origin = capture.reported_origin?.run_id;
    groups.push({id:capture.record, label:"Imported original baseline" + (origin ? " · run " + origin : ""),
      stages:[], imported:true, note:importedOutput(document) || (capture.cases || []).map(c =>
        c.name + " · " + c.result + [c.stdout,c.stderr].filter(Boolean).map(s => "\n" + s).join("")).join("\n")});
  }
  for (const record of value.executions) {
    const run = record.document;
    groups.push({id:record.id, label:run.label + " · run " + run.run.id,
      stages:run.stages, note:"", local:false});
  }
  return groups;
}

export function executionLabel(run) {
  if (run.passed) {
    if (run.label === "Original baseline") return "Original checks passed";
    return run.matched ? "Target checks matched the original" : "Target checks passed";
  }
  const failedBuild = run.stages?.some(s => s.phase === "build" && (s.reason || s.exit_code !== 0));
  if (failedBuild) return "Build failed";
  if (run.stages?.some(s => s.phase === "check")) {
    return run.comparison && !run.comparison.matched
      ? "Build passed · checks differed from the original" : "Build passed · checks failed";
  }
  return "Execution incomplete";
}

export function targetRuns(records, revision) {
  return records.filter(({document: run}) =>
    run.label === "Target tests" && run.source_revision === revision
  );
}

export function testsForRevision(records, revision) {
  return targetRuns(records, revision).map(({document: run}) => executionLabel(run) + " · run " + run.run.id);
}

export function sharedBaselineStatus(value) {
  const original = value.executions.find(({document: run}) => run.label === "Original baseline" && run.passed);
  if (value.imported_baseline) return "Imported baseline";
  if (original) return "Original run " + original.document.run.id;
  if (value.state.stage === "baseline_running") return "Original run in progress";
  if (value.original_decision === "baseline_skip") return "Original comparison skipped";
  if (value.original_check_requested) return "Original capture unavailable";
  return "Awaiting your choice";
}

export function namedChecks(run) {
  const cases = new Map();
  for (const stage of run?.stages || []) {
    if (stage.phase !== "check") continue;
    if (!stage.ctest_junit) {
      cases.set(stage.name, "Exit " + stage.exit_code +
        (stage.stdout ? " · " + stage.stdout.trim().slice(0, 100) : ""));
      continue;
    }
    const xml = new DOMParser().parseFromString(stage.ctest_junit, "application/xml");
    for (const test of xml.querySelectorAll("testsuite > testcase")) {
      const skipped = test.querySelector("skipped") || test.getAttribute("status") === "notrun";
      const failed = test.querySelector("failure,error") || test.getAttribute("status") === "fail";
      cases.set(test.getAttribute("name"), skipped ? "Skipped" : failed ? "Failed" :
        test.getAttribute("status") === "run" ? "Passed" : "Unconfirmed");
    }
  }
  return cases;
}

export function patchLines(hunk) {
  const code = el("div", null, "patch-lines");
  code.tabIndex = 0;
  code.setAttribute("aria-label", "Source diff with original and proposed line numbers");
  let old = hunk.old_line, next = hunk.new_line;
  for (const row of hunk.text.split("\n").slice(1)) {
    if (!row.length) continue;
    const mark = row[0];
    const line = el("div", null, "patch-line");
    line.dataset.change = mark === "+" ? "add" : mark === "-" ? "remove" : "context";
    line.append(el("span", " -".includes(mark) ? old++ : "", "gutter"),
      el("span", " +".includes(mark) ? next++ : "", "gutter"),
      el("span", mark, "patch-mark"), el("code", row.slice(1)));
    code.append(line);
  }
  return code;
}
