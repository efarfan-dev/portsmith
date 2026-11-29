/* Summarizes the saved execution stages and next work on Workbench. */
import { el } from "../shared/ui.js";

import { icon } from "../shared/icons.js";
import { matrixWord } from "./board-art.js";
import { runnerPhase } from "./build-board.js";

export function createWorkflowReadout(lane) {
  const display = el("div", null, "workflow-readout");
  const meter = el("span", null, "workflow-meter");
  meter.setAttribute("aria-hidden", "true");
  const position = el("span", null, "workflow-position");
  const detail = el("span", null, "workflow-detail");
  display.append(meter, position, detail);
  display.setAttribute("role", "status");
  display.setAttribute("aria-label", lane + " workflow");
  display.setAttribute("aria-atomic", "true");

  function setPhase(text, matrix) {
    const key = (matrix ? "led:" : "") + text;
    if (detail.dataset.phase === key) return;
    detail.dataset.phase = key;
    const graphic = matrix && matrixWord(text);
    if (graphic) detail.replaceChildren(el("span",text,"sr-only"),graphic);
    else detail.textContent = text;
  }
  function update(value, stages) {
    const index = stages.findIndex(step => step.current);
    const step = stages[index];
    const state = value.state;
    const caption = step ? `Step ${index + 1} of ${stages.length} · ${step.label}` : "Workflow";
    let note = step?.status || "";
    if (state.stage === "paused") note = "Paused";
    else if (state.stage === "canceled") note = "Canceled";
    else if (state.stage === "attention") note = "Needs attention";
    else if (state.stage === "packaging") note = "Packaging";
    else if (value.completed && !step) note = value.target_decision === "skip_tests" ? "Target checks skipped" : state.outcome || "Finished";
    else if (["baseline_running","testing"].includes(state.stage)) {
      const run = state.run;
      const running = run?.workflow_steps?.findLast(item => item.started_at && !item.completed_at && !item.conclusion);
      const finished = run?.workflow_steps?.findLast(item => item.completed_at && item.conclusion && item.conclusion !== "skipped");
      if (run?.status === "in_progress") note = running?.name || (finished ? finished.name + " · " + finished.conclusion : "Running");
      else note = run?.status === "queued" ? "Queued" : run?.status === "completed" ? "Collecting results" : "Waiting for runner";
    } else if (note === "Current") note = value.active ? "Running" : "";
    const runner = ["baseline_running","testing"].includes(state.stage);
    if (state.stage === "baseline" && value.root?.document.comparison_parent && !value.comparison_baseline) note = "Awaiting primary";
    const waiting = note === "Needs your review";
    const activity = {analyzing:"Analyzing", proposing:"Preparing", inspecting_candidate:"Inspecting", packaging:"Packaging"}[state.stage];
    const live = runner ? state.run?.status === "in_progress" && Boolean(state.run.id) : activity && value.active;
    const shortNote = runner ? runnerPhase(state.run) : waiting ? "Awaiting review" : activity && value.active ? activity : note;
    display.toggleAttribute("data-live", Boolean(live));
    display.toggleAttribute("data-waiting", waiting);
    display.toggleAttribute("data-stations", !runner && state.stage !== "history");
    if (position.textContent !== caption) position.textContent = caption;
    setPhase(shortNote,true);
    if (detail.title !== note) detail.title = note;
    for (let i = 0; i < stages.length; i++) {
      const stage = stages[i];
      const mark = meter.children[i] || meter.appendChild(el("i"));
      const tone = stage.status === "Failed" ? "failed" : stage.status === "Skipped" ? "skipped" :
        stage.current && !value.completed ? "current" : stage.status === "Completed" ? "done" : "waiting";
      if (!mark.firstChild) {
        const glyph = {Upload:"upload", Baseline:"sensor", Analyze:"search", Repair:"settings", Review:"diff", Build:"terminal", Verify:"check"};
        mark.append(icon(glyph[stage.label]));
      }
      if (mark.dataset.tone !== tone) mark.dataset.tone = tone;
      const label = stage.label + " · " + stage.status;
      if (mark.title !== label) mark.title = label;
    }
  }
  return {display, update, setPhase};
}
