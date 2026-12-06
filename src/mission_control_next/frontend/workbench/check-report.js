/* Opens Workbench's check report with recorded cases and evidence links. */
import { commonField, outputField } from "./check-observations.js";
import { evidenceDialog } from "./evidence-dialog.js";
import { checkPairs, checkSummary, targetCheckFailed, comparisonWords, LINE_ENDINGS_NOTE, byItselfNote, TEST_TIMES_NOTE, sourceFolderNote, valgrindLinesNote, PROGRAM_SUFFIX_NOTE } from "./check-tracks.js";
import { icon } from "../shared/icons.js";
import { el, link } from "../shared/ui.js";

function comparisonLabel(row) {
  // The same words as the Checks view gives a check that has something to say for itself.
  const words = comparisonWords(row);
  if (words) return words;
  if (row?.status === "matched") return "Matched";
  if (row?.status === "different") return "Different";
  return "Not compared";
}

function runColumn(run, title, platformName) {
  const rows = checkPairs(run);
  return {
    run, title, rows: new Map(rows.map(row => [row.name, row])),
    original: platformName(run.plan.original), target: platformName(run.root.document.target),
    summary: checkSummary(rows).title,
  };
}

function reading(column, row, side) {
  if (!row) return "Not in this run";
  if (row[side]) return row[side];
  const run = column.run;
  if (side === "original" && run.original_decision === "baseline_skip") return "Skipped";
  if (side === "target" && run.target_decision === "skip_tests") return "Skipped";
  return run.completed ? "No result" : "Pending";
}

function valueCell(column, row, side, compared, field) {
  const cell = el("td");
  const status = reading(column,row,side);
  const output = row?.[side+"Output"];
  const pair = outputField(output);
  const preview = el("span",pair ? pair[2] : output || status,"report-value");
  cell.append(preview);
  if (pair && !field) cell.append(el("small",pair[1],"report-unit"));
  if (compared) cell.append(el("small",row ? comparisonLabel(row) : "Not compared","report-outcome"));
  cell.dataset.side = side;
  if (side === "target") {
    cell.dataset.outcome = row?.status || "open";
    cell.toggleAttribute("data-failed", targetCheckFailed(row));
  }
  return cell;
}

function outputPair(column, row, comparison) {
  const group = el("section",null,"report-observations");
  if (comparison) group.append(el("h4",column.title));
  if (!row) {
    group.append(el("p","This check was not part of this run."));
    return group;
  }
  const sharedInput = row.originalInput && row.originalInput === row.targetInput;
  if (sharedInput) {
    const input = el("p",null,"report-input");
    input.append(el("span","Input"),el("code",row.input));group.append(input);
  }
  const values = el("dl",null,"report-outputs");
  for (const side of ["original","target"]) {
    const fallback = reading(column,row,side);
    const item = el("div"), label = el("dt",(side === "original" ? "Original" : "Target")+" · "+column[side]);
    const value = el("dd"), recorded = row[side+"Output"];
    if (!sharedInput && row[side+"Input"]) {
      const input = el("p",null,"report-input");
      input.append(el("span","Input"),el("code",row[side+"Input"]));value.append(input);
    }
    if (recorded) {
      value.append(el("pre",recorded));
      if (row[side]) value.append(el("small",row[side].split(" · ")[0]));
    } else value.append(el("span",fallback));
    item.toggleAttribute("data-discrepancy", side === "target" && (row.status === "different" || targetCheckFailed(row)));
    item.append(label,value);values.append(item);
  }
  group.append(values);
  if (row.lineEndings) group.append(el("p", LINE_ENDINGS_NOTE));
  if (row.byItself) group.append(el("p", byItselfNote(row)));
  if (row.testTimes) group.append(el("p", TEST_TIMES_NOTE));
  if (row.sourceFolder) group.append(el("p", sourceFolderNote(row)));
  if (row.valgrindLines) group.append(el("p", valgrindLinesNote(row)));
  if (row.programSuffix) group.append(el("p", PROGRAM_SUFFIX_NOTE));
  return group;
}

