/* polls saved run state and updates the view. */
import { usageReadings } from "./run-usage.js";
import * as api from "../shared/api-client.js";
import { button, el, notice } from "../shared/ui.js";
import { icon } from "../shared/icons.js";
import { providerMark } from "../shared/provider-marks.js";
import { checkPairs } from "./check-tracks.js";
import { canInterrupt, progressFor, targetRuns } from "./workbench-view.js";

export function createJourneyRefresh(journeyContext) {
  const syncError = el("div",null,"workbench-sync-error");
  const syncMessage = el("span");
  syncMessage.setAttribute("role","status");
  syncError.append(syncMessage,button("Refresh status", () => refresh(),"secondary"));
  if (!syncError.hidden) syncError.hidden = true;
  journeyContext.bar.append(syncError);
  let refreshFailures = 0, nextPoll = 0, openedProposal = null;
  let lastAsked = 0;
  let stateMark = null;
  function tickPhaseClock() {
    const timing = journeyContext.decision.querySelector(".phase-timing");
    if (!timing) return;
    const seconds = Math.max(0,Math.floor((Date.now()-Date.parse(timing.dataset.started))/1000));
    timing.textContent = Math.floor(seconds/60)+"m "+seconds%60+"s elapsed · Last update "
      +new Date(timing.dataset.updated).toLocaleTimeString();
  }
  /*
   * asked again while an answer is coming (a choice was just saved, say): that answer may predate the
   * change, so one more update follows. it used to be dropped, and the panel kept the old state and old
   * review code until its next poll.
   */
  let current = null, following = null;
  function refresh(snapshot) {
    if (!current) {
      current = draw(snapshot).finally(() => { current = null; });
      return current;
    }
    if (following) following.snapshot = snapshot || following.snapshot;
    else {
      following = {snapshot};
      following.done = current.then(() => {
        const next = following.snapshot;
        following = null;
        return refresh(next);
      });
    }
    return following.done;
  }
  async function draw(snapshot) {
    if (journeyContext.stopped || (journeyContext.host.parentElement.hidden && !journeyContext.value?.active)) return;
    lastAsked = Date.now();
    try {
      let next = snapshot;
      if (next) stateMark = null;
      else {
        const got = await api.getIfChanged("/api/journey?id=" + journeyContext.id, journeyContext.value ? stateMark : null);
        if (journeyContext.stopped) return;
        if (got.unchanged) {
          // nothing changed, nothing redrawn. clocks only run while work's in progress; rewriting them for an
          // idle run would make the browser lay out the page again for nothing.
          if (!isQuiet()) {
            journeyContext.usage.update(journeyContext.value.run_metrics,journeyContext.value.selected_provider);
            tickPhaseClock();
          }
          refreshFailures = 0;
          nextPoll = 0;
          if (!syncError.hidden) syncError.hidden = true;
          return;
        }
        next = got.value; stateMark = got.mark;
      }
      const previous = journeyContext.value;
      journeyContext.value = next;
      journeyContext.usage.update(journeyContext.value.run_metrics,journeyContext.value.selected_provider);
      const capture=journeyContext.value.imported_baseline?.record;
      if (capture!==journeyContext.captureRecord) {
        journeyContext.captureDocument=capture ? await api.get("/api/baseline-file?id="+journeyContext.id) : null;
        if (journeyContext.stopped) return;
        journeyContext.captureRecord=capture;
      }
      journeyContext.pairs = checkPairs(journeyContext.value);
      journeyContext.instrument.update(journeyContext.pairs,journeyContext.value.original_decision==="baseline_skip",journeyContext.value.completed && journeyContext.value.target_decision==="skip_tests" && !targetRuns(journeyContext.value.executions,journeyContext.value.candidate_revision).length,journeyContext.envName(journeyContext.value.plan.original),journeyContext.envName(journeyContext.value.root.document.target));
      journeyContext.name.title = (journeyContext.value.attempts || []).map(a=>"Attempt "+a.number+" · Requested "+a.requested_model+" · Reported "+(a.reported_model || "unconfirmed")).join("\n");
      journeyContext.name.textContent =
        journeyContext.providerName((journeyContext.value.selected_provider || journeyContext.value.root.document.provider)) +
        (journeyContext.value.attempts?.length ? " · " + (journeyContext.value.provider_model || "Model unconfirmed") : journeyContext.value.selected_model ? " · " + journeyContext.value.selected_model : "");
      journeyContext.provider.dataset.provider=journeyContext.value.selected_provider || journeyContext.value.root.document.provider;
      // the tab bar names only the model; the effort level is on the run panel, under the model.
      journeyContext.branchTag.textContent=journeyContext.value.selected_model || journeyContext.providerName(journeyContext.provider.dataset.provider);
      journeyContext.branchTag.title=[journeyContext.branchTag.textContent,journeyContext.value.selected_effort && journeyContext.value.selected_effort+" effort"].filter(Boolean).join(" · ");
      if (journeyContext.laneMark.dataset.provider !== journeyContext.provider.dataset.provider) {
        journeyContext.laneMark.dataset.provider = journeyContext.provider.dataset.provider;
        journeyContext.laneMark.replaceChildren(providerMark(journeyContext.provider.dataset.provider));
      }
      const reported = journeyContext.value.provider_model;
      journeyContext.laneModel.textContent = reported || journeyContext.value.selected_model || "Model pending";
      // nothing's been asked until there's an attempt: until then it's just what would be used.
      const asked = Boolean(journeyContext.value.attempts?.length);
      journeyContext.laneModel.title = reported ? "Reported model" : !journeyContext.value.selected_model ? "Awaiting model selection"
        : asked ? "Requested model" : "The model the first request would use";
      journeyContext.laneProvider.textContent = [journeyContext.providerName(journeyContext.provider.dataset.provider),
        !reported && journeyContext.value.selected_model && (asked ? "requested" : "not asked yet"),
        journeyContext.value.selected_effort && journeyContext.value.selected_effort+" effort"].filter(Boolean).join(" · ");
      journeyContext.clockButton.disabled = !journeyContext.value.run_metrics;
      const reading = usageReadings(journeyContext.value.run_metrics);
      journeyContext.clockLabel.textContent = reading.work != null ? "Work time" : journeyContext.value.run_metrics?.ended_at ? "Total time" : "Elapsed";
      journeyContext.clockReading.textContent = reading.work ?? reading.time;
      journeyContext.clockButton.title = reading.work != null ? "Work and runner queue time. Open usage for total elapsed time." : "Open run usage";
      journeyContext.clockButton.setAttribute("aria-description",journeyContext.clockButton.title);
      if (!journeyContext.control.children.length) {
        journeyContext.control.append(
          button("Pause", () => journeyContext.controlWork("pause")),
          button("Cancel", () => journeyContext.controlWork("cancel")),
        );
      }
      journeyContext.control.hidden = !canInterrupt(journeyContext.value);
      const hasChanges = Boolean(journeyContext.value.proposal?.hunks?.length);
      journeyContext.host.setAttribute("aria-label",journeyContext.providerName((journeyContext.value.selected_provider || journeyContext.value.root.document.provider))+" workbench");
      const projected = progressFor(journeyContext.value);
      if (journeyContext.value.completed) {
        const final = projected.findLast(step => step.seen && ["Build","Verify"].includes(step.label));
        if (final) final.current = true;
      }
      journeyContext.stages = projected;
      const signature=JSON.stringify(projected);
      if(journeyContext.progressSignature!==signature) {
        const focused = journeyContext.progress.contains(document.activeElement) ? document.activeElement.textContent : "";
        journeyContext.progressSignature=signature;
        if (journeyContext.inspectionStep && !projected.some(item=>item.label===journeyContext.inspectionStep && item.seen && !item.current)) {
          journeyContext.inspectionStep="";journeyContext.lastDecision="";
        }
        journeyContext.progress.replaceChildren(...projected.map(item=>{
          const li=el("li",null,item.current?"current":item.seen?"done":"");
          li.dataset.status=item.status;li.title=item.label+" · "+item.status;
          if(item.current) li.setAttribute("aria-current","step");
          const b = el("button", item.label, "step-link");
          b.type = "button";
          b.dataset.step = item.label;
          b.onclick = () => { journeyContext.selectHistoryStep(item.label); journeyContext.records.scrollTop = 0; };
          b.setAttribute("aria-label",item.label+", "+item.status);
          li.append(b);
          const marker = el("span",null,"stage-marker");
          marker.setAttribute("aria-hidden","true");
          if (item.status === "Completed") marker.append(icon("check"));
          li.firstElementChild.prepend(marker);
          li.append(el("small",item.status,"step-state"));return li;
        }));
        if (focused) [...journeyContext.progress.querySelectorAll("button")].find(b=>b.textContent===focused)?.focus({preventScroll:true});
      }
      journeyContext.updateStageContext();
      const stageKey = [journeyContext.value.state.stage,journeyContext.value.proposal?.record_id,journeyContext.value.executions.at(-1)?.id].join("/");
      const review = hasChanges ? journeyContext.currentReview() : null;
      const firstHunkAvailable = review && review !== openedProposal;
      if (stageKey !== journeyContext.lastStage || firstHunkAvailable) {
        journeyContext.lastStage = stageKey;
        if (firstHunkAvailable) {
          openedProposal = review;
          journeyContext.inspectionStep = "";
          journeyContext.hunkIndex = 0;
          journeyContext.positions.delete(journeyContext.positionKey("Changes"));
          journeyContext.userChoseView = false;
        }
        journeyContext.lastOutput = "";
        if (!journeyContext.inspectionStep && !journeyContext.userChoseView && journeyContext.value.state.stage==="changes" && hasChanges) await journeyContext.showView("Changes");
        else if (!journeyContext.currentView && journeyContext.value.state.stage==="baseline" && !journeyContext.value.executions.length) {
          try {
            await journeyContext.showView("Files");
          } catch (error) {
            notice(error.message,true);
            await journeyContext.showView("Output");
          }
        } else if (!journeyContext.currentView ||
          (!journeyContext.inspectionStep && !journeyContext.userChoseView && ["analyzing","proposing","baseline_running","testing","packaging","complete"].includes(journeyContext.value.state.stage)))
          await journeyContext.showView("Output");
      }
      if (journeyContext.stopped) return;
      const renderKey = [journeyContext.value.decision_hash, journeyContext.value.proposal?.record_id, journeyContext.value.comparison_baseline, journeyContext.value.active, journeyContext.value.correction_available, journeyContext.value.attempts_remaining, journeyContext.value.state.run?.status, journeyContext.value.file_comparison?.record,journeyContext.value.original_recheck?.result_id,journeyContext.value.original_recheck?.submitted].join("/");
      if (!journeyContext.inspectionStep && renderKey !== journeyContext.lastDecision) {
        journeyContext.renderDecision();
        journeyContext.lastDecision = renderKey;
      }
      tickPhaseClock();
      journeyContext.updateShelfFooter();
      if (journeyContext.currentView === "History") journeyContext.drawHistory();
      if (journeyContext.currentView === "Output") journeyContext.drawOutput(previous);
      journeyContext.onUpdate(journeyContext.value,journeyContext.pairs);
      if (
        !journeyContext.currentView ||
        (journeyContext.currentView === "Files" && journeyContext.sourceRevision !== journeyContext.value.candidate_revision)
      )
        await journeyContext.showView("Files");
      if (journeyContext.savedReading) {
        const saved = journeyContext.savedReading;
        journeyContext.savedReading = null;
        await journeyContext.restoreReading(saved);
      }
      refreshFailures = 0;
      nextPoll = 0;
      if (!syncError.hidden) syncError.hidden = true;
    } catch (e) {
      refreshFailures++;
      nextPoll = Date.now() + Math.min(30000, 2200 * 2 ** Math.min(refreshFailures, 4));
      if (syncError.hidden) syncError.hidden = false;
      const message = journeyContext.slot + " · " + e.message;
      if (syncMessage.textContent !== message) syncMessage.textContent = message;
    }
  }
  // how often to ask the server about this run. each answer is about half a megabyte and real work for
  // the server, so poll closely (every 2.2 s) only while something runs. a run waiting for a decision,
  // or finished, can't change by itself: every 8.8 s is enough to catch another window's change. a hidden
  // tab doesn't ask at all and catches up when shown.
  const QUIET_STAGES = new Set(["baseline","changes","tests","complete","attention","paused","canceled"]);
  const QUIET_GAP = 8800;
  // "quiet" = nothing being worked on here or on a remote runner: waiting for a decision, stopped, or done.
  const isQuiet = () => !!journeyContext.value && !journeyContext.value.active && (journeyContext.value.completed || QUIET_STAGES.has(journeyContext.value.state?.stage));
  const due = () => {
    if (document.hidden) return false;
    const now = Date.now();
    if (now < nextPoll) return false;
    return !isQuiet() || now - lastAsked >= QUIET_GAP;
  };
  const wake = () => { lastAsked = 0; if (!document.hidden && Date.now() >= nextPoll && !current) refresh(); };
  document.addEventListener("visibilitychange", wake);
  const nudge = () => { lastAsked = 0; };            // look on the next tick, not twice at once
  addEventListener("portsmith:run-changed", nudge);
  const timer = setInterval(() => { if (!current && due()) refresh(); }, 2200);
  queueMicrotask(()=>refresh(journeyContext.initialValue));
  return {
    nudge,
    get openedProposal() { return openedProposal; },
    set openedProposal(value) { openedProposal = value; },
    refresh,
    timer,
    wake,
  };
}
