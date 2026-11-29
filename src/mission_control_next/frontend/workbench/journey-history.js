/* Presents saved execution history and machine details in Workbench. */
import * as api from "../shared/api-client.js";
import { button, el, link } from "../shared/ui.js";
import { executionLabel } from "./workbench-view.js";

export function createJourneyHistory(journeyContext) {
  let lastHistory, selectedHistoryStep;
  const historyStages = el("section", null, "history-stages");
  const stepsHead = el("header", null, "history-section-head");
  const completion = el("span");
  stepsHead.append(el("h3", "Workflow steps"), completion);
  historyStages.append(stepsHead, journeyContext.progress);
  const records = el("div", null, "history-records");
  records.tabIndex = 0;
  const stepReading = el("section", null, "history-step-reading");
  const eventStages = {
    Upload:[], Baseline:["baseline","baseline_running"], Analyze:["analyzing","provider_selection"],
    Repair:["proposing"], Review:["changes","tests"], Build:["inspecting_candidate","testing"], Verify:["packaging","complete"],
  };
  // What this computer's Clang says about the two machines. Facts about the machines, not findings
  // about the project; asked once per page, and only when the check is between two different ones.
  let machines, machinesAsked = false;
  function machineNotes() {
    const original = journeyContext.value.plan?.original, target = journeyContext.value.root.document.target;
    if (!original || !target || original === target) return null;
    if (!machinesAsked) {
      machinesAsked = true;
      api.get("/api/machine-differences?" + new URLSearchParams({original, target})).then(answer => {
        machines = answer;
        if (selectedHistoryStep === "Analyze") selectHistoryStep("Analyze");
      }, () => {});
    }
    if (!machines) return null;
    const box = el("div", null, "history-machines");
    box.append(el("h5", "What Clang says about the two machines"));
    if (!machines.available) {
      box.append(el("p", machines.reason));
      return box;
    }
    box.append(el("p", machines.summary));
    if (machines.differences.length) {
      const list = el("ul", null, "history-notes");
      for (const item of machines.differences) {
        const line = el("li");
        // A type name arrives between backticks; show it as code.
        item.sentence.split("`").forEach((part, i) => part && line.append(i % 2 ? el("code", part) : part));
        list.append(line);
      }
      box.append(list);
    }
    box.append(el("small", machines.notice + (machines.target.clang ? " Asked of " + machines.target.clang + "." : "")));
    return box;
  }
  function selectHistoryStep(label) {
    const step = journeyContext.stages.find(s => s.label === label);
    if (!step) return;
    selectedHistoryStep = label;
    for (const node of journeyContext.progress.querySelectorAll("button"))
      node.setAttribute("aria-pressed", String(node.dataset.step === label));
    const heading = el("div", null, "shelf-check-heading");
    heading.append(el("h4",label), el("span",step.status));
    stepReading.replaceChildren(heading);
    const event = journeyContext.value.events.findLast(e => eventStages[label].includes(e.document.stage));
    if (event?.document.message) stepReading.append(el("p", event.document.message));
    // What Portsmith decided for a real repository: files left out, tests read, switches turned on.
    if (label === "Baseline" && journeyContext.value.plan?.notes?.length) {
      const notes = el("ul", null, "history-notes");
      for (const note of journeyContext.value.plan.notes) notes.append(el("li", note));
      stepReading.append(notes);
    }
    if (label === "Analyze") {
      const notes = machineNotes();
      if (notes) stepReading.append(notes);
    }
    if (step.seen && !step.current) stepReading.append(button("Inspect recorded step", () => {
      journeyContext.showSurface("stage", true);
      journeyContext.inspectStep(label);
    }, "quiet inspect-record"));
  }
  journeyContext.historyPane.append(historyStages, records);
  function drawHistory() {
    const history = journeyContext.value;
    const signature = JSON.stringify([journeyContext.stages, history.executions.map(r => r.id), history.failures,
      history.attempts, history.completed, history.events.at(-1)?.id, history.state.downloads, history.imported_baseline?.record, history.analyses?.map(r => r.record_id)]);
    if (signature === lastHistory) return;
    lastHistory = signature;
    const completed = journeyContext.stages.filter(s => s.status === "Completed").length;
    completion.textContent = completed + " / " + journeyContext.stages.length + " completed";
    selectHistoryStep(selectedHistoryStep || journeyContext.stages.find(s => s.current)?.label || journeyContext.stages[0]?.label);
    const executions = el("section",null,"history-executions");
    executions.append(el("h3","Execution records"));
    for (const record of [...history.executions].reverse()) {
      const run = record.document, row = el("article", null, "history-run");
      const head = el("div",null,"history-run-heading");
      head.append(el("h4", run.label));
      if (record.created_at_utc) {
        const date = new Date(record.created_at_utc);
        if (Number.isFinite(date.getTime())) {
          const time = el("time",date.toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"}));
          time.dateTime = record.created_at_utc;
          head.append(time);
        }
      }
      row.append(head,el("p",executionLabel(run)));
      const links = el("div", null, "history-links");
      if (run.run?.html_url) links.append(link("GitHub run " + run.run.id, run.run.html_url));
      const evidence = link("Download evidence", "/api/journey-evidence?id=" + record.id);
      evidence.setAttribute("aria-label","Download execution evidence for "+run.label+(run.run?.id ? " "+run.run.id : ""));
      links.append(evidence);
      row.append(links);
      executions.append(row);
    }
    for (const failure of history.failures || [])
      if (failure.partial) executions.append(link("Download partial evidence","/api/journey-evidence?id="+failure.id));
    if (executions.children.length === 1) executions.append(el("p","No executions recorded yet.","history-empty"));
    records.replaceChildren(stepReading, executions);
    if (history.attempts?.length) {
      const attempts = el("section", null, "history-attempts");
      attempts.append(el("h3","Model attempts"));
      for (const attempt of [...history.attempts].reverse()) {
        const row = el("details");
        row.append(el("summary","Attempt " + attempt.number + " · " + attempt.state),
          el("p","Requested model: " + (attempt.requested_model || "unknown") + (attempt.reasoning_effort ? " · "+attempt.reasoning_effort+" effort" : "")),
          el("p","Reported model: " + (attempt.reported_model || "unconfirmed")));
        if (attempt.reason) row.append(el("p",attempt.reason));
        attempts.append(row);
      }
      records.append(attempts);
    }
    const downloads = el("details", null, "history-downloads");
    downloads.append(el("summary","Downloads"));
    if (history.completed) {
      for (const [kind,label] of [["pdf","Download report"],["logs","Download complete log"]]) {
        const artifact = history.state.downloads?.[kind];
        if (artifact) downloads.append(link(label, "/api/journey-artifact?assessment=current&id="+artifact));
      }
    }
    if (history.imported_baseline || history.executions.some(r=>r.document.label==="Original baseline" && r.document.passed))
      downloads.append(link("Download baseline","/api/baseline-file?id="+journeyContext.id));
    for (const item of history.analyses || []) (item.analysis.objects || []).forEach((object,unit)=>
      downloads.append(link(object.path+" · RISC-V object","/api/journey-object?"+new URLSearchParams({id:item.record_id,unit}))));
    if (downloads.children.length>1) records.append(downloads);
  }
  return {
    drawHistory,
    records,
    get selectedHistoryStep() { return selectedHistoryStep; },
    set selectedHistoryStep(value) { selectedHistoryStep = value; },
    selectHistoryStep,
  };
}
