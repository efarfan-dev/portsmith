/* the current decision and earlier recorded stages. */
import { openCheckReport } from "./check-report.js";
import { evidenceDialog } from "./evidence-dialog.js";
import { buildHistory } from "./build-history.js";
import { executionReview } from "./reviews.js";
import * as api from "../shared/api-client.js";
import { button, dialog, el, link, notice } from "../shared/ui.js";
import { icon } from "../shared/icons.js";
import { runCopy, targetCheckFailed } from "./check-tracks.js";
import { runCircuitState } from "./run-circuit.js";
import { architectureName } from "../shared/cpu.js";
import { sourceDownload } from "../shared/english-source.js";
import { executionLabel, foundSentence, localDiagnostic, sharedBaselineStatus, targetRuns } from "./workbench-view.js";
import { targetTestScope } from "./journey-copy.js";
import { baselineDecision, checkList, reviewCommands, targetCheckGroups } from "./baseline-controls.js";
import { AHEAD_HEADING, AHEAD_NOTE, aheadKinds, targetRunOptions } from "./accept-ahead.js";

export function createJourneyDecisions(journeyContext) {
  function addReviewDiff(box) {
    if (journeyContext.value.root.document.translation_review) {
      const panel=el("details"); panel.append(el("summary","Reviewed English translation")); box.append(panel);
      panel.ontoggle=async()=>{
        if (!panel.open || panel.children.length>1) return;
        try {
          const translation=await api.get("/api/journey-translation?id="+journeyContext.id);
          const diff=el("pre",translation.diff,"journey-diff"); diff.tabIndex=0; panel.append(diff);
          for(const path of translation.paths) panel.append(link(path,api.sourceURL(journeyContext.value.project_id,path,translation.revision_id)));
        } catch(error) { notice(error.message,true); }
      };
    }
  }
  function boardEnvironment() {
    const original = ["baseline","baseline_running"].includes(journeyContext.value.state.stage === "attention" ? journeyContext.value.state.resume_stage : journeyContext.value.state.stage);
    return journeyContext.envName(original ? journeyContext.value.plan.original : journeyContext.value.root.document.target);
  }
  function updateStageContext() {
    if (!journeyContext.value.proposal?.hunks?.[journeyContext.hunkIndex]) journeyContext.hunkIndex = 0;
    journeyContext.workflow.update(journeyContext.value, journeyContext.stages);
    if (journeyContext.host.contains(journeyContext.buildBoard.board)) journeyContext.buildBoard.update(journeyContext.value,boardEnvironment(),journeyContext.hunkIndex);
    for (const link of journeyContext.progress.querySelectorAll("button")) {
      if (journeyContext.inspectionStep && link.textContent === journeyContext.inspectionStep) link.setAttribute("aria-current","location");
      else link.removeAttribute("aria-current");
    }
    const circuitState = runCircuitState(journeyContext.value);
    journeyContext.host.parentElement.dataset.circuit = circuitState;
    const stage = journeyContext.value.state.stage;
    const scene = stage === "attention" ? "attention"
      : stage === "baseline" && journeyContext.value.root.document.comparison_parent && !journeyContext.value.comparison_baseline ? "waiting"
      : stage === "changes" && journeyContext.value.proposal?.response.decision === "patch" ? "review"
      : stage === "proposing" ? "repair"
      : circuitState === "building" ? "build" : "";
    const signal = scene === "review" ? (journeyContext.value.proposal.record_id || journeyContext.value.decision_hash) + "/" + journeyContext.hunkIndex
      : journeyContext.workflow.display.querySelector(".workflow-detail").textContent;
    journeyContext.circuit.update(journeyContext.inspectionStep ? "" : scene, signal, journeyContext.value.active);
    if (journeyContext.inspectionStep === "Baseline") journeyContext.chip.setPlatform("Original", journeyContext.value.plan.original, journeyContext.profiles);
    else journeyContext.chip.update(journeyContext.value, journeyContext.profiles);
    return scene;
  }
  let recordedPanel;
  function clearRecordedPanel() {
    recordedPanel?.stop();
    recordedPanel = null;
  }
  function inspectStep(step, moveFocus = true) {
    clearRecordedPanel();
    journeyContext.inspectionStep=step;journeyContext.host.parentElement.dataset.stage="inspection";journeyContext.showControls([]);
    updateStageContext();
    journeyContext.host.append(journeyContext.chip.box);
    const box=el("div",null,"journey-decision");
    const previousReader = {view:journeyContext.currentView,group:journeyContext.selectedGroup,command:journeyContext.commandIndex,filtered:journeyContext.diagnosticOnly};
    const back=button("Return to current step",()=>{
      const restoreReader = recordedPanel && journeyContext.currentView === "Output";
      journeyContext.inspectionStep="";renderDecision();
      if (restoreReader && previousReader.view) {
        journeyContext.selectedGroup=previousReader.group;journeyContext.commandIndex=previousReader.command;journeyContext.diagnosticOnly=previousReader.filtered;
        journeyContext.showView(previousReader.view);
      }
      journeyContext.historyButton.focus({preventScroll:true});
    },"quiet");
    box.append(el("h2",step),back);
    if (step==="Baseline") {
      const importedRun = journeyContext.value.imported_baseline?.reported_origin?.run_id;
      const origin = importedRun ? "Imported run " + importedRun : sharedBaselineStatus(journeyContext.value);
      box.append(el("p",origin + " · " + journeyContext.envName(journeyContext.value.plan.original)),checkList(journeyContext.value,{explain:journeyContext.explainCheck}));
      if (journeyContext.value.imported_baseline || journeyContext.value.executions.some(r=>r.document.label==="Original baseline"&&r.document.passed))
        box.append(link("Download baseline","/api/baseline-file?id="+journeyContext.id));
    } else if (step==="Review" || step==="Repair") {
      if (journeyContext.value.proposal) box.append(el("p",journeyContext.humanExplanation(journeyContext.value.proposal.response.explanation)));
      if (journeyContext.value.proposal?.hunks?.length) journeyContext.showView("Changes");
      addReviewDiff(box);
    } else if (step==="Upload") {
      box.append(el("p",journeyContext.envName(journeyContext.value.plan.original)+" → "+journeyContext.envName(journeyContext.value.root.document.target)),
        button("Open project files",()=>journeyContext.chooseView("Files"),"quiet"));
    } else if (step==="Analyze") {
      for (const f of journeyContext.value.analysis?.findings || []) box.append(el("p",f.message || f.summary || f.path));
      box.append(button("Open compiler output",()=>journeyContext.chooseView("Output"),"quiet"));
    } else {
      const run=journeyContext.value.executions.filter(r=>r.document.label==="Target tests").at(-1);
      if (run) box.append(el("p",executionLabel(run.document)),link("Run "+run.document.run.id,run.document.run.html_url));
      box.append(button("Open recorded commands",()=>journeyContext.chooseView("Output"),"quiet"));
    }
    if (step === "Baseline" || step === "Build") {
      const original = step === "Baseline";
      const record = original ? journeyContext.value.executions.findLast(r=>r.document.label==="Original baseline") :
        targetRuns(journeyContext.value.executions,journeyContext.value.candidate_revision).at(-1);
      recordedPanel = buildHistory({record,value: journeyContext.value,environment:journeyContext.envName(original ? journeyContext.value.plan.original : journeyContext.value.root.document.target),
        step,stages: journeyContext.stages,slot: journeyContext.slot,split:journeyContext.buildBoard.board.hasAttribute("data-split"),chip:journeyContext.chip.box,back,box});
      if (recordedPanel) {
        journeyContext.selectedGroup = record.id;
        journeyContext.commandIndex = record.document.stages.findIndex(stage=>stage.name==="build");
        journeyContext.diagnosticOnly = true;
        journeyContext.showView("Output");
      }
    }
    journeyContext.decision.replaceChildren(box);
    journeyContext.decision.dispatchEvent(new Event('workbench-heading',{bubbles:true}));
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
      journeyContext.value.completed ? "journey-outcome" : "journey-decision",
    );
    const state = journeyContext.value.state.stage;
    const previousStage = journeyContext.host.parentElement.dataset.stage;
    journeyContext.host.parentElement.dataset.stage = state;
    if (!journeyContext.surfaceChosen && state !== previousStage && previousStage !== "inspection") {
      journeyContext.showSurface(["baseline_running", "testing", "packaging", "complete"].includes(state) ? "evidence" : "stage");
    }
    const copy = runCopy(journeyContext.value, journeyContext.envName, journeyContext.pairs);
    if (state === "baseline" && journeyContext.value.root.document.comparison_parent) {
      const snapshot=journeyContext.value, choice=snapshot.comparison_baseline;
      box.append(el("h2",choice ? "Ready to start the comparison" : "Waiting for the primary baseline"),
        el("p",choice ? "Review the shared baseline and source before starting this run." : "Choose the baseline in the primary run. This run will use the same checks."));
      if (choice) box.append(button("Review comparison run",opener=>{
        const model=snapshot.selected_model || journeyContext.providerName(snapshot.selected_provider);
        const modal=evidenceDialog("Review comparison run",opener,"comparison-review","terminal",model);
        modal.body.append(el("p","Share this revision, its task and project memory with "+model+" for an independent repair proposal."),
          el("h3",sharedBaselineStatus(journeyContext.compareRuns()?.[0] || snapshot)+" · "+journeyContext.envName(snapshot.plan.original)),checkList(snapshot));
        if (choice==="baseline_capture") {
          modal.body.append(el("p","A compatible original run is reused when available. If a new run is needed, GitHub receives the source in "+(snapshot.execution_scope.repository || "the selected repository")+"."),
            reviewCommands((snapshot.execution_scope.commands?.length ? snapshot.execution_scope.commands : snapshot.plan.commands) || [],"Review exact commands"));
        }
        const footer=el("footer",null,"model-picker-actions");
        footer.append(button("Approve sharing and start run",async()=>{
          if (await journeyContext.decide(choice,"",undefined,snapshot.decision_hash)) modal.dialog.close();
        },"primary"));
        modal.dialog.append(footer);
      },"primary"));
    } else if (state === "baseline") {
      baselineDecision(box, {value: journeyContext.value, envName: journeyContext.envName, decide: journeyContext.decide, choosePlatform: journeyContext.choosePlatform, mutate:journeyContext.updateChecks, explain:journeyContext.explainCheck});
    } else if (state === "changes") {
      const proposal = journeyContext.value.proposal;
      const paths=new Set((proposal.hunks || []).map(h=>h.path));
      const file = paths.size === 1 ? [...paths][0].split("/").pop() : null;
      const heading = proposal.response.decision === "needs_information" ? "Clarification needed"
        : file ? "Review " + file : paths.size ? "Review changes to " + paths.size + " files" : "Review the proposal";
      const patch = proposal.response.decision === "patch";
      const hasEdits = patch && proposal.hunks?.length;
      box.append(el("h2",heading,hasEdits ? "build-description" : undefined));
      if (patch && !hasEdits)
        box.append(el("p", "0 proposed edits for " + journeyContext.envName(journeyContext.value.root.document.target) + ".", "review-target"));
      const reasoning = button("Why this change?", opener => journeyContext.ask(opener, true), "quiet keep-reason review-chat");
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
        const accept = journeyContext.action("Accept changes", "apply", true);
        accept.prepend(icon("check"));
        a.append(accept);
      }
      if (proposal.response.decision === "needs_information" && journeyContext.value.attempts_remaining !== 0) {
        const snapshot = journeyContext.value.decision_hash;
        a.append(button("Answer questions", opener => {
          const modal = evidenceDialog("Clarify the proposal", opener, "proposal-reason", "diff", journeyContext.projectName);
          for (const item of proposal.response.questions) modal.body.append(el("p", item.question));
          const label = el("label", "Your clarification");
          const answer = el("textarea"); label.append(answer);
          const reply = button("Send clarification", async () => {
            if (await journeyContext.decide("revise", answer.value.trim(), undefined, snapshot)) modal.dialog.close();
          }, "primary");
          reply.disabled = true;
          answer.oninput = () => { reply.disabled = !answer.value.trim(); };
          modal.body.append(label, reply); answer.focus();
        }, "primary"));
      }
      const reject = journeyContext.tip(journeyContext.action("Reject", "original"), "Reject the changes and keep the original");
      reject.prepend(icon("undo"));
      a.append(reject);
      addReviewDiff(box);
      box.append(a);

    } else if (state === "tests" && journeyContext.value.execution_scope.retained_failure && !journeyContext.value.execution_scope.updated_worker) {
      const target = journeyContext.envName(journeyContext.value.root.document.target);
      const provider = journeyContext.providerName(journeyContext.value.selected_provider || journeyContext.value.root.document.provider);
      const remaining = journeyContext.value.attempts_remaining;
      const heading = el("h2","Target checks failed on " + target);
      box.append(heading);
      const recorded = journeyContext.pairs.filter(row => row.target);
      const failed = recorded.filter(targetCheckFailed);
      if (failed.length) journeyContext.showCheckResult(heading, failed.length, recorded.length, true, target);
      const choices = el("div",null,"decision-actions");
      if (remaining && journeyContext.value.provider_selected) {
        box.append(el("p","Send the current source and recorded failure to " + provider + " for a new repair. " +
          remaining + (remaining === 1 ? " attempt remains." : " attempts remain.")));
        choices.append(journeyContext.action("Request " + provider + " repair","authorize_provider",true));
      } else {
        box.append(el("p", remaining ? "Connect a provider to request a repair, or finish with the recorded results." :
          "All repair attempts have been used. The source and failed checks are available to download."));
        if (remaining) choices.append(journeyContext.rowLink("Connect provider","/settings.html?" + new URLSearchParams({journey:journeyContext.id})));
      }
      const inspect = button("Failed checks",opener=>openCheckReport(opener,[journeyContext.value],journeyContext.envName,{failedOnly:true}),"secondary");
      inspect.append(icon("arrow"));
      const finish = journeyContext.tip(journeyContext.action("Finish","skip_tests"), "Finish with the recorded results");
      finish.className = "quiet";
      choices.append(inspect, finish);
      box.append(choices);
    } else if (state === "tests") {
      const platform = journeyContext.value.root.document.target;
      const cpu = architectureName(journeyContext.profiles[platform]?.cpu || platform);
      const keeping = journeyContext.value.candidate_revision === journeyContext.value.root.revision_id;
      const heading = el("h2", (keeping ? "Test the original source on " : "Test the repair on ") + journeyContext.envName(platform) + "?");
      const passed = journeyContext.pairs.filter(row => row.original === "Passed").length;
      box.append(
        heading,
        el(
          "p",
          passed ? passed + (passed === 1 ? " check passed on " : " checks passed on ") + journeyContext.envName(journeyContext.value.plan.original) +
            ". Run the checks on " + journeyContext.envName(platform) + " and compare the results." : targetTestScope(journeyContext.value.executions, journeyContext.value.original_check_requested),
        ),
      );
      if (keeping && journeyContext.value.proposal?.response.decision === "no_change") {
        const why = el("details",null,"keep-reason");
        why.append(el("summary","Why keep the original?"), el("p",journeyContext.humanExplanation(journeyContext.value.proposal.response.explanation)));
        box.append(why);
      }
      const a = el("div", null, "decision-actions");
      const build = button("Test on " + cpu, opener => {
        const modal = dialog("Review target build", {returnFocus:opener});
        const scope = journeyContext.value.execution_scope;
        modal.dialog.classList.add("target-build-review");
        modal.body.append(el("p",[journeyContext.projectName,journeyContext.slot].filter(Boolean).join(" · "),"review-context"),
          el("h3","Build and test on "+journeyContext.envName(platform)),journeyContext.executionScope());
        modal.body.append(targetCheckGroups(journeyContext.value));
        if (scope.commands?.length) modal.body.append(reviewCommands(scope.commands));
        if (scope.needs_check_worker) {
          modal.body.append(el("p","Your build helper is too old to "+(scope.helper_cannot||"run the tests you chose")+". Update it in Settings."),
            link("Review helper update in Settings","/settings.html"));
        } else if (scope.repository && scope.runner) {
          const reviewed = journeyContext.value.decision_hash;
          const pause = el("input"), choice = el("label",null,"review-failure-choice");
          pause.type="checkbox";
          choice.append(pause,el("span","Review a failed run before sending it to the provider."));
          // what may be accepted now, before the run: nothing ticked unless the person ticks it.
          const ahead = aheadKinds(journeyContext.value, journeyContext.profiles).map(([kind, words]) => {
            const tick = el("input"), row = el("label", null, "review-failure-choice");
            tick.type = "checkbox";
            row.append(tick, el("span", words));
            return {kind, tick, row};
          });
          if (ahead.length) {
            const group = el("fieldset", null, "accept-ahead");
            group.append(el("legend", AHEAD_HEADING), el("p", AHEAD_NOTE), ...ahead.map(one => one.row));
            modal.body.append(group);
          }
          const footer = el("footer", null, "baseline-footer target-footer");
          modal.dialog.append(footer);
          footer.append(choice, button("Approve target build",async()=>{
            if (journeyContext.value.decision_hash!==reviewed) throw Error("The review changed. Reopen the target build review.");
            const options = targetRunOptions(pause.checked, ahead.filter(one => one.tick.checked).map(one => one.kind));
            if (await journeyContext.decide("test", "", options, reviewed)) modal.dialog.close();
          },"primary"));
        } else if (scope.repository) {
          modal.body.append(el("p","No runner is configured for "+journeyContext.envName(platform)+"."));
        } else modal.body.append(
          el("p","To run target tests, get the GitHub CLI if needed and connect GitHub in Settings."),
          link("Connect GitHub in Settings","/settings.html")
        );
      },"primary");
      build.dataset.decision="test";
      journeyContext.tip(build, "Build and test on " + journeyContext.envName(platform));
      a.append(build,journeyContext.tip(journeyContext.action("Skip test", "skip_tests"), "Download the source without testing it on " + journeyContext.envName(platform)));
      if (journeyContext.value.candidate_revision !== (journeyContext.value.root.document.initial_candidate || journeyContext.value.root.revision_id)) {
        const reviewed = journeyContext.value.decision_hash;
        const back = journeyContext.tip(button("Undo repair", opener => journeyContext.undoChanges(opener, reviewed), "quiet"), "Go back to the source you uploaded");
        back.dataset.decision = "undo_changes";
        back.prepend(icon("undo"));
        a.append(back);
      }
      if (journeyContext.value.root.document.target === "linux-riscv64") {
        a.querySelector('[data-decision="test"]').disabled = true;
        box.append(el("p","No native RISC-V runner is configured. Cross-compilation does not establish runtime behavior.","helper"));
      }
      if (journeyContext.value.execution_scope.updated_worker)
        box.append(el("p","The worker has changed since the failed run. Review its updated scope before testing again.","helper"));
      box.append(a);
    } else if (journeyContext.value.completed) {
      box.append(el("h2", copy?.heading || journeyContext.value.state.outcome));
      const detail = copy ? copy.detail : (journeyContext.value.state.verified
        ? "The recorded baseline and target checks matched for these inputs."
        : "This source is not verified against an original runtime baseline.");
      if (detail) box.append(el("p", detail));
      const target = targetRuns(journeyContext.value.executions, journeyContext.value.candidate_revision).at(-1)?.document;
      if (!journeyContext.value.imported_baseline && !journeyContext.value.original_check_requested && !journeyContext.value.executions.some(r=>r.document.label==="Original baseline"))
        box.append(el("p","Original comparison skipped.","comparison-note"));
      if (journeyContext.value.imported_baseline) box.append(el("p","Original comparison uses your imported baseline file.","comparison-note"));
      if (!copy) box.append(el("p",target ? "Target result · "+executionLabel(target)+" · "+target.test_count+" checks." : "Target tests were not run."));
      const a = el("div", null, "journey-downloads");
      const zip = sourceDownload("Download ZIP", journeyContext.value);
      zip.title = "Download the source as a ZIP";
      zip.className = "primary-download"; zip.append(icon("download"));
      if (copy && journeyContext.value.recorded_outcome?.target_status==="Skipped" && journeyContext.value.recorded_outcome.original_count) {
        const heading=box.querySelector("h2");
        const [original,target]=copy.heading.split(" · ");
        if (target) {
          heading.classList.add("split-result");
          heading.setAttribute("aria-label",copy.heading);
          heading.replaceChildren(el("em",original),el("span"," · "+target));
        }
      }
      const matched = journeyContext.value.recorded_outcome?.matched ?? journeyContext.value.state.verified;
      if (matched && journeyContext.pairs.length && journeyContext.pairs.every(row => row.status === "matched")) {
        const heading = box.querySelector("h2");
        journeyContext.showCheckResult(heading, journeyContext.pairs.length, journeyContext.pairs.length, false, journeyContext.envName(journeyContext.value.root.document.target));
      } else if (journeyContext.value.recorded_outcome?.target_status === "Failed") {
        const recorded = journeyContext.pairs.filter(row => row.target);
        const failed = recorded.filter(targetCheckFailed);
        if (failed.length) journeyContext.showCheckResult(box.querySelector("h2"), failed.length, recorded.length, true, journeyContext.envName(journeyContext.value.root.document.target));
      }
      const results = button("Results",opener=>openCheckReport(opener,[journeyContext.value],journeyContext.envName),"secondary results-open");
      results.append(icon("arrow"));
      a.append(zip,results);
      box.append(a);
    } else if (state === "attention" && journeyContext.value.state.resume_stage === "provider_selection") {
      const issue = localDiagnostic(journeyContext.value);
      const controls = el("div",null,"decision-actions");
      // every difference in the failed target run is one harmless kind: the heading says which, where
      // "checks failed" would read as the code behaving differently.
      const harmless = journeyContext.value.acceptable_difference;
      const onlyThis = {line_endings:"Only line endings differ on ", program_suffix:"Only the .exe on test programs differs on ", numbers:"Only printed numbers differ on "};
      if (journeyContext.value.execution_scope?.retained_failure) {
        // a failed target run with "review a failed run" ticked stops here too: say what happened, not which
        // step this is. it comes first: what the target found is the news, also when this computer's own
        // inspection stopped at a header it lacks (mio on Windows: <windows.h>).
        box.append(el("h2",(harmless ? onlyThis[harmless.kind] : "Target checks failed on ") + journeyContext.envName(journeyContext.value.root.document.target)), el("p",journeyContext.value.state.message));
        if (issue) controls.append(button("View diagnostic",() => journeyContext.openDiagnostic(issue),"primary"));
      } else if (issue) {
        box.append(el("h2","Local inspection incomplete"),
          el("p","Clang stopped" + (issue.location ? " at " + issue.location : " with exit " + issue.exit) +
            (issue.missing ? " because the local inspection could not find <" + issue.missing + ">." : ".")));
        controls.append(button("View diagnostic",() => journeyContext.openDiagnostic(issue),"primary"));
      } else if (journeyContext.value.analysis?.limitations?.includes("Local Clang is unavailable; source inspection only.")) {
        const guidance = el("p", "Install ");
        const clang = link("Clang", "https://releases.llvm.org/download.html");
        clang.target = "_blank"; clang.rel = "noopener noreferrer";
        guidance.append(clang, " and reopen Portsmith to run compiler inspection.");
        box.append(el("h2","Clang is missing"), guidance);
        if (!journeyContext.value.provider_selected) {
          guidance.append(" Sign in to Codex or Claude in Settings to request a repair.");
          controls.append(journeyContext.rowLink("Open Settings","/settings.html?" + new URLSearchParams({journey:journeyContext.id})));
        }
      } else {
        // the heading says it finished, so what was found takes that sentence's place. both fit on one line.
        const found = foundSentence(journeyContext.value.analysis), message = journeyContext.value.state.message;
        box.append(el("h2","Local inspection complete"),
          el("p",found ? found + " " + message.replace(/^Local inspection finished\. /,"") : message));
      }
      // accepting comes first and is the one main button: asking for a repair of line endings is rarely wanted.
      if (harmless) {
        const reviewed = journeyContext.value.decision_hash;
        const accept = button("Accept difference", opener => journeyContext.acceptDifference(opener, reviewed), "primary");
        accept.dataset.decision = "accept_difference";
        controls.append(journeyContext.tip(accept, "Accept that the target differs only in " + harmless.what + ". The result will say so."));
      }
      // a Windows build stopped by Clang's reading of the project's -Wall can be redone with Microsoft's
      // compiler (v25). a person asks; it's the one main button here.
      if (journeyContext.value.microsoft_compiler)
        controls.append(journeyContext.tip(journeyContext.action("Build with Microsoft's compiler", "build_with_microsoft_compiler", true),
          "Build on Windows again with Microsoft's compiler, as the project's own Windows users do. That build has no sanitizer, and the result will say so."));
      // Windows checks that couldn't start for the build's own library can rerun with its library folders on
      // their path (v26). a person asks.
      if (journeyContext.value.build_libraries)
        controls.append(journeyContext.tip(journeyContext.action("Run with the build's libraries", "run_with_build_libraries", true),
          "Run the Windows checks again with the build's own library folders on their path, as a Linux build does for its programs. The result will say so."));
      if (journeyContext.value.provider_selected) {
        box.append(journeyContext.scope());
        controls.append(journeyContext.action("Share source for repair","authorize_provider",!issue && !harmless));
      }
      controls.append(journeyContext.action("Review target build","keep_after_analysis",!issue && !journeyContext.value.provider_selected && !harmless));
      box.append(controls);
    } else if (state === "attention") {
      // the sanitizer stopped the original tests: said as such, with a way forward instead of collecting a
      // run that's already done, so the button row keeps its length.
      const sanitizer = journeyContext.value.sanitizer_stop;
      box.append(
        el("h2", journeyContext.value.state.resume_stage === "proposing" ? "Repair request stopped" : sanitizer ? "Sanitizer stopped the run" : "Run needs attention"),
        el("p", journeyContext.value.attempts?.at(-1)?.reason && journeyContext.value.state.resume_stage === "proposing"
          ? journeyContext.value.attempts.at(-1).reason : journeyContext.value.state.message),
      );
      const recovery = el("div",null,"decision-actions");
      if (journeyContext.value.state.resume_stage==="proposing" && !journeyContext.value.active)
        recovery.append(journeyContext.tip(journeyContext.action("Skip repair","keep_after_analysis",!journeyContext.value.correction_available), "Keep the current source and review the target checks"));
      if (journeyContext.value.state.resume_stage==="proposing" && (journeyContext.value.attempts?.at(-1)?.state==="awaiting collection" || (journeyContext.value.attempts?.at(-1)?.state==="response received" && !journeyContext.value.proposal)))
        box.append(button("Check existing request",()=>journeyContext.controlWork("resume"),"secondary"));
      if (journeyContext.value.correction_available) {
        const reviewed = journeyContext.value.decision_hash;
        recovery.prepend(journeyContext.tip(journeyContext.attemptsLeft(button("New proposal", opener => journeyContext.requestProposal(opener, reviewed), "primary")), "Request a new repair proposal"));
      }
      // the plan names tests the original lacks, and every test it has passed: a person may go on without
      // them. only offered where the stopping state recorded it.
      const lacking = journeyContext.value.tests_not_there;
      if (sanitizer)
        box.append(journeyContext.tip(journeyContext.action("Skip sanitizer", "baseline_without_sanitizer", true),
          "Build and test again with the sanitizer off. The run will say so."));
      else if (lacking)
        box.append(journeyContext.tip(
          journeyContext.action(lacking.tests.length === 1 ? "Go on without it" : "Go on without them", "baseline_without_missing_tests", true),
          "Leave " + lacking.tests.join(", ") + " out of the checks and test the original again. The result will say so."),
          // both machines Linux and the tests need valgrind: it can be installed for this check instead.
          ...(lacking.install === "valgrind" ? [journeyContext.tip(
            journeyContext.action("Install valgrind", "baseline_with_valgrind", false),
            "Install valgrind on the build machines for this check, from Ubuntu's own packages, and test the original again. The result will say so.")] : []));
      else if (["baseline_running", "testing"].includes(journeyContext.value.state.resume_stage))
        box.append(
          journeyContext.tip(button(
            "Resume collection",
            () => journeyContext.controlWork("resume"),
            "secondary",
          ), "Resume collecting the run that already started"),
        );
      if (journeyContext.value.execution_scope.updated_original)
        box.append(journeyContext.tip(journeyContext.action("Review updated plan", "review_updated_baseline", true), "Review the updated plan for the original run"));
      // target left no results, helper updated since -> back to the target checks.
      if (journeyContext.value.execution_scope.updated_target)
        box.append(journeyContext.tip(journeyContext.action("Review updated plan", "review_updated_target", true), "Review the target checks with the updated build helper"));
      if (journeyContext.value.state.resume_stage === "baseline_running")
        box.append(
          journeyContext.tip(journeyContext.action(
            "Skip original run",
            "continue_without_baseline",
          ), "Continue without running on the original platform"),
        );
      recovery.append(
        journeyContext.tip(journeyContext.action(
          "Download so far",
          "download_available",
        ), "Download the source and assessment available so far"),
        journeyContext.rowLink("Open Settings", "/settings.html?" + new URLSearchParams({ journey: journeyContext.id })),
      );
      box.append(recovery);
    } else if (state === "paused" || state === "canceled") {
      box.append(
        el("h2", state === "paused" ? "Work paused" : "Work canceled"),
        el("p", journeyContext.value.state.message),
      );
      if (state === "canceled" && journeyContext.value.collection_available)
        box.append(
          button("Collect existing-run evidence", () => journeyContext.controlWork("collect")),
        );
      if (state === "paused")
        box.append(
          button(
            "Resume authorized work",
            () => journeyContext.controlWork("resume"),
            "primary",
          ),
        );
      // a canceled run can't be resumed (on purpose), which used to leave this panel with no way forward.
      // now it always offers somewhere to go.
      if (state === "canceled") {
        const again = link("Start a new check", "/"), all = link("All projects", "/projects.html#drafts");
        again.className = "secondary"; all.className = "quiet";
        box.append(again, all);
      }
    } else if (["baseline_running","testing"].includes(state)) {
      // the board is the visible heading. keep the full stage description for screen readers.
      box.append(el("h2", copy?.heading || journeyContext.value.state.message, "sr-only build-description"));
    } else {
      const heading = el("h2", copy?.heading || journeyContext.value.state.message);
      heading.setAttribute("aria-live", "polite");
      box.append(heading);
      if (copy?.detail) box.append(el("p",copy.detail));
      else if (journeyContext.pairs.some(r=>r.status==="different")) box.append(el("p","Last target run on "+journeyContext.envName(journeyContext.value.root.document.target)+" differed on "+
        journeyContext.pairs.filter(r=>r.status==="different").map(r=>r.name).join(", ")+"."));

      const event = journeyContext.value.events[journeyContext.value.events.length - 1];
      if (event?.created_at_utc && journeyContext.value.active && !["baseline_running","testing","packaging"].includes(state)) {
        const stamp = new Date(event.created_at_utc);
        if (Number.isFinite(stamp.getTime())) {
          const timing = el("p", "", "helper phase-timing");
          let first = event;
          for (let i = journeyContext.value.events.length - 2; i >= 0 && journeyContext.value.events[i].document.stage === state; i--)
            first = journeyContext.value.events[i];
          timing.dataset.started = first?.created_at_utc || event.created_at_utc;
          timing.dataset.updated = event.created_at_utc;
          box.append(timing);
        }
      }

    }
    const choices = box.querySelector(".decision-actions,.journey-downloads,.baseline-choices");
    if (["tests","complete"].includes(state) && journeyContext.value.proposal && journeyContext.value.candidate_revision!==journeyContext.value.root.revision_id && journeyContext.profiles[journeyContext.value.plan.original]) {
      const receipt=journeyContext.value.original_recheck;
      const recheckActions = journeyContext.value.completed && choices ? choices : box;
      if (receipt?.result_id) {
        box.append(el("p",journeyContext.value.verified_repair ? "This repaired revision passed on both platforms." :
          "Original-platform recheck " + (receipt.passed ? "passed" : "failed") + " · run " + receipt.run_id));
      } else if (receipt?.submitted) {
        recheckActions.append(button("Collect original-platform check",async()=>{
          await api.action("resume",{plan_id:receipt.plan_id,timeout_seconds:4,poll_seconds:1}); await journeyContext.refresh();
        },"quiet"));
      } else {
        recheckActions.append(journeyContext.tip(button("Recheck on " + journeyContext.envName(journeyContext.value.plan.original),async opener=>{
          const plan=await api.action("journey-original-recheck",{identifier:journeyContext.id});
          if (!plan.document) throw Error(plan.missing_configuration?.join(" ") || "Review the runner connection in Settings.");
          await executionReview(plan,journeyContext.refresh,opener,api,{recheck:true});
        },"quiet"), "Run the repaired source on " + journeyContext.envName(journeyContext.value.plan.original) + " again"));
      }
    }
    const controls = [...box.children].filter(node => node === choices || node.matches("button,a"));
    for (const note of box.querySelectorAll(".baseline-copy > p")) box.append(note);
    const supplemental = [...box.children].filter(node =>
      !controls.includes(node) && node.matches("p,ul,label,details") && node.textContent.trim());
    // the compact stage shows the heading and its actions only. one exception: when a run has stopped
    // (needs attention, paused, canceled), the reason stays as one line under the heading, since nothing
    // else says why or what happens to work already sent.
    const reason = ["attention","paused","canceled"].includes(state) ? supplemental.find(node => node.matches("p")) : null;
    supplemental.forEach(node => node.remove());
    journeyContext.host.parentElement.toggleAttribute("data-compact-stage", true);
    journeyContext.showControls(controls);
    const score = box.querySelector(".result-reading");
    const brief = box.querySelector(".baseline-brief");
    const heading = score || box.querySelector("h2:not(.build-description)");
    const panel = journeyContext.buildBoard.mount(journeyContext.chip.box,heading,boardEnvironment(),journeyContext.value,journeyContext.hunkIndex);
    if (reason && heading) {
      reason.className = "stage-reason";
      reason.dataset.tone = state === "attention" ? "problem" : "note";      // a pause or cancel is the user's own doing, not a fault
      reason.title = reason.textContent;
      heading.after(reason);
    }
    box.prepend(journeyContext.workflow.display,panel);
    if (brief && !brief.textContent.trim()) brief.remove();
    journeyContext.decision.replaceChildren(box);
    if (previousStage && previousStage !== state) box.classList.add("stage-arrival");
    journeyContext.decision.dispatchEvent(new Event('workbench-heading',{bubbles:true}));
  }
  return {
    boardEnvironment,
    clearRecordedPanel,
    inspectStep,
    get recordedPanel() { return recordedPanel; },
    renderDecision,
    updateStageContext,
  };
}
