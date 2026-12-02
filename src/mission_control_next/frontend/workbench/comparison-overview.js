/* Renders Workbench's provider comparison and per-run evidence. */
import { commonField, outputField } from "./check-observations.js";
import { checkPairs } from "./check-tracks.js";
import { icon } from "../shared/icons.js";
import { duration, usageReadings } from "./run-usage.js";
import { button, el } from "../shared/ui.js";
import { progressFor } from "./workbench-view.js";
import { openTerminalReplay } from "./terminal-replay.js";

const runNames = ["Primary", "Comparison"];
const views = new Map([["overview","Overview"],["primary","Primary run"],["comparison","Comparison run"],["split","Side by side"]]);

function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

export function comparisonResult(checks, runs) {
  const allNames = new Set(checks.flatMap(rows=>rows.map(row=>row.name)));
  const matched = allNames.size && checks.every(rows=>new Set(rows.map(row=>row.name)).size===allNames.size && rows.every(row=>row.status==="matched"));
  if (matched) return {tone:"matched", title:"Both runs matched all "+allNames.size+(allNames.size===1?" check":" checks")};
  const differing = new Set(checks.flatMap(rows=>rows.filter(row=>row.status==="different").map(row=>row.name)));
  if (differing.size) return {tone:"different",title:differing.size+(differing.size===1?" check differs":" checks differ")+" from baseline"};
  if (runs.every(run=>run.completed && run.target_decision==="skip_tests") && checks.every(rows=>rows.every(row=>!row.target))) {
    return {tone:"open",title:"Both runs skipped target checks"};
  }
  const canceled=runs.findIndex(run=>run.state.stage==="canceled");
  if (canceled!==-1) return {tone:"open",title:runNames[canceled]+" run was canceled"};
  const paused=runs.findIndex(run=>run.state.stage==="paused");
  if (paused!==-1) return {tone:"open",title:runNames[paused]+" run is paused"};
  const review=runs.findIndex(run=>!run.completed && progressFor(run).some(step=>step.current && step.status==="Needs your review"));
  if (review!==-1) return {tone:"open",title:runNames[review]+" run needs your review"};
  return {tone:"open",title:runs.every(run=>run.completed) ? "Verification is incomplete" : "Run comparison in progress"};
}

function durationDifference(runs) {
  const [a,b] = runs.map(run=>run.run_metrics);
  if (![a,b].every(metrics=>metrics?.ended_at && Number.isFinite(metrics.elapsed_seconds))) return "";
  const delta = Math.round(b.elapsed_seconds)-Math.round(a.elapsed_seconds);
  if (!delta) return "Both runs took the same amount of time.";
  return (delta<0?"The comparison":"The primary")+" run took "+duration(Math.abs(delta))+" less overall.";
}

function makeTable(className, label) {
  const table = el("table",null,className);
  table.setAttribute("aria-label",label);
  const head = table.createTHead().insertRow();
  return {table,head,body:table.createTBody()};
}

function column(row, text, scope="col") {
  const th=el("th",text);
  th.scope=scope;
  row.append(th);
  return th;
}

