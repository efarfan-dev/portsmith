/* Mounts the Workbench and coordinates its saved run state and actions. */
import { openCheckReport } from "./check-report.js";
import { createComparisonOverview } from "./comparison-overview.js";
import { pickPrimaryModel, setupComparison } from "./model-picker.js";
import { mountRamScanner } from "../shared/local-ram.js";
import { createWorkflowReadout } from "./workflow-readout.js";
import { createBuildBoard } from "./build-board.js";
import { createRunUsage } from "./run-usage.js";
import { renderPlatformRoute } from "../shared/platform-route.js";
import * as api from "../shared/api-client.js";
import { button, el, link, notice } from "../shared/ui.js";
import { icon } from "../shared/icons.js";
import { providerMark } from "../shared/provider-marks.js";
import { mountShell, rememberProject } from "../shared/app-shell.js";
import { createCheckDisplay } from "./check-tracks.js";
import { mountRunCircuit } from "./run-circuit.js";
import { createCPU } from "../shared/cpu.js";
import { shelfFooter } from "./evidence-shelf.js";
import { createTerminal } from "./terminal.js";
import { retentionActions } from "./retention.js";
import { environmentName } from "../shared/environments.js";
import { formatCommand } from "./workbench-view.js";
import { createJourneyRail } from "./journey-rail.js";
import { createJourneyHistory } from "./journey-history.js";
import { createJourneyActions } from "./journey-actions.js";
import { createJourneyDecisions } from "./journey-decisions.js";
import { createJourneyEvidence } from "./journey-evidence.js";
import { createJourneyRefresh } from "./journey-refresh.js";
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
  const journeyContext = {
    get acceptDifference() { return decisions.acceptDifference; },
    get action() { return decisions.action; },
    get actions() { return actions; },
    get area() { return area; },
    get ask() { return evidence.ask; },
    get attemptsLeft() { return decisions.attemptsLeft; },
    get bar() { return bar; },
    get branchTag() { return branchTag; },
    get buildBoard() { return buildBoard; },
    get busy() { return busy; },
    set busy(next) { busy = next; },
    get captureDocument() { return captureDocument; },
    set captureDocument(next) { captureDocument = next; },
    get captureRecord() { return captureRecord; },
    set captureRecord(next) { captureRecord = next; },
    get chip() { return chip; },
    get choosePlatform() { return decisions.choosePlatform; },
    get chooseView() { return evidence.chooseView; },
    get circuit() { return circuit; },
    get clockButton() { return clockButton; },
    get clockLabel() { return clockLabel; },
    get clockReading() { return clockReading; },
    get commandIndex() { return evidence.commandIndex; },
    set commandIndex(next) { evidence.commandIndex = next; },
    get commandText() { return commandText; },
    get compareChecks() { return compareChecks; },
    get compareRuns() { return compareRuns; },
    get control() { return control; },
    get controlWork() { return controlWork; },
    get currentReview() { return evidence.currentReview; },
    get currentView() { return currentView; },
    set currentView(next) { currentView = next; },
    get decide() { return decisions.decide; },
    get decision() { return decision; },
    get diagnosticOnly() { return evidence.diagnosticOnly; },
    set diagnosticOnly(next) { evidence.diagnosticOnly = next; },
    get drawHistory() { return history.drawHistory; },
    get drawOutput() { return evidence.drawOutput; },
    get envName() { return envName; },
    get executionScope() { return decisions.executionScope; },
    get expandChecks() { return expandChecks; },
    get explain() { return explain; },
    get explainCheck() { return evidence.explainCheck; },
    get fileRequest() { return fileRequest; },
    set fileRequest(next) { fileRequest = next; },
    get footer() { return footer; },
    get glyph() { return glyph; },
    get header() { return header; },
    get historyButton() { return evidence.historyButton; },
    get historyPane() { return historyPane; },
    get host() { return host; },
    get humanExplanation() { return decisions.humanExplanation; },
    get hunkIndex() { return evidence.hunkIndex; },
    set hunkIndex(next) { evidence.hunkIndex = next; },
    get id() { return id; },
    get identity() { return identity; },
    get initialValue() { return initialValue; },
    get inspectionStep() { return inspectionStep; },
    set inspectionStep(next) { inspectionStep = next; },
    get inspectStep() { return decisionView.inspectStep; },
    get instrument() { return instrument; },
    get laneMark() { return laneMark; },
    get laneModel() { return laneModel; },
    get laneProvider() { return laneProvider; },
    get lastDecision() { return lastDecision; },
    set lastDecision(next) { lastDecision = next; },
    get lastOutput() { return evidence.lastOutput; },
    set lastOutput(next) { evidence.lastOutput = next; },
    get lastStage() { return evidence.lastStage; },
    set lastStage(next) { evidence.lastStage = next; },
    get name() { return name; },
    get nav() { return nav; },
    get onUpdate() { return onUpdate; },
    get openDiagnostic() { return evidence.openDiagnostic; },
    get openedProposal() { return updates.openedProposal; },
    set openedProposal(next) { updates.openedProposal = next; },
    get options() { return options; },
    get outputPicker() { return outputPicker; },
    get pairs() { return pairs; },
    set pairs(next) { pairs = next; },
    get panel() { return panel; },
    get params() { return params; },
    get positionKey() { return evidence.positionKey; },
    get positions() { return evidence.positions; },
    get profiles() { return profiles; },
    get progress() { return progress; },
    get progressSignature() { return progressSignature; },
    set progressSignature(next) { progressSignature = next; },
    get projectName() { return projectName; },
    get provider() { return provider; },
    get providerName() { return providerName; },
    get records() { return history.records; },
    get refresh() { return updates.refresh; },
    get renderDecision() { return decisionView.renderDecision; },
    get requestProposal() { return decisions.requestProposal; },
    get restoreReading() { return evidence.restoreReading; },
    get rowLink() { return decisions.rowLink; },
    get savedReading() { return evidence.savedReading; },
    set savedReading(next) { evidence.savedReading = next; },
    get scope() { return decisions.scope; },
    get secondary() { return secondary; },
    get selectedGroup() { return evidence.selectedGroup; },
    set selectedGroup(next) { evidence.selectedGroup = next; },
    get selectedHistoryStep() { return history.selectedHistoryStep; },
    set selectedHistoryStep(next) { history.selectedHistoryStep = next; },
    get selectHistoryStep() { return history.selectHistoryStep; },
    get shelfContext() { return shelfContext; },
    get showCheckResult() { return showCheckResult; },
    get showControls() { return rail.showControls; },
    get showSurface() { return showSurface; },
    get showView() { return evidence.showView; },
    get slot() { return slot; },
    get sourceReader() { return sourceReader; },
    set sourceReader(next) { sourceReader = next; },
    get sourceRevision() { return sourceRevision; },
    set sourceRevision(next) { sourceRevision = next; },
    get stages() { return stages; },
    set stages(next) { stages = next; },
    get stopped() { return stopped; },
    get surfaceChosen() { return surfaceChosen; },
    set surfaceChosen(next) { surfaceChosen = next; },
    get terminal() { return terminal; },
    get terminalHost() { return terminalHost; },
    get tip() { return decisions.tip; },
    get title() { return title; },
    get tools() { return tools; },
    get undoChanges() { return decisions.undoChanges; },
    get updateChecks() { return decisions.updateChecks; },
    get updateShelfFooter() { return evidence.updateShelfFooter; },
    get updateStageContext() { return decisionView.updateStageContext; },
    get usage() { return usage; },
    get userChoseView() { return userChoseView; },
    set userChoseView(next) { userChoseView = next; },
    get value() { return value; },
    set value(next) { value = next; },
    get workflow() { return workflow; },
  };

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
  const explain = button("Ask for explanation", opener => evidence.ask(opener, currentView === "Changes"), "quiet explanation-trigger");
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
  const rail = createJourneyRail(journeyContext);

  let splitView = false;
  const chip = createCPU({panelLeads:true});
  host.append(provider, decision, chip.box);
  rail.fitActions();
  const history = createJourneyHistory(journeyContext);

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
  const decisions = createJourneyActions(journeyContext);

  const decisionView = createJourneyDecisions(journeyContext);

  async function controlWork(action) {
    await api.action("journey-control", {
      identifier: id,
      action,
      actor: "Local user · interactive browser",
    });
    await updates.refresh();
  }
  const evidence = createJourneyEvidence(journeyContext);

  const updates = createJourneyRefresh(journeyContext);

  return {
    refresh: updates.refresh, rememberReading: evidence.rememberReading, usage,
    setSplit(enabled) {
      if (splitView === enabled) return;
      splitView = enabled;
      buildBoard.board.toggleAttribute("data-split",enabled);
      decisionView.recordedPanel?.setSplit(enabled);
      if (value && host.contains(buildBoard.board)) buildBoard.update(value,decisionView.boardEnvironment(),evidence.hunkIndex);
    },
    openReview() {
      inspectionStep = "";
      evidence.hunkIndex = 0;
      decisionView.renderDecision();
      evidence.positions.delete(evidence.positionKey("Changes"));
      evidence.chooseView("Changes");
      nav.querySelector('[data-view="Changes"]').focus({preventScroll:true});
    },
    destroy() {
      window.removeEventListener("pagehide", evidence.rememberReading);
      decisionView.clearRecordedPanel();
      stopped = true;
      evidence.pendingReveal?.disconnect();
      clearInterval(updates.timer);
      document.removeEventListener("visibilitychange", updates.wake);
      removeEventListener("portsmith:run-changed", updates.nudge);
      terminal.destroy();
      circuit.destroy();
      rail.reduceRailMotion.removeEventListener("change",rail.settleRail);
      rail.cancelRailMotion();rail.pendingRail=null;
      rail.actionSize.disconnect(); area.remove(); usage.section.remove(); identity.remove(); surfaces.remove(); actions.remove();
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
      await primaryView.refresh(updated);      // the run panel too, with the new review code: it used to wait for its next look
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
