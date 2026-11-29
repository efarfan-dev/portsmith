/* Mounts the Workbench and coordinates its saved run state and actions. */
import { openCheckReport } from "./check-report.js";
import { createComparisonOverview } from "./comparison-overview.js";
import { pickPrimaryModel, setupComparison } from "./model-picker.js";
import { evidenceDialog } from "./evidence-dialog.js";
import { mountRamScanner } from "../shared/local-ram.js";
import { createWorkflowReadout } from "./workflow-readout.js";
import { buildHistory } from "./build-history.js";
import { createBuildBoard } from "./build-board.js";
import { createRunUsage, usageReadings } from "./run-usage.js";
import { executionReview } from "./reviews.js";
import { renderPlatformRoute } from "../shared/platform-route.js";
import * as api from "../shared/api-client.js";
import { el, button, link, notice, dialog } from "../shared/ui.js";
import { icon } from "../shared/icons.js";
import { providerMark } from "../shared/provider-marks.js";
import { mountShell, rememberProject } from "../shared/app-shell.js";
import { checkPairs, createCheckDisplay, runCopy, targetCheckFailed } from "./check-tracks.js";
import { lineDelta } from "./patch-readout.js";
import { mountRunCircuit, runCircuitState } from "./run-circuit.js";
import { architectureName, createCPU } from "../shared/cpu.js";
import { LOCAL_SOURCE, runActivity, activityText, addedActivity } from "./run-activity.js";
import { sourceDownload } from "../shared/english-source.js";
import { createSourceReader } from "./source-reader.js";
import { shelfViews, shelfList, shelfFooter } from "./evidence-shelf.js";
import { createTerminal, commandHasError, outputHasError } from "./terminal.js";
import { retentionActions } from "./retention.js";
import { environmentName } from "../shared/environments.js";
import { localDiagnostic, canInterrupt, formatCommand, executionLabel, patchLines, outputGroups, progressFor, testsForRevision, targetRuns, sharedBaselineStatus } from "./workbench-view.js";
import { openExplainer } from "../shared/explainer.js";
import { targetTestScope } from "./journey-copy.js";
import { baselineDecision, checkList, targetCheckGroups, reviewCommands } from "./baseline-controls.js";
const params = new URLSearchParams(location.search),
  identifier = params.get("journey");
mountShell();
let comparisonView;
const providerName = (p) => (p === "claude" ? "Claude" : "Codex");
let profiles = {};
const envName = id => environmentName(id, profiles);
function commandText(stages) {
  return stages
    .map(
      (s) =>
        "$ " +
        formatCommand(s.argv) +
        (s.stdout ? "\n" + s.stdout : "") +
        (s.stderr ? "\n[stderr]\n" + s.stderr : "") +
        "\n[exit " +
        s.exit_code +
        "]",
    )
    .join("\n\n");
}
function showCheckResult(heading, count, total, failed, platform) {
  const label = failed ? (count === 1 ? "Check failed" : "Checks failed")
    : (count === 1 ? "Check matched" : "Checks matched");
  const score = el("span", null, "result-ring");
  score.style.setProperty("--filled", (100 * count / total) + "%");
  const fraction = el("span", count);
  fraction.append(el("small", "/" + total));
  score.append(fraction);
  const text = el("span", null, "result-title");
  text.append(el("span", label, "title-ink"), el("small", platform));
  heading.className = "verified-reading result-reading";
  heading.dataset.outcome = failed ? "failed" : "matched";
  heading.setAttribute("aria-label", count + " of " + total + " " + label.toLowerCase() + " on " + platform);
  heading.replaceChildren(score, text);
}