export function createComparisonOverview(root, layout, {toolbar, notes, profiles, envName, openUsage, openChecks, onPaneChange, openReview}) {
  const navigation=el("div",null,"comparison-panes");
  navigation.setAttribute("role","group");
  navigation.setAttribute("aria-label","Comparison view");
  const timing = el("div", null, "comparison-timing");
  const bars = el("span", null, "timing-bars");
  bars.setAttribute("aria-hidden", "true");
  const barsByRun = runNames.map(() => el("i"));
  bars.append(...barsByRun);
  const timingLabel = el("span");
  timing.append(bars, timingLabel);
  timing.hidden = true;
  const replay = button(null, openTerminalReplay, "quiet replay-launch");
  replay.append(icon("refresh"), el("span", "Pulse replay"));
  replay.setAttribute("aria-label", "Replay terminal pulses");
  replay.setAttribute("aria-haspopup", "dialog");
  replay.title = "Replay terminal pulses";
  notes.append(timing);
  toolbar.prepend(navigation, replay);

  const sheet=el("div",null,"comparison-sheet");
  const hero = el("header", null, "comparison-verdict");
  const marker = el("span", null, "verdict-mark");
  const summary = el("section", null, "overview-decision");
  const heading = el("h2"), subhead = el("p");
  const file = el("code", null, "overview-file");
  const owner = el("p", null, "overview-owner");
  let reviewIndex = -1;
  const review = button("Review change", () => {
    selectPane(reviewIndex === 0 ? "primary" : "comparison");
    openReview(reviewIndex);
  }, "primary");
  review.append(icon("arrow"));
  const headline = el("div", null, "verdict-headline");
  headline.append(marker, heading);
  summary.append(headline, file, owner, subhead, review);
  const outcomes = el("div", null, "verdict-runs");
  const runOutputs = runNames.map((name, i) => {
    const control = button("", () => selectPane(i ? "comparison" : "primary"), "verdict-run quiet");
    const label = el("span", name + " run", "verdict-run-name");
    control.dataset.lane = i ? "comparison" : "primary";
    const count = el("span",null,"verdict-count"), model = el("strong",null,"verdict-model");
    const figure = el("b"), totalLabel = el("span", null, "verdict-total"), countLabel = el("span");
    count.append(figure, totalLabel, countLabel);
    const effort = el("small",null,"verdict-effort");
    const track = el("span", null, "verdict-run-track");
    track.setAttribute("aria-hidden", "true");
    const bands = ["matched", "different", "open"].map(status => {
      const band = el("i");
      band.dataset.outcome = status;
      track.append(band);
      return band;
    });
    control.append(label, icon("arrow"), count, model, effort, track);
    outcomes.append(control);
    return {control, figure, totalLabel, countLabel, model, effort, bands, track};
  });
  hero.append(summary, outcomes);

  const board=el("div",null,"comparison-board");
  const metricsPanel=el("section",null,"comparison-panel");
  const metricsHeader=el("header",null,"report-section-head");
  const metricsTitle = el("h3","Run measurements");
  metricsTitle.prepend(icon("operations"));
  metricsHeader.append(metricsTitle,el("p","Total time includes queues and time spent in review.","report-context"));
  metricsPanel.append(metricsHeader);
  const metrics=makeTable("comparison-measures","Measurements by run");
  column(metrics.head,"Metric");
  const identities=runNames.map((name,index)=>{
    const th=column(metrics.head,"");
    th.dataset.lane=index ? "comparison" : "primary";
    const usage=button(name,opener=>openUsage(index,opener),"comparison-usage");
    usage.setAttribute("aria-label","View usage for "+name.toLowerCase()+" run");
    usage.append(icon("arrow"));
    th.append(usage);
    return usage;
  });
  const measurements=["Work time","Total time","Repair attempts","Model tokens","Est. token cost · USD","Run status"].map(label=>{
    const row=metrics.body.insertRow();
    column(row,label,"row");
    return runNames.map(()=>row.insertCell());
  });
  const costOutputs = measurements[4].map((cell, index) => {
    cell.parentElement.classList.add("token-cost-row");
    const value = el("strong"), detail = el("small");
    const control = button("", opener => openUsage(index, opener), "cost-inspect quiet");
    control.append(value, icon("chevron"));
    cell.append(control, detail);
    return {control, value, detail};
  });
  const lengths=measurements[1].map(cell=>{
    const value=el("span"),track=el("span",null,"duration-track"),bar=el("i");
    track.setAttribute("aria-hidden","true");
    track.append(bar);cell.append(value,track);
    return {value,track,bar};
  });
  metricsPanel.append(metrics.table);

  const checksPanel=el("section",null,"comparison-panel");
  const checksHeader=el("header",null,"report-section-head");
  const checkHead=el("div",null,"comparison-section-title"), checkTitle=el("h3","Target checks");
  const checkTitleText = el("span","Target checks");
  checkTitle.replaceChildren(icon("check"), checkTitleText);
  const contextLine=el("p",null,"report-context");
  const targetName=el("span"), fieldName=el("code");
  contextLine.append(targetName,fieldName);
  checksHeader.append(checkHead,contextLine);
  const inspect=button("Inspect checks",openChecks,"comparison-checks");
  inspect.append(icon("arrow"));checkHead.append(checkTitle,inspect);
  const checkTable=makeTable("comparison-checks-table","Target outputs by run");
  column(checkTable.head,"Check");
  const originalColumn=column(checkTable.head,"Baseline");
  originalColumn.dataset.baseline = "";
  runNames.forEach((label,i)=>{ column(checkTable.head,label).dataset.lane = i ? "comparison" : "primary"; });
  const checkNote=el("p",null,"comparison-note");
  const pendingList = el("ul", null, "pending-inventory");
  pendingList.setAttribute("aria-label", "Checks pending in both runs");
  checksPanel.append(checksHeader, pendingList, checkTable.table, checkNote);
  board.append(checksPanel,metricsPanel);
  sheet.append(hero,board);
  const baseline = el("div", null, "pair-baseline");
  const baselineName = el("strong", "Shared original baseline"), baselineFact = el("span");
  baseline.append(baselineName, baselineFact);
  baseline.hidden = true;
  root.append(baseline, sheet);

  const picker = el("div", null, "split-run-picker");
  picker.setAttribute("role", "group");
  picker.setAttribute("aria-label", "Visible run");
  const lanes = ["primary", "comparison"];
  const laneModels = lanes.map((lane, i) => {
    const control = el("button");
    control.type = "button";
    control.setAttribute("aria-controls", i ? "claude-shell" : "codex-shell");
    const model = el("strong");
    control.append(el("span", runNames[i] + " run"), model);
    control.setAttribute("aria-pressed", String(i === 0));
    control.onclick = () => {
      layout.dataset.mobileLane = lane;
      for (const sibling of picker.children)
        sibling.setAttribute("aria-pressed", String(sibling === control));
    };
    picker.append(control);
    return model;
  });
  layout.dataset.mobileLane = lanes[0];
  layout.before(picker);
  let selected=new URL(location.href).searchParams.get("pane") || "overview";
  if (!views.has(selected)) selected="overview";
  const buttons=new Map();
  function drawView() {
    const view=selected;
    root.dataset.view=view;
    layout.dataset.activeRun=view;
    toolbar.dataset.view=view;
    replay.hidden=view !== "split";
    sheet.hidden=view!=="overview";
    if (view === "overview") checksPanel.append(baseline);
    else if (view === "split") notes.append(baseline);
    else root.prepend(baseline);
    for (const [key,control] of buttons) {
      control.setAttribute("aria-pressed",String(key===view));
    }
  }
  function selectPane(view) {
    selected = views.has(view) ? view : "overview";
    drawView();
    onPaneChange(selected);
  }
  for (const [view,label] of views) {
    const control=el("button",label);
    control.dataset.pane = view;
    if (view==="primary" || view==="comparison") {
      control.textContent=view==="primary"?"Primary":"Comparison";
      control.append(el("span"," run","pane-suffix"));
      control.setAttribute("aria-label",label);
    }
    control.type="button";
    control.setAttribute("aria-controls",{overview:"comparison-sheet",primary:"codex-shell",comparison:"claude-shell",split:"journey-layout"}[view]);
    control.onclick=()=>selectPane(view);
    navigation.append(control);buttons.set(view,control);
  }
  sheet.id="comparison-sheet";
  sheet.tabIndex=0;
  sheet.setAttribute("role","region");
  sheet.setAttribute("aria-label","Comparison report");
  drawView();

  let previousChecks="";
  function update(runs, knownChecks) {
    const checks=runs.map((run,i)=>knownChecks[i] || checkPairs(run));
    const [left, right] = runs;
    root.toggleAttribute("data-both-complete", left.completed && right.completed);
    const originalRun = run => run.executions?.filter(record => record.document.label === "Original baseline").at(-1)?.document.run?.id;
    const receipt = originalRun(left);
    const imported = left.imported_baseline?.sha256;
    const skipped = left.original_decision === "baseline_skip" && right.original_decision === "baseline_skip";
    const sameSource = receipt && receipt === originalRun(right);
    const sameImport = imported && imported === right.imported_baseline?.sha256;
    const related = right.root.document.comparison_parent === left.id && left.plan.original === right.plan.original;
    baseline.hidden = !(related && (sameSource || sameImport || skipped));
    if (!baseline.hidden) {
      const outcome = left.recorded_outcome;
      const count = outcome?.original_count ?? checks[0].filter(row => row.original).length;
      const passed = outcome?.original_passed ?? checks[0].filter(row => row.original === "Passed").length;
      const status = skipped ? "Skipped" : count > 0 && Number.isInteger(passed)
        ? passed + "/" + count + " checks passed" : "Recorded";
      setText(baselineName, "Shared original baseline · " + envName(left.plan.original));
      setText(baselineFact, [status, sameSource ? "Run " + receipt : sameImport ? "Imported evidence" : ""].filter(Boolean).join(" · "));
    }
    const result=comparisonResult(checks,runs);
    const target = left.root.document.target;
    targetName.hidden = !profiles[target] || right.root.document.target !== target;
    setText(targetName,targetName.hidden ? "" : envName(target));
    reviewIndex = runs.findIndex(run => run.state.stage === "changes" &&
      run.proposal?.response?.decision === "patch" && run.proposal.hunks?.length);
    const pending = runs[reviewIndex];
    const tone = pending ? "review" : result.tone;
    if (hero.dataset.tone !== tone) {
      hero.dataset.tone = tone;
      marker.replaceChildren(icon(tone === "matched" ? "check" : tone === "different" ? "diff" : "history"));
    }
    file.hidden = owner.hidden = review.hidden = !pending;
    if (pending) {
      const hunks = pending.proposal.hunks;
      const paths = [...new Set(hunks.map(hunk => hunk.path))];
      setText(heading, hunks.length === 1 ? "Review one proposed change" : "Review " + hunks.length + " proposed changes");
      setText(file, paths.length === 1 ? paths[0].split("/").pop() : paths.length + " files");
      file.title = paths.join(", ");
      const model = pending.provider_model || pending.selected_model || pending.selected_provider;
      setText(owner, runNames[reviewIndex] + " run · " + model);
    } else setText(heading, result.title);
    const bothModel=runs[0].provider_model && runs[0].provider_model===runs[1].provider_model;
    const difference = durationDifference(runs);
    const context=[bothModel && "Both runs used "+runs[0].provider_model+".", difference].filter(Boolean).join(" ");
    subhead.hidden=!context;setText(subhead,context);

    const seconds=runs.map(run=>run.run_metrics?.elapsed_seconds);
    const chartReady=runs.every((run,i)=>run.run_metrics?.ended_at && Number.isFinite(seconds[i])) && Math.max(...seconds)>0;
    timing.hidden = !difference;
    timing.title = "Total time includes queue and review time.";
    setText(timingLabel, difference);
    bars.hidden = !chartReady;
    if (chartReady) barsByRun.forEach((bar,i) => { bar.style.width = 100 * seconds[i] / Math.max(...seconds) + "%"; });
    runs.forEach((run,i)=>{
      const identity=identities[i], data=run.run_metrics;
      const reported=run.provider_model, requested=run.selected_model;
      const model=reported || requested || (run.selected_provider==="claude"?"Claude":"Codex");
      setText(runOutputs[i].model,model);
      runOutputs[i].effort.hidden = !run.selected_effort;
      setText(runOutputs[i].effort,run.selected_effort ? run.selected_effort+" effort" : "");
      runOutputs[i].model.title = reported ? "Reported model" : !requested ? "Provider" : run.attempts?.length ? "Requested model" : "The model the first request would use";
      setText(laneModels[i], model);
      identity.disabled=!data;
      const counts = [0, 0, 0];
      for (const row of checks[i]) {
        const index = row.status === "matched" ? 0 : row.status === "different" ? 1 : 2;
        counts[index]++;
      }
      const [matched, different] = counts;
      const total = checks[i].length;
      const count = different || matched;
      setText(runOutputs[i].figure, count ? String(count) : "");
      const countLabel = count ? (different ? "differ" : "matched") :
        total && run.target_decision !== "skip_tests" && !run.completed ? "Awaiting results" : "No comparison";
      setText(runOutputs[i].totalLabel, count ? "/ " + total : "");
      setText(runOutputs[i].countLabel, countLabel);
      const resultLabel = count ? count + " of " + total + " " + countLabel : countLabel;
      runOutputs[i].control.setAttribute("aria-label", runNames[i] + " run · " + resultLabel + " · " + model +
        (run.selected_effort ? " · " + run.selected_effort + " effort" : ""));
      const track = runOutputs[i].track;
      track.toggleAttribute("data-segmented", total > 1 && total <= 16);
      track.style.setProperty("--checks", String(total || 1));
      runOutputs[i].bands.forEach((band, index) => {
        const share = total ? counts[index] / total : 0;
        band.style.width = share * 100 + "%";
      });
      const {time,work,attempts,tokens,cost}=usageReadings(data);
      setText(measurements[0][i],work || "—");
      setText(lengths[i].value,time);
      lengths[i].track.hidden=!chartReady;
      if (chartReady) lengths[i].bar.style.width=(100*seconds[i]/Math.max(...seconds))+"%";
      setText(measurements[2][i],attempts);
      setText(measurements[3][i],tokens);
      const output = costOutputs[i];
      setText(output.value, cost.text);
      setText(output.detail, cost.detail);
      output.detail.hidden = !cost.detail;
      output.control.disabled = !data;
      output.control.setAttribute("aria-label", runNames[i] + " run estimated token cost, " + cost.text +
        (cost.detail ? ", " + cost.detail : "") + ". View run usage");
      const current=progressFor(run).find(step=>step.current);
      const explicitStatus={paused:"Paused",canceled:"Canceled"}[run.state.stage];
      const status=explicitStatus || (run.completed?"Completed":current?current.label+" · "+current.status:run.state.stage.replaceAll("_"," "));
      setText(measurements[5][i],status);
      measurements[5][i].toggleAttribute("data-completed",status === "Completed");
    });

    const maps=checks.map(rows=>new Map(rows.map(row=>[row.name,row])));
    const names=[...new Set(maps.flatMap(map=>[...map.keys()]))];
    const priority=name=>maps.some(map=>map.get(name)?.status==="different")?0:maps.some(map=>map.get(name)?.status!=="matched")?1:2;
    names.sort((a,b)=>priority(a)-priority(b));
    const fields=checks.map(rows=>commonField(rows,"target"));
    const field=fields[0] && fields[0]===fields[1] ? fields[0] : "";
    fieldName.hidden = !field;
    setText(fieldName,field);
    contextLine.hidden = targetName.hidden && fieldName.hidden;
    const allPending = names.length && runs.every((run, i) => !run.completed && run.target_decision !== "skip_tests" &&
      names.every(name => maps[i].has(name) && !maps[i].get(name).target && !maps[i].get(name).targetOutput && maps[i].get(name).status === "open"));
    setText(checkTitleText, allPending ? "Target checks · " + names.length + " pending" : "Target checks");
    const sharedBaseline = !baseline.hidden && !skipped;
    originalColumn.hidden = !sharedBaseline;
    const baselineReading = name => {
      const values = [...new Set(maps.map(map => map.get(name)?.originalOutput).filter(Boolean))];
      if (values.length === 1) {
        const pair = outputField(values[0]);
        return field && pair?.[1] === field ? pair[2] : values[0];
      }
      if (values.length > 1) return "—";
      return maps[0].get(name)?.original || maps[1].get(name)?.original || "—";
    };
    const visible=names.slice(0,6).map(name=>[name,...maps.map((map,i)=>{
      const row=map.get(name);
      if (!row) return ["Absent","open"];
      const pair=outputField(row.targetOutput);
      const fallback=row.target || (runs[i].target_decision==="skip_tests"?"Skipped":runs[i].completed?"No result":"Pending");
      return [field && pair ? pair[2] : row.targetOutput || fallback,row.status];
    })]);
    const baselineValues=sharedBaseline ? visible.map(([name])=>baselineReading(name)) : [];
    const key=JSON.stringify([visible, baselineValues, field, allPending, names.length]);
    if (previousChecks!==key) {
      previousChecks=key;checkTable.body.replaceChildren();
      pendingList.replaceChildren();
      if (allPending) {
        for (const name of names) pendingList.append(el("li", name));
      }
      for (const [index, [name,...values]] of visible.entries()) {
        const tr=checkTable.body.insertRow(), test=column(tr,"","row");
        const same = values.every(([,status]) => status === "matched");
        const differs = values.some(([,status]) => status === "different");
        const checkName = el("span", null, "overview-check-name");
        if (same || differs) checkName.append(icon(same ? "check" : "diff"));
        checkName.append(el("code", name));
        test.append(checkName);
        if (sharedBaseline) tr.insertCell().textContent=baselineValues[index];
        if (differs) tr.dataset.different="";
        for (const [text,status] of values) {
          const cell=tr.insertCell(), value=el("span",text);
          cell.dataset.outcome=status;
          value.title=text;cell.append(value);
          if (status==="different") {
            const base=baselineValues[index];
            const delta=Number(text)-Number(base);
            const exact=field && /^-?\d+$/.test(base ?? "") && /^-?\d+$/.test(text) &&
              [Number(base),Number(text),delta].every(Number.isSafeInteger) && delta!==0;
            const label=exact ? (delta>0?"+":"")+delta+" from baseline" : "Different";
            cell.append(el("small",label));
          }
        }
      }
    }
    pendingList.hidden = !allPending;
    checkTable.table.hidden=!names.length || Boolean(allPending);
    const note=!allPending && names.length>visible.length ? "Showing "+visible.length+" of "+names.length+" checks" : "";
    checkNote.hidden=Boolean(names.length && !note);
    setText(checkNote,names.length?note:"No individual check results recorded yet.");
  }
  return {update,selectPane};
}
