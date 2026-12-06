/* Pairs original and target checks for Workbench outcome displays. */
import {observedCases} from './check-observations.js';
import {shelfList} from './evidence-shelf.js';
import {el} from '../shared/ui.js';
import {namedChecks, targetRuns} from './workbench-view.js';

// A queued attempt may have the same source as an older receipt. Only the
// selected attempt may close a target mark. Shared original receipts keep their identity.
export function checkPairs(value, readCases=namedChecks) {
  const records=value.executions || [], state=value.state;
  const originals=records.filter(r=>r.document.label==='Original baseline' && r.document.authenticated &&
    r.document.source_revision===value.root.revision_id);
  const targets=targetRuns(records,value.candidate_revision).filter(r=>r.document.authenticated &&
    (!r.document.journey_id || r.document.journey_id===value.id));
  const targetRecord=(state.stage==='testing'
    ? targets.find(r=>r.document.run.id===state.run?.id)
    : targets.at(-1));
  const target=targetRecord?.document;
  const proof=target?.comparison, ref=proof?.baseline;
  const base=originals.find(r=>ref && r.id===ref.record && String(r.document.run.id)===String(ref.run_id)) ||
    originals.at(-1);
  const file=value.imported_baseline;
  const bound=ref && (ref.kind==='imported'
    ? Boolean(file && file.record===ref.record && file.sha256===ref.sha256)
    : Boolean(base && ref.record===base.id && String(ref.run_id)===String(base.document.run.id)));
  const original=file?new Map((file.cases||[]).map(c=>[c.name,c.result])):readCases(base?.document);
  const actual=readCases(target), decisions=new Map(), suites=new Map();
  for(const run of [base?.document,target]) for(const [name,suite] of Object.entries(run?.suites || {}))
    suites.set(name,suite.names);
  // Suites of this run whose only difference is the .exe on a test's own program (recorded by the run itself,
  // so a check saved before that was said reads as it did), and the tests in them that it is true of.
  const suffixSuites=new Set(value.program_suffix?.[targetRecord?.id] || []), onlySuffix=new Set();
  // The program is the first word of a test's command, or a program in the build folder that a later word
  // names: the whole word, or what follows its first "=" (as the run itself reads it, journey.py).
  const built='{workspace}/build/';
  const builtWithoutExe=word=>{
    if(typeof word!=='string' || !word.endsWith('.exe'))return word;
    const named=word.startsWith(built)?word:(word.includes('=')?word.slice(word.indexOf('=')+1):'');
    return named.startsWith(built) && named.length>built.length+4 ? word.slice(0,-4) : word;
  };
  const withoutExe=entry=>{
    const command=entry?.command;
    if(!Array.isArray(command) || !command.length)return entry;
    const program=typeof command[0]==='string' && command[0].endsWith('.exe') ? command[0].slice(0,-4) : command[0];
    return {...entry,command:[program,...command.slice(1).map(builtWithoutExe)]};
  };
  if(bound)for(const check of proof.checks || []){
    if(!check.expected?.names){
      if(check.output_available!==false || !check.inventory_matched)
        decisions.set(check.name,check.matched===true?'matched':'different');
      continue;
    }
    const expected=check.expected,observed=check.actual;
    if(!observed){decisions.set(check.name,'different');continue;}
    const positions=new Map(observed.names.map((name,index)=>[name,index]));
    for(const [index,name] of expected.names.entries()){
      const left=original.get(name),right=actual.get(name),targetIndex=positions.get(name);
      const sameCase=targetIndex===index && (check.fields?.inventory===true ||
        JSON.stringify(expected.inventory[index])===JSON.stringify(observed.inventory[targetIndex]));
      if(!sameCase && targetIndex===index && suffixSuites.has(check.name) && left==='Passed' && right==='Passed' &&
        JSON.stringify(withoutExe(expected.inventory[index]))===JSON.stringify(withoutExe(observed.inventory[targetIndex])))
        onlySuffix.add(name);
      if(!sameCase || (left && right && left!==right))decisions.set(name,'different');
      else if(left==='Passed' && right==='Passed')decisions.set(name,'matched');
    }
    for(const name of observed.names)if(!expected.names.includes(name))decisions.set(name,'different');
    // Preserve suite-level differences, such as an abnormal CTest exit with
    // five passing named tests; attribution to a particular case would be false.
    if(check.matched===false && ![...expected.names,...observed.names].some(n=>decisions.get(n)==='different'))
      decisions.set(check.name,'different');
  }
  const outputProof=target?.output_comparison || value.recorded_outcome?.output_comparison;
  for (const name of outputProof?.different || []) decisions.set(name,"different");
  for (const name of outputProof?.missing || []) if(decisions.get(name)!=="different") decisions.delete(name);
  const additional=value.file_comparison;
  if(!bound && additional && additional.journey_id===value.id &&
    additional.candidate_revision===value.candidate_revision && additional.target_record===targetRecord?.id &&
    additional.target_report_sha256===target?.report_sha256 && String(target.run.id)===additional.target_run){
    for(const c of additional.checks || []){
      decisions.set(c.name,c.matched?'matched':'different');
      if(!original.has(c.name))original.set(c.name,'Imported baseline');
    }
  }
  const names=new Set();
  for(const c of value.plan.checks || []){
    if(suites.has(c.name))for(const n of suites.get(c.name))names.add(n);
    else if(c.command?.[0]==='{ctest}' && file?.cases?.length)continue;
    else if(c.command?.[0]==='{ctest}' && value.plan.baseline_cases?.some(row=>row.id.startsWith("ctest:")))
      for(const row of value.plan.baseline_cases.filter(row=>row.id.startsWith("ctest:")))names.add(row.name);
    else names.add(c.name);
  }
  for(const list of [original.keys(),actual.keys(),decisions.keys()])for(const name of list)names.add(name);
  const a=observedCases(base?.document),b=observedCases(target);
  for(const c of file?.cases || [])if(c.stdout || c.stderr)a.set(c.name,{text:c.stdout || c.stderr,input:""});
  // Checks whose output differed from the original only in its line endings (\r\n against \n).
  const endings=new Set(value.line_endings?.[targetRecord?.id] || []);
  // Checks whose output differs only where the original's own second run does (helper v24): [[first, second, target]].
  const byItself=outputProof?.changes_by_itself || {};
  // Checks in which the times Google Test prints for each test differed, and were not compared.
  const testTimes=new Set(outputProof?.test_times || []);
  // Checks that printed the name of the folder the build ran in, which differs by machine and was not compared.
  const sourceFolder=new Set(outputProof?.source_folder || []);
  // Checks that ran under valgrind, whose own report names the machine and was not compared but for its count of errors.
  const valgrindLines=new Set(outputProof?.valgrind_lines || []);
  return [...names].map(name=>({name,original:original.get(name)||null,target:actual.get(name)||null,
    status:decisions.get(name)||'open',
    ...(endings.has(name) && decisions.get(name)==='different' ? {lineEndings:true} : {}),
    ...(byItself[name]?.length && decisions.get(name)!=='different' ? {byItself:byItself[name]} : {}),
    ...(testTimes.has(name) && decisions.get(name)!=='different' ? {testTimes:true} : {}),
    ...(sourceFolder.has(name) ? {sourceFolder:true} : {}),
    ...(valgrindLines.has(name) ? {valgrindLines:true} : {}),
    ...(onlySuffix.has(name) && decisions.get(name)==='different' && !(outputProof?.different || []).includes(name) &&
      !(outputProof?.not_kept || []).includes(name) ? {programSuffix:true} : {}),...(a.has(name) || b.has(name) ? {
      input:b.get(name)?.input || a.get(name)?.input || '',
      originalInput:a.get(name)?.input || '',targetInput:b.get(name)?.input || '',
      originalOutput:a.get(name)?.text || '',targetOutput:b.get(name)?.text || ''}: {})}));
}
export const LINE_ENDINGS_LABEL = "Line endings differ";
export const BY_ITSELF_LABEL = "Matched · part not compared";
export const TEST_TIMES_LABEL = "Matched · times not compared";
export const SOURCE_FOLDER_LABEL = "Matched · folder name not compared";
export const VALGRIND_LINES_LABEL = "Matched · valgrind's report not compared";
const VALGRIND_LINES = "This check ran under valgrind, which prints its own report beside what the program prints. That report names the machine it ran on (the process, the kernel, the processor), so it was not compared, but for its count of errors, which is the same on both machines.";
export const VALGRIND_LINES_NOTE = VALGRIND_LINES + " Everything the program itself printed was compared, and is the same.";
// For a check that counts as different for another reason: valgrind's report is not that reason.
export const VALGRIND_LINES_ASIDE = VALGRIND_LINES + " It is not why this check counts as different.";
export function valgrindLinesNote(row) {
  return row.status === "different" ? VALGRIND_LINES_ASIDE : VALGRIND_LINES_NOTE;
}
const SOURCE_FOLDER = "This check printed the name of the folder the build ran in. That folder is Portsmith's and has a different name on each machine, such as “/tmp/mission-control-project” and “C:\\mission-control-project”, so its name was not compared.";
export const SOURCE_FOLDER_NOTE = SOURCE_FOLDER + " Everything else this check printed was compared, and is the same.";
// For a check that counts as different for another reason: the folder's name is not that reason.
export const SOURCE_FOLDER_ASIDE = SOURCE_FOLDER + " It is not why this check counts as different.";
export function sourceFolderNote(row) {
  return row.status === "different" ? SOURCE_FOLDER_ASIDE : SOURCE_FOLDER_NOTE;
}
export const PROGRAM_SUFFIX_LABEL = "Only the .exe differs";
export const PROGRAM_SUFFIX_NOTE = "Windows adds .exe to the name of this test's own program, so the list of tests is not the same on the two machines. Nothing else about this check differs: it passed on both. The comparison is exact, so it still counts as different.";
// The words beside a check's name. A check that counts as different says why where the run recorded why.
export function comparisonWords(row) {
  if (row?.lineEndings) return LINE_ENDINGS_LABEL;
  if (row?.programSuffix) return PROGRAM_SUFFIX_LABEL;
  if (row?.byItself) return BY_ITSELF_LABEL;
  if (row?.testTimes) return TEST_TIMES_LABEL;
  if (row?.sourceFolder && row.status === "matched") return SOURCE_FOLDER_LABEL;
  if (row?.valgrindLines && row.status === "matched") return VALGRIND_LINES_LABEL;
  return null;
}
export const TEST_TIMES_NOTE = "Google Test prints how long each test took, such as “(12 ms)”. Those times differ from run to run, so they were not compared. Everything else this check printed was compared, and is the same.";
export function byItselfNote(row) {
  const [first, second, target] = row.byItself[0];
  return "Part of what this check prints changes from one run to the next on the original machine itself: “" + first.trim() + "”, then “" + second.trim() + "”. The target printed “" + target.trim() + "”. That part was not compared; everything else is the same.";
}
export const LINE_ENDINGS_NOTE = "Only the line endings differ (\\r\\n against \\n). Everything else about this check is the same. The comparison is exact, so it still counts as different.";
function failedObservation(value) {
  const exit = /^Exit (-?\d+)(?: ·|$)/.exec(value);
  return value === "Failed" || (exit !== null && Number(exit[1]) !== 0);
}
export function targetCheckFailed(row) {
  return failedObservation(row?.target);
}
export function checkSummary(rows){
  const different=rows.filter(r=>r.status==='different').map(r=>r.name);
  const matched=rows.filter(r=>r.status==='matched').length;
  if(different.length)return {title:different.length+(different.length===1?' check differed':' checks differed'),names:different};
  if(matched)return {title:matched+' of '+rows.length+' matched',names:rows.filter(r=>r.status==='matched').map(r=>r.name)};
  return {title:'Awaiting comparison',names:[]};
}
export function runCopy(v,envName,rows) {
  const s=v.state,original=envName(v.plan.original),target=envName(v.root.document.target);
  const originalRun=s.stage==='baseline_running',platform=originalRun?original:target;
  if (s.stage === 'proposing') {
    const owner = (v.selected_provider || v.root.document.provider) === 'claude' ? 'Claude' : 'Codex';
    return {heading:'Preparing a repair',detail:owner+' is reviewing the source and available evidence for '+target+'.'};
  }
  if(originalRun || s.stage==='testing'){
    if(!s.run)return {heading:'Requesting the '+platform+' runner',detail:'Waiting for GitHub to identify the approved run.'};
    if(s.run.status==='requested')return {heading:'GitHub received run '+s.run.id,detail:'Waiting for a '+platform+' runner.'};
    if(s.run?.status==='queued')return {heading:'Queued on GitHub · '+platform,
      detail:'GitHub Actions has run '+s.run.id+'. The '+platform+' runner will build the source and run the approved checks.'};
    if(s.run?.status==='in_progress')return {heading:(originalRun?'Running original checks on ':'Building on ')+platform,
      detail:'GitHub Actions is executing the approved commands. Check results will appear when the runner returns its evidence.'};
    if(s.run?.status==='completed')return {heading:'Collecting results from '+platform,
      detail:'GitHub Actions finished run '+s.run.id+'. Portsmith is checking the returned evidence.'};
  }
  if(v.completed || s.stage==='packaging'){
    if (v.recorded_outcome) {
      const outcome = {...v.recorded_outcome};
      // Saved reports can put the archive sentence before or after the check evidence.
      outcome.detail = outcome.detail?.replace(/(?:^| )The ZIP contains (?:Claude|Codex)[’']s changes\.(?= |$)/u, '').trim();
      if (v.completed && s.changed && v.target_decision === "skip_tests" && v.recorded_outcome.target_status === "Skipped") {
        const {original_count: total, original_passed: passed} = v.recorded_outcome;
        if (total > 0 && Number.isInteger(passed)) {
          const baseline = passed + "/" + total + " checks passed on " + original;
          return {...outcome, heading:baseline + " · " + target + " testing skipped",
            detail:outcome.detail?.replace(baseline + ".", "").trim()};
        }
        const owner = (v.selected_provider || v.root.document.provider) === "claude" ? "Claude" : "Codex";
        return {...outcome, heading:owner + "’s changes accepted · " + target + " tests skipped"};
      }
      return outcome;
    }
    const sum=checkSummary(rows);
    if(sum.names.length){
      const differing=rows.some(r=>r.status==='different');
      return {heading:sum.title+' on '+target,
        detail:(differing?'Different from ':'Matched ')+original+' for '+sum.names.join(', ')+'.'};
    }
    if(v.original_decision==='baseline_skip' && rows.some(r=>r.target))
      return {heading:(v.executions?.filter(r=>r.document.label==='Target tests').at(-1)?.document.passed?'Target checks passed on ':'Target checks recorded on ')+target,detail:'Original comparison skipped. Recorded checks · '+rows.filter(r=>r.target).map(r=>r.name).join(', ')+'.'};
  }
  return null;
}
function observationState(value, skipped) {
  if (!value) return skipped ? "skipped" : "pending";
  if (value === "Passed") return "passed";
  if (failedObservation(value)) return "failed";
  if (value === "Skipped") return "skipped";
  return "recorded";
}

function platformReadout(rows, side, skipped, platform) {
  const column = el("div",null,"platform-readout");
  const title = side === "original" ? "Original" : "Target";
  const recorded = rows.filter(row=>row[side]).length;
  column.dataset.side = side;
  const measure = el("div",null,"readout-count");
  const qualifier = skipped && !recorded ? "skipped" : recorded && rows.every(row=>!row[side] || row[side]==="Passed") ? "passed" : "recorded";
  measure.append(el("strong",String(recorded)), el("span"," / "+rows.length), el("small"," "+qualifier));
  column.append(el("span",title,"readout-label"),el("b",platform || "—","readout-platform"),measure);
  const strip=el("div",null,"observation-strip");
  strip.setAttribute("aria-hidden","true");
  for (const row of rows) {
    const segment=el("i");
    segment.dataset.observation=observationState(row[side],skipped);
    segment.title=row.name+" · "+(row[side] || (skipped ? "Skipped" : "Pending"));
    strip.append(segment);
  }
  column.append(strip);
  return column;
}
export function createCheckDisplay() {
  const panel = el("section", null, "shelf-checks");
  const list = shelfList("Checks"), reader = el("div", null, "check-scroll");
  reader.tabIndex = 0;
  reader.setAttribute("aria-label", "Selected check observations");
  panel.append(list.element, reader);
  let previous = "", selected = "";
  function update(rows, originalSkipped, targetSkipped, originalPlatform, targetPlatform) {
    const signature = JSON.stringify([rows, originalSkipped, targetSkipped, originalPlatform, targetPlatform]);
    if (previous === signature) return;
    previous = signature;
    if (!rows.some(r => r.name === selected)) {
      selected = (rows.find(r => r.status === "different") || rows[0])?.name || "";
    }
    const entries = rows.map(r => ({key:r.name, name:r.name, glyph:r.status === "different" ? "diff" : r.status === "matched" ? "check" : "sensor"}));
    const totals = el("div", null, "result-readouts");
    totals.append(platformReadout(rows, "original", originalSkipped, originalPlatform),
      platformReadout(rows, "target", targetSkipped, targetPlatform));
    function pick(name) {
      selected = name;
      list.set(entries, selected, pick);
      const row = rows.find(r => r.name === name);
      if (!row) {
        reader.replaceChildren(el("p", "No checks are recorded for this run.", "shelf-empty"));
        return;
      }
      const head = el("div", null, "shelf-check-heading");
      head.append(el("h4", row.name), el("span", comparisonWords(row) || {matched:"Matched", different:"Different", open:"Awaiting comparison"}[row.status]));
      head.dataset.state = row.status;
      const values = el("dl", null, "shelf-observations");
      for (const [side, label, skipped] of [["original", "Original", originalSkipped], ["target", "Target", targetSkipped]]) {
        const group = el("div");
        const status = row[side] || (skipped ? "Skipped" : "Pending");
        group.append(el("dt", label + " · " + status));
        const reading = el("dd");
        if (row[side + "Input"]) reading.append(el("small", "Input"), el("pre", row[side + "Input"]));
        reading.append(el("pre", row[side + "Output"] || status));
        group.append(reading);
        values.append(group);
      }
      reader.replaceChildren(head, totals, values);
      if (row.lineEndings) values.after(el("p", LINE_ENDINGS_NOTE));
      if (row.byItself) values.after(el("p", byItselfNote(row)));
      if (row.testTimes) values.after(el("p", TEST_TIMES_NOTE));
      if (row.sourceFolder) values.after(el("p", sourceFolderNote(row)));
      if (row.valgrindLines) values.after(el("p", valgrindLinesNote(row)));
      if (row.programSuffix) values.after(el("p", PROGRAM_SUFFIX_NOTE));
      reader.scrollTop = 0;
    }
    pick(selected);
  }
  return {panel, update};
}
