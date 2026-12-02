/* Mounts the Workbench evidence shelf, terminal, and reading position. */
import * as api from "../shared/api-client.js";
import { button, el, link, notice } from "../shared/ui.js";
import { icon } from "../shared/icons.js";
import { lineDelta } from "./patch-readout.js";
import { activityText, addedActivity, LOCAL_SOURCE, runActivity } from "./run-activity.js";
import { createSourceReader } from "./source-reader.js";
import { shelfList, shelfViews } from "./evidence-shelf.js";
import { commandHasError, outputHasError } from "./terminal.js";
import { formatCommand, localDiagnostic, outputGroups, patchLines, targetRuns, testsForRevision } from "./workbench-view.js";
import { openExplainer } from "../shared/explainer.js";

export function createJourneyEvidence(journeyContext) {
  function updateFileContext(path) {
    if (journeyContext.currentView !== "Files") return;
    updateShelfFooter(path);
    const end = path?.lastIndexOf("/") ?? -1;
    journeyContext.shelfContext.textContent = end < 0 ? journeyContext.projectName : path.slice(0,end).replaceAll("/", " / ");
  }
  async function files(preferredPath) {
    const revision = journeyContext.value.candidate_revision;
    const request = ++journeyContext.fileRequest;
    if (journeyContext.sourceRevision !== revision || !journeyContext.sourceReader) {
      journeyContext.sourceReader = null;
      journeyContext.sourceRevision = revision;
      const status = el("div", null, "source-load-state");
      const message = el("p", "Opening project files…");
      message.setAttribute("role", "status");
      status.append(message);
      journeyContext.secondary.replaceChildren(status);
      const current = () => request === journeyContext.fileRequest && journeyContext.value.candidate_revision === revision && journeyContext.currentView === "Files";
      let manifest;
      try {
        manifest = await api.get("/api/project?" + new URLSearchParams({id: journeyContext.value.project_id, revision}));
      } catch {
        if (current()) {
          message.textContent = "Couldn’t load the file list.";
          status.append(button("Try again", () => files(preferredPath), "secondary"));
        }
        return;
      }
      if (!current()) return;
      journeyContext.sourceReader = createSourceReader({
        paths: manifest.manifest.files.map(file => file.path),
        project: journeyContext.value.project_id, revision, paneId: journeyContext.host.id,
        journey: journeyContext.id, onPath: updateFileContext,
      });
    }
    if (journeyContext.secondary.firstChild !== journeyContext.sourceReader.element) journeyContext.secondary.replaceChildren(journeyContext.sourceReader.element);
    await journeyContext.sourceReader.open(preferredPath);
    updateFileContext(journeyContext.sourceReader?.path);
  }
  const commandList = shelfList("Commands");
  journeyContext.terminalHost.querySelector(".terminal-pane").append(commandList.element);
  let commandSignature = "";
  let hunkIndex = 0, selectedGroup = "", commandIndex = 0, lastOutput = "", lastStage = "";
  function explainCheck(opener,index,snapshot) {
    return ask(opener,false,{index,snapshot});
  }
  async function ask(opener, hunk = false, check = null) {
    const snapshot = check?.snapshot || journeyContext.value;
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
    await openExplainer([{provider, client:api, reload:journeyContext.refresh,
      getModel:() => ({project, rationale:hunk ? journeyContext.humanExplanation(snapshot.proposal.response.explanation) : null,
        selectedLabel, memory, tested:testsForRevision(snapshot.executions,revision),
        presentation:{summary:{name:project.project.name},next_message:snapshot.state.message}})}],
      {provider, journey_id:journeyContext.id, selection, selectedLabel, commands:command ? group.stages.map(stage => ({
        name:stage.name, argv:formatCommand(stage.argv), exit:stage.exit_code, stdout:stage.stdout, stderr:stage.stderr,
      })) : []}, opener);
  }
  let remoteKey = null, diagnosticOnly = false;
  async function openDiagnostic(issue) {
    journeyContext.showSurface("evidence", true);
    journeyContext.userChoseView=true;selectedGroup=issue.record;commandIndex=issue.index;diagnosticOnly=true;
    await showView("Output");
    const log=journeyContext.terminalHost.querySelector(".terminal-output");
    log.focus({preventScroll:true});log.scrollTo(0,0);log.scrollIntoView({block:"nearest"});
  }
  function drawOutput(previous) {
    const remote = ["baseline_running","testing"].includes(journeyContext.value.state.stage);
    const groups = outputGroups(journeyContext.value,journeyContext.captureDocument);
    const modelStage = ["analyzing","proposing","inspecting_candidate"].includes(journeyContext.value.state.stage);
    const model = journeyContext.value.provider_model || journeyContext.value.selected_model || journeyContext.providerName(journeyContext.value.selected_provider);
    const modelActivity = modelStage ? model + " · " + (journeyContext.value.state.stage === "proposing" ? "Preparing a repair" :
      journeyContext.value.state.stage === "analyzing" ? "Analyzing source" : "Inspecting the candidate") : "";
    const relatedRuns = journeyContext.compareRuns();
    const baselineLabel = receipt => {
      const shared = relatedRuns?.every(run => run.executions?.some(item => item.document.label === "Original baseline" &&
        item.document.run?.id === receipt.run?.id)) || (receipt.journey_id && receipt.journey_id !== journeyContext.value.id);
      return (shared ? "Shared original baseline · " : "Original baseline · ") + journeyContext.envName(journeyContext.value.plan.original);
    };
    const targetSkipped=journeyContext.value.completed && journeyContext.value.target_decision==="skip_tests" && !targetRuns(journeyContext.value.executions,journeyContext.value.candidate_revision).length;
    if(targetSkipped) groups.push({id:"target-skipped",label:"Target tests · Skipped",stages:[],note:"Target tests skipped. No target commands ran."});
    for (const group of groups) {
      const receipt = journeyContext.value.executions.find(record => record.id === group.id)?.document;
      if (receipt?.label === "Original baseline")
        group.label = baselineLabel(receipt) + " · run " + receipt.run.id;
      else if (group.imported && relatedRuns?.every(run => run.imported_baseline?.sha256 && run.imported_baseline.sha256 === journeyContext.value.imported_baseline?.sha256))
        group.label = "Shared original baseline · " + journeyContext.envName(journeyContext.value.plan.original) + " · imported";
    }
    const incoming = modelActivity || (remote ? [journeyContext.value.state.stage,journeyContext.value.state.run?.id || "pending"].join("/") : "");
    if (incoming !== remoteKey) {
      if (incoming || remoteKey) {selectedGroup=incoming ? "" : groups.at(-1)?.id || "";commandIndex=0;}
      remoteKey=incoming;
    }
    if (!groups.some(g => g.id === selectedGroup) && !remote && !modelStage) {
      const diagnostic = journeyContext.value.state.resume_stage === "provider_selection" && localDiagnostic(journeyContext.value);
      selectedGroup = diagnostic?.record || groups.at(-1)?.id || "";
      commandIndex = diagnostic?.index || 0;
    }
    const group = groups.find(g => g.id === selectedGroup);
    const style = group?.local ? "Local analysis" : group ? "Recorded output" :
      remote ? "Live activity" : "Waiting for output";
    const key = JSON.stringify([groups.map(g => [g.id,g.label]), selectedGroup, commandIndex, incoming, journeyContext.value.state.run?.id]);
    if (lastOutput !== key) {
      lastOutput = key;
      const source = el("select");
      source.setAttribute("aria-label","Output source");
      if (remote || modelStage || !groups.length) source.append(new Option(modelActivity || (remote ? "Current run · live activity" : "Waiting for output"), ""));
      for (const g of groups) source.append(new Option(g.label, g.id));
      source.value = selectedGroup;
      source.onchange = () => { selectedGroup = source.value; commandIndex = 0; diagnosticOnly=false; drawOutput(); };
      journeyContext.outputPicker.replaceChildren(source);
      const live = journeyContext.value.state.run?.html_url;
      const menu = journeyContext.terminalHost.querySelector(".log-menu");
      menu.querySelector(".live-log")?.remove();
      if (remote && live) {
        const runner = link("Open GitHub run",live);
        runner.className = "live-log";
        menu.append(runner);
      }
    }
    const receipt = group && journeyContext.value.executions.find(r => r.id === group.id)?.document;
    const phase = receipt ? (receipt.label === "Original baseline" ? "baseline_running" : "testing") : journeyContext.value.state.stage;
    const ownsActivity = receipt ? receipt.journey_id === journeyContext.value.id : (remote || modelStage) && !group;
    const runId = receipt?.run.id || journeyContext.value.state.run?.id;
    const activity = ownsActivity ? runActivity(journeyContext.value, runId, phase) : [];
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
    const text = [!diagnosticOnly && (journal || (modelStage && !group ? journeyContext.value.state.message : "")), visibleStages.length && journeyContext.commandText(visibleStages), !diagnosticOnly && group?.note].filter(Boolean).join("\n\n");
    journeyContext.outputPicker.hidden = journeyContext.outputPicker.querySelector("select").options.length < 2;
    journeyContext.explain.hidden = !group?.stages.length && !(remote && journeyContext.value.events.length);
    journeyContext.explain.textContent = group?.stages.length ? "Explain output" : "Explain this stage";
    journeyContext.terminal.update(text, journeyContext.value.completed, group?.label || style, {
      live:(remote || modelStage) && !group, local:group?.local, opensAt:(!diagnosticOnly && group?.opensAt) || "", run:receipt?.run?.id || (remote && !group && journeyContext.value.state.run?.id),
      stage:receipt?.label === "Original baseline" ? baselineLabel(receipt) : group?.imported ? group.label :
        group?.local ? "Local analysis" : receipt?.label || modelActivity || (remote ? "Runner activity" : "Command output"),
      commands:visibleStages.length, failed:visibleStages.filter(s => !group?.unread?.has(s) && (s.reason || s.exit_code !== 0)).length
    });
    // Only a refresh supplies a previous snapshot. Source selection, search and
    // returning to a tab can render history without announcing it as new output.
    if (!previous || !text) return;
    const newReceipt = receipt && !previous.executions.some(record => record.id === group.id);
    const newAnalysis = group?.local && !previous.analyses?.some(item => item.record_id === group.id);
    const newImport = group?.imported && previous.imported_baseline?.record !== group.id;
    const newMessage = modelStage && !group && !journal && journeyContext.value.state.message !== previous.state.message;
    const samePendingRun = !previous.state.run && previous.state.stage === phase &&
      previous.state.candidate_revision === journeyContext.value.state.candidate_revision;
    const arrivals = activity.length && previous.events.at(-1)?.id !== journeyContext.value.events.at(-1)?.id
      ? addedActivity(activity, runActivity(previous, samePendingRun ? null : runId, phase)) : [];
    if (!newReceipt && !newAnalysis && !newImport && !newMessage && !arrivals.length) return;

    const failed = (newReceipt && !diagnosticOnly && receipt.passed === false) ||
      ((newReceipt || newAnalysis) && visibleStages.some(s => !group?.unread?.has(s) && commandHasError(s))) ||
      (newImport && outputHasError(group.note)) || (newMessage && outputHasError(journeyContext.value.state.message)) ||
      arrivals.some(row => ["failed","failure","timed_out","startup_failure"].includes(row.conclusion) ||
        (row.source === LOCAL_SOURCE && outputHasError(row.message)));
    const tone = failed ? "error" : "normal";
    journeyContext.terminal.receive(tone);
    journeyContext.circuit.receive(tone);
  }
  function drawPatch(container) {
    const pieces = journeyContext.value.proposal?.hunks || [];
    if (!pieces.length) {
      container.replaceChildren(el("p", "This run has no proposed changes yet.", "shelf-empty"));
      return;
    }
    if (!pieces[hunkIndex]) hunkIndex = 0;
    const item = pieces[hunkIndex];
    const choicePath = journeyContext.actions.querySelector(".choice-context span");
    if (journeyContext.value.state.stage==="changes" && choicePath) choicePath.textContent = item.path;
    if (journeyContext.host.contains(journeyContext.buildBoard.board)) journeyContext.updateStageContext();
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
    const lines = journeyContext.secondary.querySelector(".patch-lines");
    const edits = lines?.querySelectorAll('[data-change="add"],[data-change="remove"]');
    if (!edits?.length) return;
    const observer = new ResizeObserver(() => {
      if (!lines.clientHeight) return;
      observer.disconnect();
      const first = edits[0];
      const lineHeight = parseFloat(getComputedStyle(first).lineHeight);
      lines.scrollTop += first.getBoundingClientRect().top - lines.getBoundingClientRect().top - lineHeight;
      const shell = journeyContext.host.parentElement;
      if (journeyContext.host.closest(".split-workspace") || shell.scrollHeight <= shell.clientHeight) return;
      const bounds = shell.getBoundingClientRect();
      const edit = edits[Math.min(2, edits.length - 1)].getBoundingClientRect();
      const decisionOffset = journeyContext.host.getBoundingClientRect().top - bounds.top;
      if (edit.bottom > bounds.bottom && decisionOffset > 0) shell.scrollTop += decisionOffset;
    });
    pendingReveal = observer;
    observer.observe(lines);
  }
  async function showView(tab, preferredPath) {
    pendingReveal?.disconnect();
    const switching = journeyContext.currentView && journeyContext.currentView !== tab;
    if (switching) {
      const old=journeyContext.area.querySelector(readers[journeyContext.currentView]);
      if (old) positions.set(positionKey(journeyContext.currentView),[old.scrollLeft,old.scrollTop]);
    }
    journeyContext.currentView = tab;journeyContext.area.dataset.view=tab;
    for (const b of journeyContext.nav.querySelectorAll("button")) {
      b.setAttribute("aria-selected", String(b.dataset.view === tab));
      b.tabIndex = b.dataset.view === tab ? 0 : -1;
    }
    journeyContext.circuit.schedule();
    journeyContext.terminalHost.hidden = tab !== "Output";
    journeyContext.secondary.hidden = !["Files","Changes"].includes(tab);
    journeyContext.instrument.panel.hidden = tab !== "Checks";
    journeyContext.historyPane.hidden = tab !== "History";
    journeyContext.header.hidden = tab === "Output";
    const view = shelfViews[tab];
    journeyContext.panel.setAttribute("aria-labelledby", journeyContext.host.id + "-tab-" + tab);
    journeyContext.title.textContent = view[1];
    journeyContext.glyph.replaceChildren(icon(view[2]));
    journeyContext.shelfContext.textContent = tab === "Checks" ? journeyContext.envName(journeyContext.value.plan.original) + " → " + journeyContext.envName(journeyContext.value.root.document.target)
      : tab === "History" ? journeyContext.slot + " · " + journeyContext.projectName : journeyContext.projectName;
    journeyContext.expandChecks.hidden = tab !== "Checks";
    journeyContext.compareChecks.hidden = tab !== "Checks";
    (tab === "Output" ? journeyContext.terminalHost.querySelector(".terminal-toolbar") : journeyContext.tools).prepend(journeyContext.explain);
    journeyContext.explain.hidden = tab !== "Output" && !(tab === "Changes" && journeyContext.value.proposal?.record_id);
    if (tab === "History") journeyContext.drawHistory();
    updateShelfFooter();
    if (tab === "Changes") { journeyContext.explain.textContent = "Explain change"; drawPatch(journeyContext.secondary); }
    if (tab === "Output") drawOutput();
    if (tab === "Files") await files(preferredPath);
    if (switching && tab === journeyContext.currentView && matchMedia("(prefers-reduced-motion: no-preference)").matches) {
      journeyContext.area.querySelector(readers[tab])?.animate([{opacity:.72}, {opacity:1}], {duration:150, easing:"ease-out"});
    }
    const saved=positions.get(positionKey(tab));
    if (!saved && tab === "Changes") revealFirstEdit();
    if (saved && journeyContext.currentView===tab) journeyContext.area.querySelector(readers[tab])?.scrollTo(...saved);
  }
  function currentReview() {
    return journeyContext.value.state.stage === "changes" ? journeyContext.value.proposal?.record_id || journeyContext.value.decision_hash : null;
  }
  function chooseView(tab) {
    journeyContext.showSurface("evidence", true);
    journeyContext.userChoseView=true;
    // A reviewer can choose a different tab while the current proposal's hunks are loading.
    if (currentReview()) journeyContext.openedProposal = currentReview();
    showView(tab).catch(error=>notice(error.message,true));
  }
  function updateShelfFooter(path = journeyContext.sourceReader?.path) {
    const skipped = journeyContext.value.target_decision === "skip_tests" ? "Target checks skipped"
      : journeyContext.value.original_decision === "baseline_skip" ? "Original baseline skipped" : "";
    journeyContext.footer.update(journeyContext.pairs, journeyContext.currentView, skipped, path);
  }
  for (const [tab, [label,,symbol]] of Object.entries(shelfViews)) {
    const b = el("button",label);
    b.id = journeyContext.host.id + "-tab-" + tab;
    b.setAttribute("aria-controls", journeyContext.panel.id);
    b.type = "button";
    b.onclick = () => chooseView(tab);
    b.dataset.view = tab; b.prepend(icon(symbol));
    if (tab === "History") {
      journeyContext.nav.append(journeyContext.branchTag);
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
      const buttons = [...journeyContext.nav.querySelectorAll("button")].filter(node => !node.hidden && node.getClientRects().length);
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
    journeyContext.nav.append(b);
  }
  const historyButton = journeyContext.nav.querySelector('[data-view="History"]');
  // Keep reading positions in this tab and restore only the same decision on reload or Back.
  const readers = {Files: ".source-lines", Changes: ".patch-lines", Output: ".terminal-output", Checks: ".check-scroll", History: ".history-records"};
  const positions = new Map();
  const positionKey = tab => [tab,journeyContext.value.candidate_revision,tab==="Files" ? journeyContext.sourceReader?.path :
    tab==="Changes" ? journeyContext.value.proposal?.record_id + "/" + hunkIndex : tab==="Output" ? selectedGroup : ""].join("|");
  const readingKey = "mc-journey-reading:" + journeyContext.id;
  let savedReading;
  try {
    const navigation = performance.getEntriesByType("navigation")[0]?.type;
    if (journeyContext.params.get("resume") === "1" || ["reload", "back_forward"].includes(navigation)) savedReading = JSON.parse(sessionStorage.getItem(readingKey));
  } catch { /* Storage may be unavailable in a private browser. */ }
  function rememberReading() {
    if (!journeyContext.value || journeyContext.host.parentElement.hidden || !journeyContext.currentView) return;
    const reader = journeyContext.area.querySelector(readers[journeyContext.currentView]);
    const reading = {
      decision: journeyContext.value.decision_hash, view: journeyContext.currentView, manual: journeyContext.userChoseView, step: journeyContext.inspectionStep, path: journeyContext.sourceReader?.path,
      surface: journeyContext.surfaceChosen ? journeyContext.host.parentElement.dataset.surface : null,
      hunk: hunkIndex, group: selectedGroup, command: commandIndex, filtered: diagnosticOnly, historyStep: journeyContext.selectedHistoryStep,
      top: reader?.scrollTop || 0, left: reader?.scrollLeft || 0, decisionTop: journeyContext.decision.scrollTop,
      runTop: journeyContext.host.parentElement.scrollTop,
    };
    try { sessionStorage.setItem(readingKey, JSON.stringify(reading)); } catch { /* Browsing remains available. */ }
  }
  async function restoreReading(saved) {
    if (saved.decision !== journeyContext.value.decision_hash || !Object.hasOwn(readers, saved.view)) return;
    const step = journeyContext.stages.find(s => s.seen && !s.current && s.label === saved.step);
    if (step) journeyContext.inspectStep(saved.step, false);
    hunkIndex = saved.hunk;
    journeyContext.updateStageContext();
    selectedGroup = saved.group;
    commandIndex = saved.command;
    diagnosticOnly = saved.filtered === true;
    if (journeyContext.stages.some(s => s.label === saved.historyStep)) journeyContext.selectedHistoryStep = saved.historyStep;
    journeyContext.userChoseView = saved.manual === true;
    if (journeyContext.userChoseView && currentReview()) journeyContext.openedProposal = currentReview();
    if (!journeyContext.userChoseView && journeyContext.value.state.stage === "changes" && journeyContext.value.proposal?.hunks?.length && !journeyContext.inspectionStep) {
      drawPatch(journeyContext.secondary);
      return;
    }
    if (saved.view === "Changes") positions.set(positionKey("Changes"), [saved.left, saved.top]);
    await showView(saved.view, saved.path);
    if (["stage","evidence"].includes(saved.surface)) journeyContext.showSurface(saved.surface, true);
    const reader = journeyContext.area.querySelector(readers[saved.view]);
    if (reader) reader.scrollTo(saved.left, saved.top);
    journeyContext.decision.scrollTop = saved.decisionTop;
    if (Number.isFinite(saved.runTop)) journeyContext.host.parentElement.scrollTop = saved.runTop;
  }
  window.addEventListener("pagehide", rememberReading);
  return {
    ask,
    chooseView,
    get commandIndex() { return commandIndex; },
    set commandIndex(value) { commandIndex = value; },
    currentReview,
    get diagnosticOnly() { return diagnosticOnly; },
    set diagnosticOnly(value) { diagnosticOnly = value; },
    drawOutput,
    explainCheck,
    historyButton,
    get hunkIndex() { return hunkIndex; },
    set hunkIndex(value) { hunkIndex = value; },
    get lastOutput() { return lastOutput; },
    set lastOutput(value) { lastOutput = value; },
    get lastStage() { return lastStage; },
    set lastStage(value) { lastStage = value; },
    openDiagnostic,
    get pendingReveal() { return pendingReveal; },
    positionKey,
    positions,
    rememberReading,
    restoreReading,
    get savedReading() { return savedReading; },
    set savedReading(value) { savedReading = value; },
    get selectedGroup() { return selectedGroup; },
    set selectedGroup(value) { selectedGroup = value; },
    showView,
    updateShelfFooter,
  };
}