function reportSearch(modal, table, entries, failedOnly) {
  const toolbar = el("div", null, "report-tools");
  toolbar.setAttribute("role","search");
  toolbar.setAttribute("aria-label","Filter check results");
  const field = el("label",null,"report-search");
  const search = el("input");
  search.type = "search";
  search.placeholder = "Find a check, input or output";
  search.setAttribute("aria-label","Find a check, input or output");
  field.append(icon("search"),search);
  toolbar.append(field);

  const outcomes = el("select");
  outcomes.setAttribute("aria-label","Filter checks by outcome");
  outcomes.add(new Option("All outcomes",""));
  for (const [key,label] of [["different","Different"],["open","Not compared"],["matched","Matched"]]) {
    if (entries.some(entry => entry.states.includes(key))) outcomes.add(new Option(label,key));
  }
  if (entries.some(entry => entry.failed)) outcomes.add(new Option("Failed target checks", "failed"));
  if (outcomes.options.length > 2 || failedOnly) toolbar.append(outcomes);
  if (failedOnly) outcomes.value = "failed";

  const feedback = el("div",null,"report-feedback");
  const count = el("span");
  count.setAttribute("role","status");
  const reset = el("button","Clear filters","report-reset");
  reset.type = "button";
  reset.onclick = () => {
    search.value = "";
    outcomes.value = "";
    apply();
    search.focus();
  };
  feedback.append(count,reset);
  const empty = el("p","No checks match these filters.","report-empty");
  function apply() {
    const query = search.value.trim().toLowerCase();
    let shown = 0;
    for (const entry of entries) {
      const matchesOutcome = outcomes.value === "failed" ? entry.failed : !outcomes.value || entry.states.includes(outcomes.value);
      const visible = entry.text.includes(query) && matchesOutcome;
      entry.data.hidden = !visible;
      entry.detail.hidden = !visible || entry.control.getAttribute("aria-expanded") !== "true";
      if (visible) shown++;
    }
    if (failedOnly) modal.dialog.querySelector("h2").textContent = outcomes.value === "failed" ? "Failed checks" : "Check results";
    feedback.hidden = !query && (!outcomes.value || (failedOnly && outcomes.value === "failed"));
    count.textContent = shown + " of " + entries.length + (entries.length === 1 ? " check" : " checks");
    table.hidden = shown === 0;
    empty.hidden = shown > 0;
  }
  search.oninput = outcomes.onchange = apply;
  apply();
  const readings = el("div", null, "report-readings");
  readings.tabIndex = 0;
  readings.setAttribute("role", "region");
  readings.setAttribute("aria-label", "Check readings");
  readings.append(table, empty);
  modal.body.append(toolbar, feedback, readings);
}