export function createWorkbench(host, id, onUpdate = () => {}, compareRuns = () => null, projectName = "", initialValue = null) {
  const provider = el("header", null, "journey-provider"),
    name = el("h2", "Codex"),
    control = el("div", null, "journey-controls"),
    progress = el("ol", null, "history-stage-list"),
    decision = el("section", null, "decision-scroll"),
    nav = el("div", null, "journey-details-nav"),
    secondary = el("section", null, "journey-secondary"),
    terminalHost = el("div");
  let stages = [];
  const badge=icon("mark");badge.classList.add("provider-glyph");
  provider.append(badge, name, control);
  progress.setAttribute("aria-label", "Workflow progress");
  nav.setAttribute("role", "tablist");
  nav.setAttribute("aria-label", "Source and evidence");
  const area = el("section", null, "working-area glass-shelf"), bar = el("div", null, "working-bar");
  const explain = button("Ask for explanation", opener => ask(opener, currentView === "Changes"), "quiet explanation-trigger");
  const outputPicker = el("div", null, "output-picker");
  terminalHost.className = "dock-output";
  terminalHost.append(outputPicker);
  const branchTag = el("span", null, "terminal-provider");
  const panel = el("div", null, "shelf-panel");
  panel.setAttribute("role", "tabpanel");
  panel.id = host.id + "-reader";
  const header = el("header", null, "shelf-heading");
  const glyph = el("span", null, "shelf-glyph"), title = el("h3", null, "title-ink"), shelfContext = el("small");
  const heading = el("div", null, "shelf-identity"), tools = el("div", null, "shelf-tools");
  heading.append(title, shelfContext);
  header.append(glyph, heading, tools);
  const historyPane = el("section", null, "shelf-history");
  const footer = shelfFooter();
  const instrument = createCheckDisplay();
  const expandChecks = button("Full report", opener => openCheckReport(opener,[value],envName), "quiet");
  expandChecks.setAttribute("aria-label","Open check results");
  expandChecks.prepend(icon("expand"));
  panel.append(header, secondary, terminalHost, instrument.panel, historyPane);
  bar.append(nav);
  area.append(bar, panel, footer.element);
  const branch = host.id.split("-")[0];
  progress.dataset.branch = area.dataset.branch = branch;
  const slot = branch === "codex" ? "Primary run" : "Comparison run";
  const workflow = createWorkflowReadout(slot);
  const buildBoard = createBuildBoard();
  const compareChecks = button("Compare check results", opener => {
    const runs = compareRuns();
    if (!runs) return;
    openCheckReport(opener,runs,envName);
  }, "compare-checks quiet");
  compareChecks.append(icon("arrow"));
  tools.append(explain, compareChecks, expandChecks);
  const usage = createRunUsage(id,[projectName,slot].filter(Boolean).join(" · "),{showScanner:false,lane:branch === "codex" ? "primary" : "comparison"});
  const identity = el("header",null,"lane-identity");
  const laneMark = el("span",null,"lane-provider-mark");
  laneMark.setAttribute("aria-hidden","true");
  const identityText = el("div",null,"lane-name");
  const laneModel = el("strong"), laneProvider = el("small");
  const clockLabel = el("small"), clockReading = el("strong");
  const clockButton = button("",opener=>usage.open(opener),"lane-clock");
  clockButton.setAttribute("aria-label","View usage for "+slot.toLowerCase());
  clockButton.title = "Open run usage";
  clockLabel.id = branch + "-time-label";
  clockReading.id = branch + "-time-value";
  clockButton.setAttribute("aria-describedby", clockLabel.id + " " + clockReading.id);
  clockButton.append(clockLabel,clockReading,icon("arrow"));
  const laneRole = el("span", slot);
  laneRole.id = branch + "-role";
  laneModel.id = branch + "-model";
  host.parentElement.setAttribute("role", "region");
  host.parentElement.setAttribute("aria-labelledby", laneRole.id + " " + laneModel.id);
  identityText.append(laneRole,laneModel,laneProvider);
  identity.append(laneMark,identityText,clockButton);
  host.before(identity);
  host.parentElement.append(usage.section, area);
  // Compact windows keep the selected surface in the same space as its sibling.
  const surfaces = el("div", null, "run-surfaces");
  surfaces.setAttribute("role", "group");
  surfaces.setAttribute("aria-label", slot + " workspace");
  area.id = branch + "-evidence";
  const stageButton = el("button", "Stage details"), evidenceButton = el("button", "Run evidence");
  stageButton.type = evidenceButton.type = "button";
  stageButton.setAttribute("aria-controls", host.id);
  evidenceButton.setAttribute("aria-controls", area.id);
  let surfaceChosen = false;
  function showSurface(surface, explicit = false) {
    if (explicit) surfaceChosen = true;
    host.parentElement.dataset.surface = surface;
    stageButton.setAttribute("aria-pressed", String(surface === "stage"));
    evidenceButton.setAttribute("aria-pressed", String(surface === "evidence"));
  }
  stageButton.onclick = () => showSurface("stage", true);
  evidenceButton.onclick = () => showSurface("evidence", true);
  surfaces.append(stageButton, evidenceButton);
  host.before(surfaces);
  const actions = el("div", null, "header-choices");
  actions.id = branch + "-choices";
  actions.setAttribute("aria-label", slot + " decisions");
  const options = el("button", "Actions", "lane-options");
  options.type = "button";
  options.append(icon("more"));
  options.popoverTargetElement = actions;
  options.setAttribute("aria-controls", actions.id);
  options.setAttribute("aria-expanded", "false");
  clockButton.before(options, actions);
  function fitActions() {
    const narrow = identity.clientWidth < 1050;
    actions.hidden = !actions.childElementCount;
    options.hidden = !narrow || actions.hidden;
    if (narrow) actions.setAttribute("popover", "auto");
    else actions.removeAttribute("popover");
  }
  const reduceRailMotion = matchMedia("(prefers-reduced-motion: reduce)");
  let railKey = "", railAnimations = [], pendingRail = null;
  function cancelRailMotion() {
    for (const effect of railAnimations) effect.cancel();
    railAnimations = [];
  }
  function animateRail(enter) {
    const strip = actions.querySelector(".choice-strip");
    const surface = actions.getClientRects().length ? strip : options;
    if (!surface?.getClientRects().length || reduceRailMotion.matches || !surface.animate) return null;
    const duration = enter ? 850 : 675;
    const ease = "cubic-bezier(.16,1,.3,1)";
    const warm = {opacity:1,transform:"translateY(0)"};
    const cold = {opacity:0,transform:enter ? "translateY(8px)" : "translateY(-7px)"};
    const main = surface.animate(enter ? [cold,warm] : [warm,cold],{duration,easing:ease,fill:"both"});
    railAnimations.push(main);
    if (surface === strip) {
      const buttons = [...strip.querySelectorAll("button,a")].filter(node=>node.getClientRects().length);
      buttons.forEach((node,index)=>{
        const fraction = (enter ? index : buttons.length-1-index)/Math.max(1,buttons.length-1);
        railAnimations.push(node.animate(enter ? [cold,warm] : [warm,cold],
          {duration:duration*.48, delay:duration*.39*fraction, easing:ease,fill:"both"}));
      });
    }
    return main;
  }
  function installRail() {
    if (!pendingRail) return;
    const {nodes,key,caption,context} = pendingRail;
    pendingRail = null;
    const arriving = key !== railKey && Boolean(key);
    railKey = key;
    cancelRailMotion();
    actions.inert = options.inert = false;
    actions.replaceChildren();
    if (nodes.length) {
      const strip = el("div",null,"choice-strip");
      if (context) {
        const label = el("small",null,"choice-context");
        label.append(icon(key==="changes" ? "file" : "appWindow"),el("span",context));
        actions.append(label);
      }
      strip.append(el("span",caption,"proposal-label"),...nodes);
      actions.append(strip);
    }
    fitActions();
    const main = arriving && animateRail(true);
    if (main) main.onfinish = cancelRailMotion;
  }
  function showControls(nodes) {
    const key = nodes.length ? value.state.stage : "";
    const review = key==="changes";
    const captions = {baseline:"Baseline",tests:"Target checks",complete:"Run results",paused:"Paused run",attention:"Needs attention"};
    const caption = review ? (value.proposal.response.decision==="needs_information" ? "Clarification needed" : "Proposed change") : captions[key] || "Run actions";
    const context = review ? (value.proposal.hunks?.[hunkIndex]?.path || "") :
      key==="baseline" ? envName(value.plan.original) : key==="tests" ? envName(value.root.document.target) : "";
    const leaving = Boolean(pendingRail);
    pendingRail = {nodes,key,caption,context};
    if (leaving && !reduceRailMotion.matches && key!==railKey) return;
    cancelRailMotion();
    if (railKey && key!==railKey) {
      const exit = animateRail(false);
      if (exit) {
        actions.inert = options.inert = true;
        exit.onfinish = installRail;
        return;
      }
    }
    installRail();
  }
  reduceRailMotion.addEventListener("change", settleRail);
  function settleRail() {
    if (reduceRailMotion.matches) {cancelRailMotion();installRail();}
  }

  actions.addEventListener("beforetoggle", event => {
    if (event.newState === "open") {
      const rect = options.getBoundingClientRect();
      actions.style.left = Math.max(8, Math.min(rect.right - 260, innerWidth - 268)) + "px";
      actions.style.top = Math.max(8, Math.min(rect.bottom + 6, innerHeight - 235)) + "px";
    }
    options.setAttribute("aria-expanded", String(event.newState === "open"));
  });
  actions.addEventListener("toggle", event => {
    if (event.newState === "open" && !pendingRail) {
      cancelRailMotion();
      const main = animateRail(true);
      if (main) main.onfinish = cancelRailMotion;
    }
  });
  actions.addEventListener("click", event => {
    if (actions.matches(":popover-open") && event.target.closest("button,a")) actions.hidePopover();
  });
  const actionSize = new ResizeObserver(fitActions);
  actionSize.observe(identity);
  let splitView = false;
  const chip = createCPU({panelLeads:true});
  host.append(provider, decision, chip.box);
  fitActions();
  let lastHistory, selectedHistoryStep;
  const historyStages = el("section", null, "history-stages");
  const stepsHead = el("header", null, "history-section-head");
  const completion = el("span");
  stepsHead.append(el("h3", "Workflow steps"), completion);
  historyStages.append(stepsHead, progress);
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
    const original = value.plan?.original, target = value.root.document.target;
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
    const step = stages.find(s => s.label === label);
    if (!step) return;
    selectedHistoryStep = label;
    for (const node of progress.querySelectorAll("button"))
      node.setAttribute("aria-pressed", String(node.dataset.step === label));
    const heading = el("div", null, "shelf-check-heading");
    heading.append(el("h4",label), el("span",step.status));
    stepReading.replaceChildren(heading);
    const event = value.events.findLast(e => eventStages[label].includes(e.document.stage));
    if (event?.document.message) stepReading.append(el("p", event.document.message));
    // What Portsmith decided for a real repository: files left out, tests read, switches turned on.
    if (label === "Baseline" && value.plan?.notes?.length) {
      const notes = el("ul", null, "history-notes");
      for (const note of value.plan.notes) notes.append(el("li", note));
      stepReading.append(notes);
    }
    if (label === "Analyze") {
      const notes = machineNotes();
      if (notes) stepReading.append(notes);
    }
    if (step.seen && !step.current) stepReading.append(button("Inspect recorded step", () => {
      showSurface("stage", true);
      inspectStep(label);
    }, "quiet inspect-record"));
  }
  historyPane.append(historyStages, records);
  function drawHistory() {
    const history = value;
    const signature = JSON.stringify([stages, history.executions.map(r => r.id), history.failures,
      history.attempts, history.completed, history.events.at(-1)?.id, history.state.downloads, history.imported_baseline?.record, history.analyses?.map(r => r.record_id)]);
    if (signature === lastHistory) return;
    lastHistory = signature;
    const completed = stages.filter(s => s.status === "Completed").length;
    completion.textContent = completed + " / " + stages.length + " completed";
    selectHistoryStep(selectedHistoryStep || stages.find(s => s.current)?.label || stages[0]?.label);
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
      downloads.append(link("Download baseline","/api/baseline-file?id="+id));
    for (const item of history.analyses || []) (item.analysis.objects || []).forEach((object,unit)=>
      downloads.append(link(object.path+" · RISC-V object","/api/journey-object?"+new URLSearchParams({id:item.record_id,unit}))));
    if (downloads.children.length>1) records.append(downloads);
  }
  const terminal = createTerminal(terminalHost);
  const circuit = mountRunCircuit(host, chip.box, terminalHost);

  let value,
    lastDecision = "", inspectionStep = "", progressSignature = "",
    currentView = "",
    pairs = [], userChoseView = false,
    captureDocument, captureRecord, sourceRevision,
    sourceReader, fileRequest = 0,
    stopped = false,
    busy = false;
  function humanExplanation(text) {
    const findings = new Map(
      (value.analysis?.findings || []).map((f) => [
        f.id,
        f.path ? f.path + (f.line ? ":" + f.line : "") : "the recorded finding",
      ]),
    );
    return String(text).replace(
      /\b(?:task|local|runtime)-[a-f0-9]{12}\b/g,
      (id) =>
        id.startsWith("task-")
          ? "for this project"
          : findings.get(id) || "recorded execution evidence",
    );
  }
  async function decide(kind, feedback = "", options, reviewedHash = value.decision_hash) {
    if (busy) return false;
    busy = true;
    decision.setAttribute("aria-busy", "true");
    const buttonStates = [...host.parentElement.querySelectorAll(".decision-scroll button,.header-choices button")].map((b) => [
      b,
      b.disabled,
    ]);
    for (const [b] of buttonStates) b.disabled = true;
    try {
      await api.action("journey-decide", {
        identifier:id, decision_hash:reviewedHash, decision:kind, feedback,
        actor:"Local user · interactive browser", ...(options ? {options} : {}),
      });
      surfaceChosen = false;
      if (["baseline_capture","test","baseline_without_sanitizer"].includes(kind)) {
        userChoseView=false;
        showSurface("evidence");
        await showView("Output").catch(error => notice("Decision saved. " + error.message, true));
      }
      lastDecision = "";
      await refresh();
      // A decision here can start work in the run shown beside this one; tell it to look now.
      dispatchEvent(new Event("portsmith:run-changed"));
      const heading = decision.querySelector("h2");
      if (heading?.getClientRects().length && !document.querySelector("dialog[open]")) {
        heading.tabIndex = -1;
        heading.focus({ preventScroll: true });
        heading.scrollIntoView({ block: "nearest" });
      }
      return true;
    } finally {
      busy = false;
      decision.removeAttribute("aria-busy");
      for (const [b, disabled] of buttonStates)
        if (b.isConnected) b.disabled = disabled;
    }
  }
  function action(label, kind, primary = false, feedback) {
    const reviewed = value.decision_hash;
    const b = button(
      label,
      () => decide(kind, feedback?.value || "", undefined, reviewed),
      primary ? "primary" : "secondary",
    );
    b.dataset.decision = kind;
    if (["revise","retry_proposal","authorize_provider"].includes(kind)) attemptsLeft(b);
    return b;
  }
  // After a repair has been accepted, this is the way back: the run points at the original
  // source again. Nothing is deleted (the accepted change stays in the history), but it cannot
  // be picked up again without a new repair request, so it asks once first.
  function undoChanges(opener, reviewed) {
    const model = providerName(value.selected_provider || value.root.document.provider);
    const modal = dialog("Undo the repair?", {returnFocus:opener});
    modal.dialog.classList.add("confirm-step");
    modal.body.append(
      el("p", "The run goes back to the source you uploaded. The repair you accepted is set aside; it stays in the run history."),
      el("p", "To use that repair again you would have to ask " + model + " for a new one, which uses one repair attempt.", "confirm-consequence"));
    const footer = el("footer", null, "baseline-footer");
    const keep = button("Keep the repair", () => modal.dismiss(), "quiet");
    const go = button("Undo repair", async () => {
      if (await decide("undo_changes", "", undefined, reviewed)) modal.dialog.close();
    }, "primary");
    footer.append(keep, go);
    modal.dialog.append(footer);
    keep.focus();
  }
  // Asking for another proposal sends the source to the model and uses one repair attempt, so
  // it opens one small pop-up first. The box in it is where someone says what the next attempt
  // must fix; left empty, the model is asked to try again from the recorded failure alone. The
  // pop-up keeps this off the run panel, which never changes size.
  function requestProposal(opener, reviewed) {
    const model = providerName(value.selected_provider || value.root.document.provider);
    const left = value.attempts_remaining;
    const modal = dialog("Request a new proposal", {returnFocus:opener});
    modal.dialog.classList.add("confirm-step","proposal-request");
    const field = el("label",null,"proposal-request-field");
    const correction = el("textarea");
    correction.name = "correction-feedback";
    correction.placeholder = "For example: keep the public header unchanged, or fix the sensor rounding only.";
    correction.className = "decision-feedback";
    correction.maxLength = 8192;
    correction.rows = 4;
    field.append(el("span","Instructions for the next attempt"),el("small","Optional"),correction);
    modal.body.append(
      el("p", model + " reads the recorded failure and proposes a new repair. Add instructions if you want it to fix something in particular, or leave the box empty."),
      field,
      el("p", "This sends the source and project memory to " + model + " and uses one repair attempt" +
        (typeof left === "number" ? " (" + left + " left)." : "."), "confirm-consequence"));
    const footer = el("footer", null, "baseline-footer");
    const keep = button("Cancel", () => modal.dismiss(), "quiet");
    const go = button("Send to " + model, async () => {
      if (await decide("retry_proposal",
        correction.value.trim() || "Return a valid source repair for the recorded failure using the required response format.", undefined, reviewed))
        modal.dialog.close();
    }, "primary");
    footer.append(keep, go);
    modal.dialog.append(footer);
    correction.focus();
  }
  // A link that sits in the row of panel buttons looks like the buttons beside it.
  function rowLink(text, url) {
    const a = link(text, url);
    a.className = "secondary";
    return a;
  }
  // Panel buttons use two or three plain words so a full row fits beside another run; the
  // longer wording is kept as the tooltip and the screen-reader description.
  function tip(b, full) {
    b.title = full;
    b.setAttribute("aria-description", full);
    return b;
  }
  // A button that spends a repair attempt says how many are left, so the count is on screen
  // where the choice is made.
  function attemptsLeft(b) {
    const left = value.attempts_remaining;
    if (typeof left !== "number") return b;
    if (left === 0) {
      b.disabled = true; b.title = "All repair attempts have been used.";
      return b;
    }
    const total = (value.attempts?.length || 0) + left;
    b.append(" ", el("small", left + " left", "attempts-left"));
    b.title = left + " of " + total + (total === 1 ? " repair attempt" : " repair attempts") + " left";
    return b;
  }
  function scope() {
    return el(
      "p",
      "Share this source and project memory with " +
        providerName((value.selected_provider || value.root.document.provider)) +
        " for analysis and a proposal.",
      "journey-scope",
    );
  }
  async function updateChecks(snapshot, operation, options) {
    const updated = await api.action("journey-decide", {identifier:id, decision_hash:snapshot.decision_hash,
      decision:operation, actor:"Local user · interactive browser", options});
    await refresh();
    return updated;
  }
  function choosePlatform(review) {
    const label = el("label","Original environment"), select = el("select"), wrapper = el("div");
    select.append(new Option("Select the original platform",""));
    for (const id of Object.keys(profiles)) select.append(new Option(envName(id), id));
    label.append(select);
    const use = button("Use platform",async () => {
      await updateChecks(value,"baseline_platform",{original:select.value});
      review.close();
    });
    use.disabled = true;
    select.onchange = () => { use.disabled = !select.value; };
    wrapper.append(label,use);
    return wrapper;
  }
  function executionScope() {
    const scope = value.execution_scope;
    const rows = el("dl",null,"target-scope");
    const limits = scope.limits || {};
    const entries = [
      ["GitHub repository", scope.repository || "Not connected"],
      ["Runner", scope.runner || "Not configured"],
      ["Limits", (limits.job_minutes ?? 20)+" min/job · "+(limits.check_seconds ?? 15)+" s/check · "+(limits.retries ?? 0)+" retries"],
    ];
    for (const [label,reading] of entries) {
      const row = el("div");
      row.append(el("dt",label),el("dd",reading));
      rows.append(row);
    }
    return rows;
  }
  function addReviewDiff(box) {
    if (value.root.document.translation_review) {
      const panel=el("details"); panel.append(el("summary","Reviewed English translation")); box.append(panel);
      panel.ontoggle=async()=>{
        if (!panel.open || panel.children.length>1) return;
        try {
          const translation=await api.get("/api/journey-translation?id="+id);
          const diff=el("pre",translation.diff,"journey-diff"); diff.tabIndex=0; panel.append(diff);
          for(const path of translation.paths) panel.append(link(path,api.sourceURL(value.project_id,path,translation.revision_id)));
        } catch(error) { notice(error.message,true); }
      };
    }
  }
  function boardEnvironment() {
    const original = ["baseline","baseline_running"].includes(value.state.stage === "attention" ? value.state.resume_stage : value.state.stage);
    return envName(original ? value.plan.original : value.root.document.target);
  }
  function updateStageContext() {
    if (!value.proposal?.hunks?.[hunkIndex]) hunkIndex = 0;
    workflow.update(value, stages);
    if (host.contains(buildBoard.board)) buildBoard.update(value,boardEnvironment(),hunkIndex);
    for (const link of progress.querySelectorAll("button")) {
      if (inspectionStep && link.textContent === inspectionStep) link.setAttribute("aria-current","location");
      else link.removeAttribute("aria-current");
    }
    const circuitState = runCircuitState(value);
    host.parentElement.dataset.circuit = circuitState;
    const stage = value.state.stage;
    const scene = stage === "attention" ? "attention"
      : stage === "baseline" && value.root.document.comparison_parent && !value.comparison_baseline ? "waiting"
      : stage === "changes" && value.proposal?.response.decision === "patch" ? "review"
      : stage === "proposing" ? "repair"
      : circuitState === "building" ? "build" : "";
    const signal = scene === "review" ? (value.proposal.record_id || value.decision_hash) + "/" + hunkIndex
      : workflow.display.querySelector(".workflow-detail").textContent;
    circuit.update(inspectionStep ? "" : scene, signal, value.active);
    if (inspectionStep === "Baseline") chip.setPlatform("Original", value.plan.original, profiles);
    else chip.update(value, profiles);
    return scene;
  }
  let recordedPanel;
  function clearRecordedPanel() {
    recordedPanel?.stop();
    recordedPanel = null;
  }
  function inspectStep(step, moveFocus = true) {
    clearRecordedPanel();
    inspectionStep=step;host.parentElement.dataset.stage="inspection";showControls([]);
    updateStageContext();
    host.append(chip.box);
    const box=el("div",null,"journey-decision");
    const previousReader = {view:currentView,group:selectedGroup,command:commandIndex,filtered:diagnosticOnly};
    const back=button("Return to current step",()=>{
      const restoreReader = recordedPanel && currentView === "Output";
      inspectionStep="";renderDecision();
      if (restoreReader && previousReader.view) {
        selectedGroup=previousReader.group;commandIndex=previousReader.command;diagnosticOnly=previousReader.filtered;
        showView(previousReader.view);
      }
      historyButton.focus({preventScroll:true});
    },"quiet");
    box.append(el("h2",step),back);
    if (step==="Baseline") {
      const importedRun = value.imported_baseline?.reported_origin?.run_id;
      const origin = importedRun ? "Imported run " + importedRun : sharedBaselineStatus(value);
      box.append(el("p",origin + " · " + envName(value.plan.original)),checkList(value,{explain:explainCheck}));
      if (value.imported_baseline || value.executions.some(r=>r.document.label==="Original baseline"&&r.document.passed))
        box.append(link("Download baseline","/api/baseline-file?id="+id));
    } else if (step==="Review" || step==="Repair") {
      if (value.proposal) box.append(el("p",humanExplanation(value.proposal.response.explanation)));
      if (value.proposal?.hunks?.length) showView("Changes");
      addReviewDiff(box);
    } else if (step==="Upload") {
      box.append(el("p",envName(value.plan.original)+" → "+envName(value.root.document.target)),
        button("Open project files",()=>chooseView("Files"),"quiet"));
    } else if (step==="Analyze") {
      for (const f of value.analysis?.findings || []) box.append(el("p",f.message || f.summary || f.path));
      box.append(button("Open compiler output",()=>chooseView("Output"),"quiet"));
    } else {
      const run=value.executions.filter(r=>r.document.label==="Target tests").at(-1);
      if (run) box.append(el("p",executionLabel(run.document)),link("Run "+run.document.run.id,run.document.run.html_url));
      box.append(button("Open recorded commands",()=>chooseView("Output"),"quiet"));
    }
    if (step === "Baseline" || step === "Build") {
      const original = step === "Baseline";
      const record = original ? value.executions.findLast(r=>r.document.label==="Original baseline") :
        targetRuns(value.executions,value.candidate_revision).at(-1);
      recordedPanel = buildHistory({record,value,environment:envName(original ? value.plan.original : value.root.document.target),
        step,stages,slot,split:buildBoard.board.hasAttribute("data-split"),chip:chip.box,back,box});
      if (recordedPanel) {
        selectedGroup = record.id;
        commandIndex = record.document.stages.findIndex(stage=>stage.name==="build");
        diagnosticOnly = true;
        showView("Output");
      }
    }
    decision.replaceChildren(box);
    decision.dispatchEvent(new Event('workbench-heading',{bubbles:true}));
    const heading = box.querySelector("h2");
    heading.tabIndex = -1;
    if (moveFocus) heading.focus({preventScroll:true});
  }
  function renderDecision() {
    clearRecordedPanel();
    const scene = updateStageContext();
    const box = el(
      "div",
      null,
      value.completed ? "journey-outcome" : "journey-decision",
    );
    const state = value.state.stage;
    const previousStage = host.parentElement.dataset.stage;
    host.parentElement.dataset.stage = state;
    if (!surfaceChosen && state !== previousStage && previousStage !== "inspection") {
      showSurface(["baseline_running", "testing", "packaging", "complete"].includes(state) ? "evidence" : "stage");
    }
    const copy = runCopy(value, envName, pairs);
    if (state === "baseline" && value.root.document.comparison_parent) {
      const snapshot=value, choice=snapshot.comparison_baseline;
      box.append(el("h2",choice ? "Ready to start the comparison" : "Waiting for the primary baseline"),
        el("p",choice ? "Review the shared baseline and source before starting this run." : "Choose the baseline in the primary run. This run will use the same checks."));
      if (choice) box.append(button("Review comparison run",opener=>{
        const model=snapshot.selected_model || providerName(snapshot.selected_provider);
        const modal=evidenceDialog("Review comparison run",opener,"comparison-review","terminal",model);
        modal.body.append(el("p","Share this revision, its task and project memory with "+model+" for an independent repair proposal."),
          el("h3",sharedBaselineStatus(compareRuns()?.[0] || snapshot)+" · "+envName(snapshot.plan.original)),checkList(snapshot));
        if (choice==="baseline_capture") {
          modal.body.append(el("p","A compatible original run is reused when available. If a new run is needed, GitHub receives the source in "+(snapshot.execution_scope.repository || "the selected repository")+"."),
            reviewCommands(snapshot.plan.commands || [],"Review exact commands"));
        }
        const footer=el("footer",null,"model-picker-actions");
        footer.append(button("Approve sharing and start run",async()=>{
          if (await decide(choice,"",undefined,snapshot.decision_hash)) modal.dialog.close();
        },"primary"));
        modal.dialog.append(footer);
      },"primary"));
    } else if (state === "baseline") {
      baselineDecision(box, {value, envName, decide, choosePlatform, mutate:updateChecks, explain:explainCheck});
    } else if (state === "changes") {
      const proposal = value.proposal;
      const paths=new Set((proposal.hunks || []).map(h=>h.path));
      const file = paths.size === 1 ? [...paths][0].split("/").pop() : null;
      const heading = proposal.response.decision === "needs_information" ? "Clarification needed"
        : file ? "Review " + file : paths.size ? "Review changes to " + paths.size + " files" : "Review the proposal";
      const patch = proposal.response.decision === "patch";
      const hasEdits = patch && proposal.hunks?.length;
      box.append(el("h2",heading,hasEdits ? "build-description" : undefined));
      if (patch && !hasEdits)
        box.append(el("p", "0 proposed edits for " + envName(value.root.document.target) + ".", "review-target"));
      const reasoning = button("Why this change?", opener => ask(opener, true), "quiet keep-reason review-chat");
      reasoning.prepend(icon("chat"));
      box.append(reasoning);
      if (proposal.response.questions.length && proposal.response.decision !== "needs_information") {
        const list = el("ul");
        for (const q of proposal.response.questions)
          list.append(el("li", q.question));
        box.append(list);
      }
      const a = el("div", null, "decision-actions");
      if (proposal.response.decision === "patch") {
        const accept = action("Accept changes", "apply", true);
        accept.prepend(icon("check"));
        a.append(accept);
      }
      if (proposal.response.decision === "needs_information" && value.attempts_remaining !== 0) {
        const snapshot = value.decision_hash;
        a.append(button("Answer questions", opener => {
          const modal = evidenceDialog("Clarify the proposal", opener, "proposal-reason", "diff", projectName);
          for (const item of proposal.response.questions) modal.body.append(el("p", item.question));
          const label = el("label", "Your clarification");
          const answer = el("textarea"); label.append(answer);
          const reply = button("Send clarification", async () => {
            if (await decide("revise", answer.value.trim(), undefined, snapshot)) modal.dialog.close();
          }, "primary");
          reply.disabled = true;
          answer.oninput = () => { reply.disabled = !answer.value.trim(); };
          modal.body.append(label, reply); answer.focus();
        }, "primary"));
      }
      const reject = tip(action("Reject", "original"), "Reject the changes and keep the original");
      reject.prepend(icon("undo"));
      a.append(reject);
      addReviewDiff(box);
      box.append(a);

    } else if (state === "tests" && value.execution_scope.retained_failure && !value.execution_scope.updated_worker) {
      const target = envName(value.root.document.target);
      const provider = providerName(value.selected_provider || value.root.document.provider);
      const remaining = value.attempts_remaining;
      const heading = el("h2","Target checks failed on " + target);
      box.append(heading);
      const recorded = pairs.filter(row => row.target);
      const failed = recorded.filter(targetCheckFailed);
      if (failed.length) showCheckResult(heading, failed.length, recorded.length, true, target);
      const choices = el("div",null,"decision-actions");
      if (remaining && value.provider_selected) {
        box.append(el("p","Send the current source and recorded failure to " + provider + " for a new repair. " +
          remaining + (remaining === 1 ? " attempt remains." : " attempts remain.")));
        choices.append(action("Request " + provider + " repair","authorize_provider",true));
      } else {
        box.append(el("p", remaining ? "Connect a provider to request a repair, or finish with the recorded results." :
          "All repair attempts have been used. The source and failed checks are available to download."));
        if (remaining) choices.append(rowLink("Connect provider","/settings.html?" + new URLSearchParams({journey:id})));
      }
      const inspect = button("Failed checks",opener=>openCheckReport(opener,[value],envName,{failedOnly:true}),"secondary");
      inspect.append(icon("arrow"));
      const finish = tip(action("Finish","skip_tests"), "Finish with the recorded results");
      finish.className = "quiet";
      choices.append(inspect, finish);
      box.append(choices);
    } else if (state === "tests") {
      const platform = value.root.document.target;
      const cpu = architectureName(profiles[platform]?.cpu || platform);
      const keeping = value.candidate_revision === value.root.revision_id;
      const heading = el("h2", (keeping ? "Test the original source on " : "Test the repair on ") + envName(platform) + "?");
      const passed = pairs.filter(row => row.original === "Passed").length;
      box.append(
        heading,
        el(
          "p",
          passed ? passed + (passed === 1 ? " check passed on " : " checks passed on ") + envName(value.plan.original) +
            ". Run the checks on " + envName(platform) + " and compare the results." : targetTestScope(value.executions, value.original_check_requested),
        ),
      );
      if (keeping && value.proposal?.response.decision === "no_change") {
        const why = el("details",null,"keep-reason");
        why.append(el("summary","Why keep the original?"), el("p",humanExplanation(value.proposal.response.explanation)));
        box.append(why);
      }
      const a = el("div", null, "decision-actions");
      const build = button("Test on " + cpu, opener => {
        const modal = dialog("Review target build", {returnFocus:opener});
        const scope = value.execution_scope;
        modal.dialog.classList.add("target-build-review");
        modal.body.append(el("p",[projectName,slot].filter(Boolean).join(" · "),"review-context"),
          el("h3","Build and test on "+envName(platform)),executionScope());
        modal.body.append(targetCheckGroups(value));
        if (scope.commands?.length) modal.body.append(reviewCommands(scope.commands));
        if (scope.needs_check_worker) {
          modal.body.append(el("p","Update the execution worker to run the selected CTest checks."),
            link("Review worker update in Settings","/settings.html"));
        } else if (scope.repository && scope.runner) {
          const reviewed = value.decision_hash;
          const pause = el("input"), choice = el("label",null,"review-failure-choice");
          pause.type="checkbox";
          choice.append(pause,el("span","Review a failed run before sending it to the provider."));
          const footer = el("footer", null, "baseline-footer target-footer");
          modal.dialog.append(footer);
          footer.append(choice, button("Approve target build",async()=>{
            if (value.decision_hash!==reviewed) throw Error("The review changed. Reopen the target build review.");
            if (await decide("test", "", pause.checked ? {review_failure:true} : undefined, reviewed)) modal.dialog.close();
          },"primary"));
        } else if (scope.repository) {
          modal.body.append(el("p","No runner is configured for "+envName(platform)+"."));
        } else modal.body.append(link("Connect GitHub in Settings","/settings.html"));
      },"primary");
      build.dataset.decision="test";
      tip(build, "Build and test on " + envName(platform));
      a.append(build,tip(action("Skip test", "skip_tests"), "Download the source without testing it on " + envName(platform)));
      if (value.candidate_revision !== (value.root.document.initial_candidate || value.root.revision_id)) {
        const reviewed = value.decision_hash;
        const back = tip(button("Undo repair", opener => undoChanges(opener, reviewed), "quiet"), "Go back to the source you uploaded");
        back.dataset.decision = "undo_changes";
        back.prepend(icon("undo"));
        a.append(back);
      }
      if (value.root.document.target === "linux-riscv64") {
        a.querySelector('[data-decision="test"]').disabled = true;
        box.append(el("p","No native RISC-V runner is configured. Cross-compilation does not establish runtime behavior.","helper"));
      }
      if (value.execution_scope.updated_worker)
        box.append(el("p","The worker has changed since the failed run. Review its updated scope before testing again.","helper"));
      box.append(a);
    } else if (value.completed) {
      box.append(el("h2", copy?.heading || value.state.outcome));
      const detail = copy ? copy.detail : (value.state.verified
        ? "The recorded baseline and target checks matched for these inputs."
        : "This source is not verified against an original runtime baseline.");
      if (detail) box.append(el("p", detail));
      const target = targetRuns(value.executions, value.candidate_revision).at(-1)?.document;
      if (!value.imported_baseline && !value.original_check_requested && !value.executions.some(r=>r.document.label==="Original baseline"))
        box.append(el("p","Original comparison skipped.","comparison-note"));
      if (value.imported_baseline) box.append(el("p","Original comparison uses your imported baseline file.","comparison-note"));
      if (!copy) box.append(el("p",target ? "Target result · "+executionLabel(target)+" · "+target.test_count+" checks." : "Target tests were not run."));
      const a = el("div", null, "journey-downloads");
      const zip = sourceDownload("Download ZIP", value);
      zip.title = "Download the source as a ZIP";
      zip.className = "primary-download"; zip.append(icon("download"));
      if (copy && value.recorded_outcome?.target_status==="Skipped" && value.recorded_outcome.original_count) {
        const heading=box.querySelector("h2");
        const [original,target]=copy.heading.split(" · ");
        if (target) {
          heading.classList.add("split-result");
          heading.setAttribute("aria-label",copy.heading);
          heading.replaceChildren(el("em",original),el("span"," · "+target));
        }
      }
      const matched = value.recorded_outcome?.matched ?? value.state.verified;
      if (matched && pairs.length && pairs.every(row => row.status === "matched")) {
        const heading = box.querySelector("h2");
        showCheckResult(heading, pairs.length, pairs.length, false, envName(value.root.document.target));
      } else if (value.recorded_outcome?.target_status === "Failed") {
        const recorded = pairs.filter(row => row.target);
        const failed = recorded.filter(targetCheckFailed);
        if (failed.length) showCheckResult(box.querySelector("h2"), failed.length, recorded.length, true, envName(value.root.document.target));
      }
      const results = button("Results",opener=>openCheckReport(opener,[value],envName),"secondary results-open");
      results.append(icon("arrow"));
      a.append(zip,results);
      box.append(a);
    } else if (state === "attention" && value.state.resume_stage === "provider_selection") {
      const issue = localDiagnostic(value);
      const controls = el("div",null,"decision-actions");
      if (value.execution_scope?.retained_failure) {
        // A failed target run with "review a failed run" ticked stops here too: say what happened, not what step this is.
        // It comes first: what the target machine found is the news, also when this computer's own
        // inspection stopped at a header it does not have (mio on Windows: <windows.h>).
        box.append(el("h2","Target checks failed on " + envName(value.root.document.target)), el("p",value.state.message));
        if (issue) controls.append(button("View diagnostic",() => openDiagnostic(issue),"primary"));
      } else if (issue) {
        box.append(el("h2","Local inspection incomplete"),
          el("p","Clang stopped" + (issue.location ? " at " + issue.location : " with exit " + issue.exit) +
            (issue.missing ? " because the local inspection could not find <" + issue.missing + ">." : ".")));
        controls.append(button("View diagnostic",() => openDiagnostic(issue),"primary"));
      } else box.append(el("h2","Local inspection complete"), el("p",value.state.message));
      if (value.provider_selected) {
        box.append(scope());
        controls.append(action("Share source for repair","authorize_provider",!issue));
      }
      controls.append(action("Review target build","keep_after_analysis",!issue && !value.provider_selected));
      box.append(controls);
    } else if (state === "attention") {
      // The sanitizer stopped the original tests: said as such, with a way forward in place of
      // collecting a run that has already finished, so the row of buttons keeps its length.
      const sanitizer = value.sanitizer_stop;
      box.append(
        el("h2", value.state.resume_stage === "proposing" ? "Repair request stopped" : sanitizer ? "Sanitizer stopped the run" : "Run needs attention"),
        el("p", value.attempts?.at(-1)?.reason && value.state.resume_stage === "proposing"
          ? value.attempts.at(-1).reason : value.state.message),
      );
      const recovery = el("div",null,"decision-actions");
      if (value.state.resume_stage==="proposing" && !value.active)
        recovery.append(tip(action("Skip repair","keep_after_analysis",!value.correction_available), "Keep the current source and review the target checks"));
      if (value.state.resume_stage==="proposing" && (value.attempts?.at(-1)?.state==="awaiting collection" || (value.attempts?.at(-1)?.state==="response received" && !value.proposal)))
        box.append(button("Check existing request",()=>controlWork("resume"),"secondary"));
      if (value.correction_available) {
        const reviewed = value.decision_hash;
        recovery.prepend(tip(attemptsLeft(button("New proposal", opener => requestProposal(opener, reviewed), "primary")), "Request a new repair proposal"));
      }
      if (sanitizer)
        box.append(tip(action("Skip sanitizer", "baseline_without_sanitizer", true),
          "Build and test again with the sanitizer off. The run will say so."));
      else if (["baseline_running", "testing"].includes(value.state.resume_stage))
        box.append(
          tip(button(
            "Resume collection",
            () => controlWork("resume"),
            "secondary",
          ), "Resume collecting the run that already started"),
        );
      if (value.execution_scope.updated_original)
        box.append(tip(action("Review updated plan", "review_updated_baseline", true), "Review the updated plan for the original run"));
      if (value.state.resume_stage === "baseline_running")
        box.append(
          tip(action(
            "Skip original run",
            "continue_without_baseline",
          ), "Continue without running on the original platform"),
        );
      recovery.append(
        tip(action(
          "Download so far",
          "download_available",
        ), "Download the source and assessment available so far"),
        rowLink("Open Settings", "/settings.html?" + new URLSearchParams({ journey: id })),
      );
      box.append(recovery);
    } else if (state === "paused" || state === "canceled") {
      box.append(
        el("h2", state === "paused" ? "Work paused" : "Work canceled"),
        el("p", value.state.message),
      );
      if (state === "canceled" && value.collection_available)
        box.append(
          button("Collect existing-run evidence", () => controlWork("collect")),
        );
      if (state === "paused")
        box.append(
          button(
            "Resume authorized work",
            () => controlWork("resume"),
            "primary",
          ),
        );
      // A cancelled run cannot be resumed (by design), which used to leave this panel with no
      // way forward at all. It now always offers somewhere to go.
      if (state === "canceled") {
        const again = link("Start a new check", "/"), all = link("All projects", "/projects.html#drafts");
        again.className = "secondary"; all.className = "quiet";
        box.append(again, all);
      }
    } else if (["baseline_running","testing"].includes(state)) {
      // The board is the visible heading. Keep the full stage description for assistive technology.
      box.append(el("h2", copy?.heading || value.state.message, "sr-only build-description"));
    } else {
      const heading = el("h2", copy?.heading || value.state.message);
      heading.setAttribute("aria-live", "polite");
      box.append(heading);
      if (copy?.detail) box.append(el("p",copy.detail));
      else if (pairs.some(r=>r.status==="different")) box.append(el("p","Last target run on "+envName(value.root.document.target)+" differed on "+
        pairs.filter(r=>r.status==="different").map(r=>r.name).join(", ")+"."));

      const event = value.events[value.events.length - 1];
      if (event?.created_at_utc && value.active && !["baseline_running","testing","packaging"].includes(state)) {
        const stamp = new Date(event.created_at_utc);
        if (Number.isFinite(stamp.getTime())) {
          const timing = el("p", "", "helper phase-timing");
          let first = event;
          for (let i = value.events.length - 2; i >= 0 && value.events[i].document.stage === state; i--)
            first = value.events[i];
          timing.dataset.started = first?.created_at_utc || event.created_at_utc;
          timing.dataset.updated = event.created_at_utc;
          box.append(timing);
        }
      }

    }
    const choices = box.querySelector(".decision-actions,.journey-downloads,.baseline-choices");
    if (["tests","complete"].includes(state) && value.proposal && value.candidate_revision!==value.root.revision_id && profiles[value.plan.original]) {
      const receipt=value.original_recheck;
      const recheckActions = value.completed && choices ? choices : box;
      if (receipt?.result_id) {
        box.append(el("p",value.verified_repair ? "This repaired revision passed on both platforms." :
          "Original-platform recheck " + (receipt.passed ? "passed" : "failed") + " · run " + receipt.run_id));
      } else if (receipt?.submitted) {
        recheckActions.append(button("Collect original-platform check",async()=>{
          await api.action("resume",{plan_id:receipt.plan_id,timeout_seconds:4,poll_seconds:1}); await refresh();
        },"quiet"));
      } else {
        recheckActions.append(tip(button("Recheck on " + envName(value.plan.original),async opener=>{
          const plan=await api.action("journey-original-recheck",{identifier:id});
          if (!plan.document) throw Error(plan.missing_configuration?.join(" ") || "Review the runner connection in Settings.");
          await executionReview(plan,refresh,opener,api,{recheck:true});
        },"quiet"), "Run the repaired source on " + envName(value.plan.original) + " again"));
      }
    }
    const controls = [...box.children].filter(node => node === choices || node.matches("button,a"));
    for (const note of box.querySelectorAll(".baseline-copy > p")) box.append(note);
    const supplemental = [...box.children].filter(node =>
      !controls.includes(node) && node.matches("p,ul,label,details") && node.textContent.trim());
    // The compact stage shows the heading and its actions only; the longer notes are not shown.
    // One exception: when a run has stopped (needs attention, paused or cancelled), the reason
    // stays on the panel as a single line under the heading, because nothing else on the page
    // says why or what happens to work already sent off.
    const reason = ["attention","paused","canceled"].includes(state) ? supplemental.find(node => node.matches("p")) : null;
    supplemental.forEach(node => node.remove());
    host.parentElement.toggleAttribute("data-compact-stage", true);
    showControls(controls);
    const score = box.querySelector(".result-reading");
    const brief = box.querySelector(".baseline-brief");
    const heading = score || box.querySelector("h2:not(.build-description)");
    const panel = buildBoard.mount(chip.box,heading,boardEnvironment(),value,hunkIndex);
    if (reason && heading) {
      reason.className = "stage-reason";
      reason.dataset.tone = state === "attention" ? "problem" : "note";      // a pause or cancel is the user's own doing, not a fault
      reason.title = reason.textContent;
      heading.after(reason);
    }
    box.prepend(workflow.display,panel);
    if (brief && !brief.textContent.trim()) brief.remove();
    decision.replaceChildren(box);
    if (previousStage && previousStage !== state) box.classList.add("stage-arrival");
    decision.dispatchEvent(new Event('workbench-heading',{bubbles:true}));
  }
  async function controlWork(action) {
    await api.action("journey-control", {
      identifier: id,
      action,
      actor: "Local user · interactive browser",
    });
    await refresh();
  }
  function updateFileContext(path) {
    if (currentView !== "Files") return;
    updateShelfFooter(path);
    const end = path?.lastIndexOf("/") ?? -1;
    shelfContext.textContent = end < 0 ? projectName : path.slice(0,end).replaceAll("/", " / ");
  }
  async function files(preferredPath) {
    const revision = value.candidate_revision;
    const request = ++fileRequest;
    if (sourceRevision !== revision || !sourceReader) {
      sourceReader = null;
      sourceRevision = revision;
      const status = el("div", null, "source-load-state");
      const message = el("p", "Opening project files…");
      message.setAttribute("role", "status");
      status.append(message);
      secondary.replaceChildren(status);
      const current = () => request === fileRequest && value.candidate_revision === revision && currentView === "Files";
      let manifest;
      try {
        manifest = await api.get("/api/project?" + new URLSearchParams({id: value.project_id, revision}));
      } catch {
        if (current()) {
          message.textContent = "Couldn’t load the file list.";
          status.append(button("Try again", () => files(preferredPath), "secondary"));
        }
        return;
      }
      if (!current()) return;
      sourceReader = createSourceReader({
        paths: manifest.manifest.files.map(file => file.path),
        project: value.project_id, revision, paneId: host.id,
        journey: id, onPath: updateFileContext,
      });
    }
    if (secondary.firstChild !== sourceReader.element) secondary.replaceChildren(sourceReader.element);
    await sourceReader.open(preferredPath);
    updateFileContext(sourceReader?.path);
  }
  const commandList = shelfList("Commands");
  terminalHost.querySelector(".terminal-pane").append(commandList.element);
  let commandSignature = "";
  let hunkIndex = 0, selectedGroup = "", commandIndex = 0, lastOutput = "", lastStage = "";
  function explainCheck(opener,index,snapshot) {
    return ask(opener,false,{index,snapshot});
  }
  async function ask(opener, hunk = false, check = null) {
    const snapshot = check?.snapshot || value;
    const provider = (snapshot.selected_provider || snapshot.root.document.provider), revision = snapshot.candidate_revision;
    const group = outputGroups(snapshot).find(item => item.id === selectedGroup);
    const command = !check && !hunk && group?.stages[commandIndex];
    const piece = hunk ? snapshot.proposal?.hunks?.[hunkIndex] : null;
    const selection = check ? {kind:"check",record:snapshot.plan_record_id,index:check.index} : hunk ? {kind:piece ? "hunk" : "proposal", record:snapshot.proposal.record_id, index:piece ? hunkIndex : 0}
      : command ? {kind:"output", record:group.id, index:commandIndex}
      : {kind:"stage", record:snapshot.events.at(-1).id, index:0};
    const project = await api.get("/api/project?" + new URLSearchParams({id:snapshot.project_id,revision}));
    const selectedLabel = check ? snapshot.plan.baseline_cases[check.index].name : hunk ? (piece?.path || "Proposal")
      : command ? group.label : snapshot.state.message;
    const memory = piece && snapshot.root.document.memory?.items?.find(item =>
      item.project_id === snapshot.project_id && item.details?.source_url &&
      new URL(item.details.source_url, location.origin).searchParams.get("path") === piece.path);
    await openExplainer([{provider, client:api, reload:refresh,
      getModel:() => ({project, rationale:hunk ? humanExplanation(snapshot.proposal.response.explanation) : null,
        selectedLabel, memory, tested:testsForRevision(snapshot.executions,revision),
        presentation:{summary:{name:project.project.name},next_message:snapshot.state.message}})}],
      {provider, journey_id:id, selection, selectedLabel, commands:command ? group.stages.map(stage => ({
        name:stage.name, argv:formatCommand(stage.argv), exit:stage.exit_code, stdout:stage.stdout, stderr:stage.stderr,
      })) : []}, opener);
  }
  let remoteKey = null, diagnosticOnly = false;
  async function openDiagnostic(issue) {
    showSurface("evidence", true);
    userChoseView=true;selectedGroup=issue.record;commandIndex=issue.index;diagnosticOnly=true;
    await showView("Output");
    const log=terminalHost.querySelector(".terminal-output");
    log.focus({preventScroll:true});log.scrollTo(0,0);log.scrollIntoView({block:"nearest"});
  }
  function drawOutput(previous) {
    const remote = ["baseline_running","testing"].includes(value.state.stage);
    const groups = outputGroups(value,captureDocument);
    const modelStage = ["analyzing","proposing","inspecting_candidate"].includes(value.state.stage);
    const model = value.provider_model || value.selected_model || providerName(value.selected_provider);
    const modelActivity = modelStage ? model + " · " + (value.state.stage === "proposing" ? "Preparing a repair" :
      value.state.stage === "analyzing" ? "Analyzing source" : "Inspecting the candidate") : "";
    const relatedRuns = compareRuns();
    const baselineLabel = receipt => {
      const shared = relatedRuns?.every(run => run.executions?.some(item => item.document.label === "Original baseline" &&
        item.document.run?.id === receipt.run?.id)) || (receipt.journey_id && receipt.journey_id !== value.id);
      return (shared ? "Shared original baseline · " : "Original baseline · ") + envName(value.plan.original);
    };
    const targetSkipped=value.completed && value.target_decision==="skip_tests" && !targetRuns(value.executions,value.candidate_revision).length;
    if(targetSkipped) groups.push({id:"target-skipped",label:"Target tests · Skipped",stages:[],note:"Target tests skipped. No target commands ran."});
    for (const group of groups) {
      const receipt = value.executions.find(record => record.id === group.id)?.document;
      if (receipt?.label === "Original baseline")
        group.label = baselineLabel(receipt) + " · run " + receipt.run.id;
      else if (group.imported && relatedRuns?.every(run => run.imported_baseline?.sha256 && run.imported_baseline.sha256 === value.imported_baseline?.sha256))
        group.label = "Shared original baseline · " + envName(value.plan.original) + " · imported";
    }
    const incoming = modelActivity || (remote ? [value.state.stage,value.state.run?.id || "pending"].join("/") : "");
    if (incoming !== remoteKey) {
      if (incoming || remoteKey) {selectedGroup=incoming ? "" : groups.at(-1)?.id || "";commandIndex=0;}
      remoteKey=incoming;
    }
    if (!groups.some(g => g.id === selectedGroup) && !remote && !modelStage) {
      const diagnostic = value.state.resume_stage === "provider_selection" && localDiagnostic(value);
      selectedGroup = diagnostic?.record || groups.at(-1)?.id || "";
      commandIndex = diagnostic?.index || 0;
    }
    const group = groups.find(g => g.id === selectedGroup);
    const style = group?.local ? "Local analysis" : group ? "Recorded output" :
      remote ? "Live activity" : "Waiting for output";
    const key = JSON.stringify([groups.map(g => [g.id,g.label]), selectedGroup, commandIndex, incoming, value.state.run?.id]);
    if (lastOutput !== key) {
      lastOutput = key;
      const source = el("select");
      source.setAttribute("aria-label","Output source");
      if (remote || modelStage || !groups.length) source.append(new Option(modelActivity || (remote ? "Current run · live activity" : "Waiting for output"), ""));
      for (const g of groups) source.append(new Option(g.label, g.id));
      source.value = selectedGroup;
      source.onchange = () => { selectedGroup = source.value; commandIndex = 0; diagnosticOnly=false; drawOutput(); };
      outputPicker.replaceChildren(source);
      const live = value.state.run?.html_url;
      const menu = terminalHost.querySelector(".log-menu");
      menu.querySelector(".live-log")?.remove();
      if (remote && live) {
        const runner = link("Open GitHub run",live);
        runner.className = "live-log";
        menu.append(runner);
      }
    }
    const receipt = group && value.executions.find(r => r.id === group.id)?.document;
    const phase = receipt ? (receipt.label === "Original baseline" ? "baseline_running" : "testing") : value.state.stage;
    const ownsActivity = receipt ? receipt.journey_id === value.id : (remote || modelStage) && !group;
    const runId = receipt?.run.id || value.state.run?.id;
    const activity = ownsActivity ? runActivity(value, runId, phase) : [];
    const journal = activityText(activity, "Portsmith");
    const visibleStages = diagnosticOnly && group?.stages[commandIndex] ? [group.stages[commandIndex]] : group?.stages || [];
    const listKey = JSON.stringify([selectedGroup, diagnosticOnly, commandIndex, group?.stages.map(s => s.name)]);
    if (listKey !== commandSignature) {
      commandSignature = listKey;
      const records = group?.stages || [];
      commandList.element.hidden = !records.length;
      commandList.set([{key:-1,name:"Full log",glyph:"terminal"}, ...records.map((s,i) => ({
        key:i, name:s.name, detail:s.name + " · " + formatCommand(s.argv), glyph:"chevron",
      }))], diagnosticOnly ? commandIndex : -1, index => {
        diagnosticOnly = index !== -1;
        commandIndex = Math.max(0, index);
        drawOutput();
      });
    }
    const text = [!diagnosticOnly && (journal || (modelStage && !group ? value.state.message : "")), visibleStages.length && commandText(visibleStages), !diagnosticOnly && group?.note].filter(Boolean).join("\n\n");
    outputPicker.hidden = outputPicker.querySelector("select").options.length < 2;
    explain.hidden = !group?.stages.length && !(remote && value.events.length);
    explain.textContent = group?.stages.length ? "Explain output" : "Explain this stage";
    terminal.update(text, value.completed, group?.label || style, {
      live:(remote || modelStage) && !group, local:group?.local, run:receipt?.run?.id || (remote && !group && value.state.run?.id),
      stage:receipt?.label === "Original baseline" ? baselineLabel(receipt) : group?.imported ? group.label :
        group?.local ? "Local analysis" : receipt?.label || modelActivity || (remote ? "Runner activity" : "Command output"),
      commands:visibleStages.length, failed:visibleStages.filter(s => s.reason || s.exit_code !== 0).length
    });
    // Only a refresh supplies a previous snapshot. Source selection, search and
    // returning to a tab can render history without announcing it as new output.
    if (!previous || !text) return;
    const newReceipt = receipt && !previous.executions.some(record => record.id === group.id);
    const newAnalysis = group?.local && !previous.analyses?.some(item => item.record_id === group.id);
    const newImport = group?.imported && previous.imported_baseline?.record !== group.id;
    const newMessage = modelStage && !group && !journal && value.state.message !== previous.state.message;
    const samePendingRun = !previous.state.run && previous.state.stage === phase &&
      previous.state.candidate_revision === value.state.candidate_revision;
    const arrivals = activity.length && previous.events.at(-1)?.id !== value.events.at(-1)?.id
      ? addedActivity(activity, runActivity(previous, samePendingRun ? null : runId, phase)) : [];
    if (!newReceipt && !newAnalysis && !newImport && !newMessage && !arrivals.length) return;

    const failed = (newReceipt && !diagnosticOnly && receipt.passed === false) ||
      ((newReceipt || newAnalysis) && visibleStages.some(commandHasError)) ||
      (newImport && outputHasError(group.note)) || (newMessage && outputHasError(value.state.message)) ||
      arrivals.some(row => ["failed","failure","timed_out","startup_failure"].includes(row.conclusion) ||
        (row.source === LOCAL_SOURCE && outputHasError(row.message)));
    const tone = failed ? "error" : "normal";
    terminal.receive(tone);
    circuit.receive(tone);
  }
  function drawPatch(container) {
    const pieces = value.proposal?.hunks || [];
    if (!pieces.length) {
      container.replaceChildren(el("p", "This run has no proposed changes yet.", "shelf-empty"));
      return;
    }
    if (!pieces[hunkIndex]) hunkIndex = 0;
    const item = pieces[hunkIndex];
    const choicePath = actions.querySelector(".choice-context span");
    if (value.state.stage==="changes" && choicePath) choicePath.textContent = item.path;
    if (host.contains(buildBoard.board)) updateStageContext();
    const edits = shelfList("Changed files");
    edits.set(pieces.map((h, i) => ({key:i, name:h.path.split("/").at(-1) + " · " + h.old_line,
      detail:h.path + " · line " + h.old_line, glyph:"file"})), hunkIndex, index => {
      hunkIndex = index;
      drawPatch(container);
      revealFirstEdit();
      container.querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
    });
    const document = el("div",null,"shelf-patch");
    const top = el("div",null,"patch-source");
    top.append(el("strong", item.path));
    top.append(el("span","Original " + item.old_line + " → proposed " + item.new_line, "helper"));
    const {added, removed} = lineDelta(item);
    top.append(el("span","+"+added+"  −"+removed,"diff-count"));
    document.append(top,patchLines(item));
    container.replaceChildren(edits.element,document);
  }
  // A narrow comparison mounts both readers. Position the hunk when its lane first has a size.
  let pendingReveal;
  function revealFirstEdit() {
    pendingReveal?.disconnect();
    const lines = secondary.querySelector(".patch-lines");
    const edits = lines?.querySelectorAll('[data-change="add"],[data-change="remove"]');
    if (!edits?.length) return;
    const observer = new ResizeObserver(() => {
      if (!lines.clientHeight) return;
      observer.disconnect();
      const first = edits[0];
      const lineHeight = parseFloat(getComputedStyle(first).lineHeight);
      lines.scrollTop += first.getBoundingClientRect().top - lines.getBoundingClientRect().top - lineHeight;
      const shell = host.parentElement;
      if (host.closest(".split-workspace") || shell.scrollHeight <= shell.clientHeight) return;
      const bounds = shell.getBoundingClientRect();
      const edit = edits[Math.min(2, edits.length - 1)].getBoundingClientRect();
      const decisionOffset = host.getBoundingClientRect().top - bounds.top;
      if (edit.bottom > bounds.bottom && decisionOffset > 0) shell.scrollTop += decisionOffset;
    });
    pendingReveal = observer;
    observer.observe(lines);
  }
  async function showView(tab, preferredPath) {
    pendingReveal?.disconnect();
    const switching = currentView && currentView !== tab;
    if (switching) {
      const old=area.querySelector(readers[currentView]);
      if (old) positions.set(positionKey(currentView),[old.scrollLeft,old.scrollTop]);
    }
    currentView = tab;area.dataset.view=tab;
    for (const b of nav.querySelectorAll("button")) {
      b.setAttribute("aria-selected", String(b.dataset.view === tab));
      b.tabIndex = b.dataset.view === tab ? 0 : -1;
    }
    circuit.schedule();
    terminalHost.hidden = tab !== "Output";
    secondary.hidden = !["Files","Changes"].includes(tab);
    instrument.panel.hidden = tab !== "Checks";
    historyPane.hidden = tab !== "History";
    header.hidden = tab === "Output";
    const view = shelfViews[tab];
    panel.setAttribute("aria-labelledby", host.id + "-tab-" + tab);
    title.textContent = view[1];
    glyph.replaceChildren(icon(view[2]));
    shelfContext.textContent = tab === "Checks" ? envName(value.plan.original) + " → " + envName(value.root.document.target)
      : tab === "History" ? slot + " · " + projectName : projectName;
    expandChecks.hidden = tab !== "Checks";
    compareChecks.hidden = tab !== "Checks";
    (tab === "Output" ? terminalHost.querySelector(".terminal-toolbar") : tools).prepend(explain);
    explain.hidden = tab !== "Output" && !(tab === "Changes" && value.proposal?.record_id);
    if (tab === "History") drawHistory();
    updateShelfFooter();
    if (tab === "Changes") { explain.textContent = "Explain change"; drawPatch(secondary); }
    if (tab === "Output") drawOutput();
    if (tab === "Files") await files(preferredPath);
    if (switching && tab === currentView && matchMedia("(prefers-reduced-motion: no-preference)").matches) {
      area.querySelector(readers[tab])?.animate([{opacity:.72}, {opacity:1}], {duration:150, easing:"ease-out"});
    }
    const saved=positions.get(positionKey(tab));
    if (!saved && tab === "Changes") revealFirstEdit();
    if (saved && currentView===tab) area.querySelector(readers[tab])?.scrollTo(...saved);
  }
  function currentReview() {
    return value.state.stage === "changes" ? value.proposal?.record_id || value.decision_hash : null;
  }
  function chooseView(tab) {
    showSurface("evidence", true);
    userChoseView=true;
    // A reviewer can choose a different tab while the current proposal's hunks are loading.
    if (currentReview()) openedProposal = currentReview();
    showView(tab).catch(error=>notice(error.message,true));
  }
  function updateShelfFooter(path = sourceReader?.path) {
    const skipped = value.target_decision === "skip_tests" ? "Target checks skipped"
      : value.original_decision === "baseline_skip" ? "Original baseline skipped" : "";
    footer.update(pairs, currentView, skipped, path);
  }
  for (const [tab, [label,,symbol]] of Object.entries(shelfViews)) {
    const b = el("button",label);
    b.id = host.id + "-tab-" + tab;
    b.setAttribute("aria-controls", panel.id);
    b.type = "button";
    b.onclick = () => chooseView(tab);
    b.dataset.view = tab; b.prepend(icon(symbol));
    if (tab === "History") {
      nav.append(branchTag);
      b.className = "shelf-history-tab";
      b.title = label;
      b.setAttribute("aria-label", label);
    }
    b.setAttribute("role", "tab");
    b.setAttribute("aria-selected", "false");
    b.tabIndex = -1;
    b.onkeydown = (e) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      e.preventDefault();
      const buttons = [...nav.querySelectorAll("button")].filter(node => !node.hidden && node.getClientRects().length);
      let i = buttons.indexOf(b);
      i =
        e.key === "Home"
          ? 0
          : e.key === "End"
            ? buttons.length - 1
            : (i + (e.key === "ArrowRight" ? 1 : -1) + buttons.length) %
              buttons.length;
      buttons[i].click();
      buttons[i].focus();
    };
    nav.append(b);
  }
  const historyButton = nav.querySelector('[data-view="History"]');
  // Keep reading positions in this tab and restore only the same decision on reload or Back.
  const readers = {Files: ".source-lines", Changes: ".patch-lines", Output: ".terminal-output", Checks: ".check-scroll", History: ".history-records"};
  const positions = new Map();
  const positionKey = tab => [tab,value.candidate_revision,tab==="Files" ? sourceReader?.path :
    tab==="Changes" ? value.proposal?.record_id + "/" + hunkIndex : tab==="Output" ? selectedGroup : ""].join("|");
  const readingKey = "mc-journey-reading:" + id;
  let savedReading;
  try {
    const navigation = performance.getEntriesByType("navigation")[0]?.type;
    if (params.get("resume") === "1" || ["reload", "back_forward"].includes(navigation)) savedReading = JSON.parse(sessionStorage.getItem(readingKey));
  } catch { /* Storage may be unavailable in a private browser. */ }
  function rememberReading() {
    if (!value || host.parentElement.hidden || !currentView) return;
    const reader = area.querySelector(readers[currentView]);
    const reading = {
      decision: value.decision_hash, view: currentView, manual: userChoseView, step: inspectionStep, path: sourceReader?.path,
      surface: surfaceChosen ? host.parentElement.dataset.surface : null,
      hunk: hunkIndex, group: selectedGroup, command: commandIndex, filtered: diagnosticOnly, historyStep: selectedHistoryStep,
      top: reader?.scrollTop || 0, left: reader?.scrollLeft || 0, decisionTop: decision.scrollTop,
      runTop: host.parentElement.scrollTop,
    };
    try { sessionStorage.setItem(readingKey, JSON.stringify(reading)); } catch { /* Browsing remains available. */ }
  }
  async function restoreReading(saved) {
    if (saved.decision !== value.decision_hash || !Object.hasOwn(readers, saved.view)) return;
    const step = stages.find(s => s.seen && !s.current && s.label === saved.step);
    if (step) inspectStep(saved.step, false);
    hunkIndex = saved.hunk;
    updateStageContext();
    selectedGroup = saved.group;
    commandIndex = saved.command;
    diagnosticOnly = saved.filtered === true;
    if (stages.some(s => s.label === saved.historyStep)) selectedHistoryStep = saved.historyStep;
    userChoseView = saved.manual === true;
    if (userChoseView && currentReview()) openedProposal = currentReview();
    if (!userChoseView && value.state.stage === "changes" && value.proposal?.hunks?.length && !inspectionStep) {
      drawPatch(secondary);
      return;
    }
    if (saved.view === "Changes") positions.set(positionKey("Changes"), [saved.left, saved.top]);
    await showView(saved.view, saved.path);
    if (["stage","evidence"].includes(saved.surface)) showSurface(saved.surface, true);
    const reader = area.querySelector(readers[saved.view]);
    if (reader) reader.scrollTo(saved.left, saved.top);
    decision.scrollTop = saved.decisionTop;
    if (Number.isFinite(saved.runTop)) host.parentElement.scrollTop = saved.runTop;
  }
  window.addEventListener("pagehide", rememberReading);
  const syncError = el("div",null,"workbench-sync-error");
  const syncMessage = el("span");
  syncMessage.setAttribute("role","status");
  syncError.append(syncMessage,button("Refresh status", () => refresh(),"secondary"));
  if (!syncError.hidden) syncError.hidden = true;
  bar.append(syncError);
  let refreshFailures = 0, nextPoll = 0, refreshing = false, openedProposal = null;
  let lastAsked = 0;
  let stateMark = null;
  function tickPhaseClock() {
    const timing = decision.querySelector(".phase-timing");
    if (!timing) return;
    const seconds = Math.max(0,Math.floor((Date.now()-Date.parse(timing.dataset.started))/1000));
    timing.textContent = Math.floor(seconds/60)+"m "+seconds%60+"s elapsed · Last update "
      +new Date(timing.dataset.updated).toLocaleTimeString();
  }
  async function refresh(snapshot) {
    if (stopped || refreshing || (host.parentElement.hidden && !value?.active)) return;
    refreshing = true;
    lastAsked = Date.now();
    try {
      let next = snapshot;
      if (next) stateMark = null;
      else {
        const got = await api.getIfChanged("/api/journey?id=" + id, value ? stateMark : null);
        if (stopped) return;
        if (got.unchanged) {
          // Nothing is different, so nothing is redrawn. Clocks only run while work is in
          // progress; rewriting them for an idle run would make the browser lay the page out
          // again for no visible change.
          if (!isQuiet()) {
            usage.update(value.run_metrics,value.selected_provider);
            tickPhaseClock();
          }
          refreshFailures = 0;
          nextPoll = 0;
          if (!syncError.hidden) syncError.hidden = true;
          return;
        }
        next = got.value; stateMark = got.mark;
      }
      const previous = value;
      value = next;
      usage.update(value.run_metrics,value.selected_provider);
      const capture=value.imported_baseline?.record;
      if (capture!==captureRecord) {
        captureDocument=capture ? await api.get("/api/baseline-file?id="+id) : null;
        if (stopped) return;
        captureRecord=capture;
      }
      pairs = checkPairs(value);
      instrument.update(pairs,value.original_decision==="baseline_skip",value.completed && value.target_decision==="skip_tests" && !targetRuns(value.executions,value.candidate_revision).length,envName(value.plan.original),envName(value.root.document.target));
      name.title = (value.attempts || []).map(a=>"Attempt "+a.number+" · Requested "+a.requested_model+" · Reported "+(a.reported_model || "unconfirmed")).join("\n");
      name.textContent =
        providerName((value.selected_provider || value.root.document.provider)) +
        (value.attempts?.length ? " · " + (value.provider_model || "Model unconfirmed") : value.selected_model ? " · " + value.selected_model : "");
      provider.dataset.provider=value.selected_provider || value.root.document.provider;
      // The tab bar names the model only; the effort level is on the run panel, under the model.
      branchTag.textContent=value.selected_model || providerName(provider.dataset.provider);
      branchTag.title=[branchTag.textContent,value.selected_effort && value.selected_effort+" effort"].filter(Boolean).join(" · ");
      if (laneMark.dataset.provider !== provider.dataset.provider) {
        laneMark.dataset.provider = provider.dataset.provider;
        laneMark.replaceChildren(providerMark(provider.dataset.provider));
      }
      const reported = value.provider_model;
      laneModel.textContent = reported || value.selected_model || "Model pending";
      laneModel.title = reported ? "Reported model" : value.selected_model ? "Requested model" : "Awaiting model selection";
      laneProvider.textContent = [providerName(provider.dataset.provider),
        !reported && value.selected_model && "requested",
        value.selected_effort && value.selected_effort+" effort"].filter(Boolean).join(" · ");
      clockButton.disabled = !value.run_metrics;
      const reading = usageReadings(value.run_metrics);
      clockLabel.textContent = reading.work != null ? "Work time" : value.run_metrics?.ended_at ? "Total time" : "Elapsed";
      clockReading.textContent = reading.work ?? reading.time;
      clockButton.title = reading.work != null ? "Work and runner queue time. Open usage for total elapsed time." : "Open run usage";
      clockButton.setAttribute("aria-description",clockButton.title);
      if (!control.children.length) {
        control.append(
          button("Pause", () => controlWork("pause")),
          button("Cancel", () => controlWork("cancel")),
        );
      }
      control.hidden = !canInterrupt(value);
      const hasChanges = Boolean(value.proposal?.hunks?.length);
      host.setAttribute("aria-label",providerName((value.selected_provider || value.root.document.provider))+" workbench");
      const projected = progressFor(value);
      if (value.completed) {
        const final = projected.findLast(step => step.seen && ["Build","Verify"].includes(step.label));
        if (final) final.current = true;
      }
      stages = projected;
      const signature=JSON.stringify(projected);
      if(progressSignature!==signature) {
        const focused = progress.contains(document.activeElement) ? document.activeElement.textContent : "";
        progressSignature=signature;
        if (inspectionStep && !projected.some(item=>item.label===inspectionStep && item.seen && !item.current)) {
          inspectionStep="";lastDecision="";
        }
        progress.replaceChildren(...projected.map(item=>{
          const li=el("li",null,item.current?"current":item.seen?"done":"");
          li.dataset.status=item.status;li.title=item.label+" · "+item.status;
          if(item.current) li.setAttribute("aria-current","step");
          const b = el("button", item.label, "step-link");
          b.type = "button";
          b.dataset.step = item.label;
          b.onclick = () => { selectHistoryStep(item.label); records.scrollTop = 0; };
          b.setAttribute("aria-label",item.label+", "+item.status);
          li.append(b);
          const marker = el("span",null,"stage-marker");
          marker.setAttribute("aria-hidden","true");
          if (item.status === "Completed") marker.append(icon("check"));
          li.firstElementChild.prepend(marker);
          li.append(el("small",item.status,"step-state"));return li;
        }));
        if (focused) [...progress.querySelectorAll("button")].find(b=>b.textContent===focused)?.focus({preventScroll:true});
      }
      updateStageContext();
      const stageKey = [value.state.stage,value.proposal?.record_id,value.executions.at(-1)?.id].join("/");
      const review = hasChanges ? currentReview() : null;
      const firstHunkAvailable = review && review !== openedProposal;
      if (stageKey !== lastStage || firstHunkAvailable) {
        lastStage = stageKey;
        if (firstHunkAvailable) {
          openedProposal = review;
          inspectionStep = "";
          hunkIndex = 0;
          positions.delete(positionKey("Changes"));
          userChoseView = false;
        }
        lastOutput = "";
        if (!inspectionStep && !userChoseView && value.state.stage==="changes" && hasChanges) await showView("Changes");
        else if (!currentView && value.state.stage==="baseline" && !value.executions.length) {
          try {
            await showView("Files");
          } catch (error) {
            notice(error.message,true);
            await showView("Output");
          }
        } else if (!currentView || 
          (!inspectionStep && !userChoseView && ["analyzing","proposing","baseline_running","testing","packaging","complete"].includes(value.state.stage)))
          await showView("Output");
      }
      if (stopped) return;
      const renderKey = [value.decision_hash, value.proposal?.record_id, value.comparison_baseline, value.active, value.correction_available, value.attempts_remaining, value.state.run?.status, value.file_comparison?.record,value.original_recheck?.result_id,value.original_recheck?.submitted].join("/");
      if (!inspectionStep && renderKey !== lastDecision) {
        renderDecision();
        lastDecision = renderKey;
      }
      tickPhaseClock();
      updateShelfFooter();
      if (currentView === "History") drawHistory();
      if (currentView === "Output") drawOutput(previous);
      onUpdate(value,pairs);
      if (
        !currentView ||
        (currentView === "Files" && sourceRevision !== value.candidate_revision)
      )
        await showView("Files");
      if (savedReading) {
        const saved = savedReading;
        savedReading = null;
        await restoreReading(saved);
      }
      refreshFailures = 0;
      nextPoll = 0;
      if (!syncError.hidden) syncError.hidden = true;
    } catch (e) {
      refreshFailures++;
      nextPoll = Date.now() + Math.min(30000, 2200 * 2 ** Math.min(refreshFailures, 4));
      if (syncError.hidden) syncError.hidden = false;
      const message = slot + " · " + e.message;
      if (syncMessage.textContent !== message) syncMessage.textContent = message;
    } finally { refreshing = false; }
  }
  // How often to ask the server for this run. Each answer is about half a megabyte and costs
  // the server real work, so the page only keeps up closely (every 2.2 s) while something is
  // running. A run that is waiting for a decision, or finished, cannot change by itself: it is
  // asked about every 8.8 s, enough to notice a change made in another window. A hidden tab
  // does not ask at all and catches up the moment it is shown again.
  const QUIET_STAGES = new Set(["baseline","changes","tests","complete","attention","paused","canceled"]);
  const QUIET_GAP = 8800;
  // "Quiet" means nothing is being worked on here or on a remote runner: the run is waiting for
  // a decision, stopped, or finished.
  const isQuiet = () => !!value && !value.active && (value.completed || QUIET_STAGES.has(value.state?.stage));
  const due = () => {
    if (document.hidden) return false;
    const now = Date.now();
    if (now < nextPoll) return false;
    return !isQuiet() || now - lastAsked >= QUIET_GAP;
  };
  const wake = () => { lastAsked = 0; if (!document.hidden && Date.now() >= nextPoll) refresh(); };
  document.addEventListener("visibilitychange", wake);
  const nudge = () => { lastAsked = 0; };            // look on the next tick, not twice at once
  addEventListener("portsmith:run-changed", nudge);
  const timer = setInterval(() => { if (due()) refresh(); }, 2200);
  queueMicrotask(()=>refresh(initialValue));
  return {
    refresh, rememberReading, usage,
    setSplit(enabled) {
      if (splitView === enabled) return;
      splitView = enabled;
      buildBoard.board.toggleAttribute("data-split",enabled);
      recordedPanel?.setSplit(enabled);
      if (value && host.contains(buildBoard.board)) buildBoard.update(value,boardEnvironment(),hunkIndex);
    },
    openReview() {
      inspectionStep = "";
      hunkIndex = 0;
      renderDecision();
      positions.delete(positionKey("Changes"));
      chooseView("Changes");
      nav.querySelector('[data-view="Changes"]').focus({preventScroll:true});
    },
    destroy() {
      window.removeEventListener("pagehide", rememberReading);
      clearRecordedPanel();
      stopped = true;
      pendingReveal?.disconnect();
      clearInterval(timer);
      document.removeEventListener("visibilitychange", wake);
      removeEventListener("portsmith:run-changed", nudge);
      terminal.destroy();
      circuit.destroy();
      reduceRailMotion.removeEventListener("change",settleRail);
      cancelRailMotion();pendingRail=null;
      actionSize.disconnect(); area.remove(); usage.section.remove(); identity.remove(); surfaces.remove(); actions.remove();
      host.replaceChildren();
    },
  };
}
async function main() {
  if (!identifier) throw Error("Open a saved guided workflow from Projects.");
  mountRamScanner(document.querySelector("#project-ram"));
  profiles = (await api.get("/api/state")).execution_platforms;
  const initial = await api.get("/api/journey?id=" + identifier);
  const view = await api.get("/api/project?id=" + initial.project_id);
  if (params.has("resume")) {
    const url = new URL(location.href);
    url.searchParams.delete("resume");
    history.replaceState(history.state, "", url);
  }
  rememberProject(initial.project_id, view.project.name);
  const projectName = document.querySelector("#journey-name");
  projectName.textContent = view.project.name;
  projectName.title = view.project.name;
  const presented = new Map();
  const observations = new WeakMap();
  const updateRetention=await retentionActions(document.querySelector("#retention-actions"),initial.project_id);
  const comparison = document.querySelector("#compare-journeys");
  const layout = document.querySelector("#journey-layout");
  const secondary = document.querySelector("#claude-shell");
  const parent = initial.root.document.comparison_parent;
  let retained, primaryView, comparing=false, configuring=false;
  const overviewNode = document.querySelector("#comparison-overview");
  const comparisonControls = document.querySelector("#comparison-controls");
  const overview = createComparisonOverview(overviewNode,layout,{
    toolbar:comparisonControls, notes:document.getElementById("comparison-notes"), profiles, envName,
    openUsage:(index,opener)=>(index ? comparisonView : primaryView)?.usage.open(opener),
    openChecks:opener=>{const runs=comparisonRuns(); if (runs) openCheckReport(opener,runs,envName);},
    openReview:index=>(index ? comparisonView : primaryView)?.openReview(),
    onPaneChange:pane=>{
      syncSplit();
      const url=new URL(location.href);
      if (pane === "overview") url.searchParams.delete("pane");
      else url.searchParams.set("pane",pane);
      history.replaceState(history.state,"",url);
    },
  });
  const primaryPicker = document.querySelector("#select-primary-model");
  function markControl(control,provider) {
    if (control.dataset.mark === provider) return;
    control.dataset.mark = provider;
    control.querySelector(".provider-mark")?.remove();
    if (provider) control.prepend(providerMark(provider));
  }
  primaryPicker.onclick=()=>{
    const current=presented.get("codex") || initial;
    pickPrimaryModel(primaryPicker,current,async choice=>{
      const updated=await api.action("journey-select-model",{identifier,decision_hash:current.decision_hash,...choice});
      update(updated,"codex");
    });
  };
  function comparisonRuns() {
    const peer = presented.get("claude") || retained;
    return comparing && peer ? [presented.get("codex") || initial, peer] : null;
  }
  function syncSplit() {
    const enabled = layout.classList.contains("journey-layout-compare") && layout.dataset.activeRun === "split";
    layout.closest("main").classList.toggle("split-workspace", enabled);
    layout.toggleAttribute("data-reader-layout", !layout.classList.contains("journey-layout-compare") || layout.dataset.activeRun !== "overview");
    primaryView?.setSplit(enabled);
    comparisonView?.setSplit(enabled);
    document.getElementById("comparison-notes").hidden = !enabled;
  }
  function syncLayout() {
    const runs = comparisonRuns();
    const split = Boolean(runs);
    layout.classList.toggle("journey-layout-compare",split);
    secondary.hidden = !split;
    overviewNode.hidden = !split;
    comparisonControls.hidden = !split;
    if (split) {
      if (!comparisonView)
        comparisonView = createWorkbench(document.querySelector("#claude-workbench"),retained.id,(v,pairs)=>update(v,"claude",pairs),comparisonRuns,view.project.name,retained);
      overview.update(runs,runs.map(run=>observations.get(run)));
    }
    syncSplit();
  }
  const primaryId=parent || identifier;
  function siblingList() {
    return api.get("/api/journeys?"+new URLSearchParams({project:initial.project_id}))
      .then(runs=>runs.filter(run=>run.root.document.comparison_parent===primaryId));
  }
  function disableComparison() {
    comparisonView?.rememberReading();
    comparing=false;comparison.checked=false;
    const url=new URL(location.href);
    for (const key of ["compare","peer","pane"]) url.searchParams.delete(key);
    history.replaceState(history.state,"",url);
    syncLayout();
  }
  function activate(peer,pane) {
    if (peer.root.document.comparison_parent!==primaryId) throw Error("This comparison belongs to another run.");
    if (parent) {
      const url=new URL(location.href);
      url.searchParams.set("journey",parent);url.searchParams.set("compare","1");
      url.searchParams.set("peer",peer.id);url.searchParams.set("pane",pane);
      location.assign(url);return;
    }
    if (retained?.id!==peer.id) {
      comparisonView?.destroy();comparisonView=null;presented.delete("claude");
    }
    retained=peer;presented.set("claude",peer);comparing=true;comparison.checked=true;
    const url=new URL(location.href);
    url.searchParams.set("compare","1");url.searchParams.set("peer",peer.id);
    history.replaceState(history.state,"",url);
    syncLayout();overview.selectPane(pane);
  }
  async function configure(preferredPeer) {
    if (configuring) return;
    configuring=true;
    try {
      const peer=await setupComparison(comparison,{
        projectName:view.project.name,preferredPeer,
        loadChoices:async()=>{
          const [primary,peers,settings]=await Promise.all([
            parent ? api.get("/api/journey?id="+parent) : presented.get("codex") || initial,
            siblingList(),
            api.get("/api/settings").catch(()=>null),
          ]);
          const alternate=primary.selected_provider==="claude" ? "codex" : "claude";
          const provider=settings?.selections[alternate]?.selected===false && settings.selections[primary.selected_provider]?.selected
            ? primary.selected_provider : alternate;
          return {primary,peers,provider};
        },
        createPeer:choice=>api.action("journey-comparison",{identifier:primaryId,...choice}),
      });
      if (peer) activate(peer,"split");
      else disableComparison();
    } catch(error) {
      disableComparison();notice(error.message,true);
    } finally {configuring=false;}
  }
  function update(v, branch, pairs) {
    if (pairs) observations.set(v,pairs);
    presented.set(branch,v);
    if(branch==="codex") markControl(primaryPicker,v.selected_provider);
    if(branch==="codex") primaryPicker.hidden=Boolean(v.attempts?.length || v.active || (v.state.stage!=="baseline" && v.state.resume_stage!=="provider_selection"));
    if (branch==="codex")
      renderPlatformRoute(document.querySelector("#journey-environments"),envName(v.plan.original),envName(v.root.document.target));
    updateRetention(presented.values());
    syncLayout();
  }
  comparison.checked=false;
  syncLayout();
  primaryView=createWorkbench(document.querySelector("#codex-workbench"),identifier,(v,pairs)=>update(v,"codex",pairs),comparisonRuns,view.project.name,initial);
  comparison.setAttribute("aria-haspopup","dialog");
  comparison.closest("label").title="Set up or close model comparison";
  comparison.onchange=()=>{
    if (comparison.checked) configure(retained?.id || (parent ? identifier : undefined));
    else disableComparison();
  };
  // Saved links restore their selected pane. Fresh setups always open the two runs together.
  if (params.get("compare")==="1") {
    const requested=params.get("peer") || (parent ? identifier : null);
    let match;
    try {
      if (requested) {
        const record=requested===identifier ? initial : await api.get("/api/journey?id="+encodeURIComponent(requested));
        if (record.root.document.comparison_parent===primaryId) match=record;
      } else {
        const peers=await siblingList();
        if (peers.length===1) match=peers[0];
      }
    } catch { /* The picker offers another saved run and can retry discovery. */ }
    if (match) activate(match,params.get("pane") || "overview");
    else {
      comparison.checked=true;comparison.disabled=false;
      await configure(requested);
    }
  }
  comparison.disabled=false;
}
main().catch(error => {
  // The run could not be opened at all: an old link, a cleared project, or the app not answering.
  // This used to leave the page saying "Opening your project…" for ever above an empty panel,
  // with the reason only in a small message. The page itself now says what happened and where
  // to go next.
  const main = document.getElementById("main-content"), title = document.getElementById("journey-name");
  if (!main) {
    notice(error.message,true);
    return;
  }
  if (title) title.textContent = "Could not open this run";
  document.title = "Could not open this run · Portsmith";
  document.getElementById("journey-layout")?.setAttribute("hidden","");
  const panel = el("section",null,"open-failure");
  panel.setAttribute("role","alert");
  const projects = link("Open Projects","/projects.html#drafts"), fresh = link("Start a new check","/");
  projects.className = "primary"; fresh.className = "secondary";
  const actions = el("div",null,"open-failure-actions");
  actions.append(projects,fresh,button("Try again",() => location.reload(),"quiet"));
  panel.append(el("h2","This run could not be opened"),el("p",error.message),actions);
  main.append(panel);
});