export function openCheckReport(opener, runs, platformName, {failedOnly = false} = {}) {
  const comparing = runs.length === 2;
  const columns = runs.map((run,index) => runColumn(run,index === 0 ? "Primary" : "Comparison",platformName));
  const first = columns[0], names = new Set(columns.flatMap(column => [...column.rows.keys()]));
  const focusFailures = failedOnly && !comparing && [...first.rows.values()].some(targetCheckFailed);
  const title = comparing ? "Compare check results" : focusFailures ? "Failed checks" : "Check results";
  const modal = evidenceDialog(title, opener, "check-report", focusFailures ? "diff" : "check",
    comparing && columns.some(col => col.original !== first.original || col.target !== first.target) ? "" : first.original + " → " + first.target);
  const allMatched = names.size > 0 && columns.every(column =>
    column.rows.size === names.size && [...column.rows.values()].every(row=>row.status==="matched"));
  const summary = el("div",null,"report-overview");
  for (const col of columns) {
    const item = el("div");
    const identity = col.run.provider_model || col.run.selected_model || col.run.selected_provider;
    const model = [comparing && col.title, identity, col.run.selected_effort && col.run.selected_effort+" effort"].filter(Boolean);
    const label = el("span",model.join(" · ") || col.original+" → "+col.target);
    // A run built without the sanitizer says so wherever its results are read.
    if (col.run.sanitizer_off) {
      label.append(" · Sanitizer off");
      label.title = "Built and tested without the sanitizer, at the person's choice.";
    }
    const rows = [...col.rows.values()];
    const skipped = col.run.completed && col.run.target_decision === "skip_tests" && !rows.some(row=>row.target);
    const verdict = skipped ? "Target tests skipped" : col.run.original_decision === "baseline_skip" && !rows.some(row=>row.original) ? "Original baseline skipped"
      : col.run.completed && rows.every(row=>row.status==="open") ? "No comparison recorded" : col.summary;
    const failures = rows.filter(targetCheckFailed).length;
    const result = el("strong", focusFailures ? failures + " of " + rows.filter(row => row.target).length + " target checks failed" : verdict);
    if (!focusFailures && rows.length && rows.every(row=>row.status==="matched")) result.prepend(icon("check"));
    item.append(label,result);
    if (focusFailures || rows.some(row=>row.status==="different")) item.dataset.outcome="different";
    summary.append(item);
  }
  modal.body.append(summary);
  if (!names.size) modal.body.append(el("p","No individual check results are recorded for this run."));
  else {
    const table = el("table",null,"report-table");
    table.setAttribute("aria-label",comparing ? "Check values by run" : "Original and target check values");
    const head = table.createTHead().insertRow();
    const sides = comparing ? columns.map(col=>({column:col,side:"target",title:col.title}))
      : [{column:first,side:"original",title:"Original"},{column:first,side:"target",title:"Target"}];
    const check = el("th","Check");check.scope="col";head.append(check);
    for (const entry of sides) {
      entry.field=commonField(entry.column.rows.values(),entry.side);
      const cell = el("th",entry.title);cell.scope="col";
      cell.append(el("small",entry.column[entry.side],"report-platform"));
      if (entry.field) cell.append(el("small",entry.field,"report-unit"));
      head.append(cell);
    }
    if (sides[0].field && sides[0].field === sides[1].field) {
      const caption = table.createCaption();
      caption.className = "report-shared-field";
      caption.append(el("span","Output field"),el("code",sides[0].field));
    }
    const body = table.createTBody();
    const entries = [];
    let openedDetail = false;
    for (const caseName of names) {
      const rows = columns.map(col=>col.rows.get(caseName));
      const different = rows.some(row=>row?.status==="different");
      const failed = rows.some(targetCheckFailed);
      const data = body.insertRow(), title = el("th"), control = el("button",null,"report-case");
      title.scope="row";control.type="button";
      const name = el("span",caseName);
      control.append(icon("chevron"),name);
      if (!comparing && (!allMatched || focusFailures)) control.append(el("small",focusFailures && failed ? "Failed" : comparisonLabel(rows[0]),"report-outcome"));
      title.append(control);data.append(title);data.dataset.outcome = different ? "different" : rows[0]?.status || "open";
      for (const {column,side,field} of sides)
        data.append(valueCell(column,column.rows.get(caseName),side,comparing && !allMatched,field));
      const detail = body.insertRow(), cell = detail.insertCell();cell.colSpan=3;
      detail.className="report-detail";detail.hidden=true;detail.id=modal.dialog.getAttribute("aria-labelledby")+"-case-"+body.rows.length;
      control.setAttribute("aria-controls",detail.id);
      function show(open) {
        if (open && !cell.childElementCount) columns.forEach((column,index)=>cell.append(outputPair(column,rows[index],comparing)));
        detail.hidden=!open;
        control.setAttribute("aria-expanded",String(open));
      }
      const initial = !openedDetail && (focusFailures ? failed : different);
      show(initial);
      if (initial) openedDetail = true;
      control.onclick=()=>show(detail.hidden);
      const text = [caseName,...rows.flatMap(row => row ? [row.originalInput,row.targetInput,row.originalOutput,row.targetOutput] : [])];
      entries.push({data,detail,control,failed,text:text.filter(Boolean).join("\n").toLowerCase(),
        states:rows.map(row => row?.status || "open")});
    }
    reportSearch(modal,table,entries,focusFailures);
  }
  const footer = el("footer",null,"report-downloads");
  for (const column of columns) {
    const pdf = column.run.state.downloads?.pdf;
    if (!column.run.completed || !pdf) continue;
    const download = link(comparing ? column.title+" report" : "Download report","/api/journey-artifact?assessment=current&id="+encodeURIComponent(pdf));
    download.prepend(icon("download"));footer.append(download);
  }
  if (footer.childElementCount) modal.dialog.append(footer);
}
