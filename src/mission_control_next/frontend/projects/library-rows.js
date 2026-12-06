/* Renders the project and run rows on New Check and Projects. */
import { el, link } from "../shared/ui.js";
import { environmentName } from "../shared/environments.js";

const stages = {
  baseline: "Choose a baseline", baseline_running: "Running baseline", analyzing: "Analyzing source",
  provider_selection: "Choose a provider", proposing: "Preparing repair", changes: "Review proposed changes",
  tests: "Choose target tests", inspecting_candidate: "Inspecting revision", testing: "Running target checks",
  packaging: "Preparing downloads", complete: "Completed", canceled: "Canceled",
  paused: "Paused", attention: "Needs attention",
};
const shortDate = new Intl.DateTimeFormat(undefined, {year:"numeric",month:"short",day:"numeric",hour:"numeric",minute:"2-digit"});
const fullDate = new Intl.DateTimeFormat(undefined, {dateStyle:"full",timeStyle:"long"});

function localTime(iso) {
  const date = new Date(iso);
  if (!iso || Number.isNaN(date.valueOf())) return el("span","Time unavailable","record-time");
  const time = el("time", shortDate.format(date), "record-time");
  time.dateTime = iso;
  time.title = fullDate.format(date);
  time.setAttribute("aria-label", time.title);
  return time;
}
const platform = (id, profiles) => ({ "macos-x64":"macOS x86-64", "linux-riscv64":"Linux RISC-V" })[id] || environmentName(id, profiles);
function route(row, profiles) {
  if (!row.target) return "Target not selected";
  return (row.original && row.original !== "unknown" ? platform(row.original,profiles) : "Original unspecified")
    + " → " + platform(row.target,profiles);
}
export function projectRow(row, section, rows, profiles) {
  const draft = section === "drafts";
  const url = row.journey ? "/journey.html?" + new URLSearchParams({project:row.id,journey:row.journey})
    : draft ? "/?draft=" + row.id : "/workspace.html?project=" + row.id;
  const card = el("article",null,"project-record" + (draft ? " draft-record" : ""));
  const name = link(row.name,url), identity = el("div",null,"record-identity");
  identity.append(name);
  const duplicate = rows.some(other => other.id !== row.id && other.name === row.name
    && other.original === row.original && other.target === row.target
    && (draft || shortDate.format(new Date(other.updated_at)) === shortDate.format(new Date(row.updated_at))));
  if (duplicate) {
    const ref = (draft ? "Draft " : "Project ") + row.id.slice(0,8);
    identity.append(el("small",ref,"record-ref"));
    name.setAttribute("aria-label",row.name + ", " + ref);
  }
  card.append(identity);
  if (draft) {
    const stage = el("span", stages[row.stage] || (row.journey ? "Open workbench" : "Finish setup"), "record-stage");
    stage.dataset.stage = row.stage || (row.journey ? "active" : "setup");
    card.append(stage);
  }
  card.append(el("span",route(row,profiles),"record-route"),localTime(row.updated_at));
  return card;
}

export const ACCEPTED_MARK = " · accepted";
/* Who accepted the difference a finished check had, in the result's own words ("" when nobody did, and for
   a result saved before the run history kept them). */
export function acceptedNote(row) {
  return row.recorded_outcome?.accepted_difference?.said || "";
}
/* The top of a finished check's page in Run history: what it came to, who ran it and when, and, where a
   person accepted a difference, who accepted what. */
export function resultHeading(row) {
  const provider = {codex:"Codex",claude:"Claude"}[row.provider] || row.provider || "Provider unspecified";
  const lines = [el("h2",(row.recorded_outcome?.heading || row.outcome)),el("p",provider+" · "+new Date(row.date).toLocaleString())];
  if (acceptedNote(row)) lines.push(el("p",acceptedNote(row),"accepted-note"));
  return lines;
}
export function outcomeLines(row) {
  const result = row.recorded_outcome || {};
  const count = result.original_count ?? row.original_count;
  const passed = result.original_passed ?? row.original_passed;
  const original = count > 0 ? passed + "/" + count + " passed" : row.original_skipped ? "Skipped" : "No result recorded";
  const status = result.target_status || (row.target_count ? row.target_status : null);
  let target = status || "No result recorded";
  if (result.matched) target = row.target_count ? row.target_count + " matched" : "Matched";
  // The run differed and a person accepted that. Only a result saved with the words for it says so here.
  else if (result.accepted_difference?.short) target = result.accepted_difference.short + ACCEPTED_MARK;
  else if (result.output_comparison?.different?.length) target = "Output differed · " + result.output_comparison.different.join(", ");
  if (status === "Skipped" && row.outcome === "Changes applied · not tested") target = "Skipped · changes accepted, tests not run";
  return {original,target};
}
export function outcomeTracks(row, profiles) {
  const outcome = el("div",null,"record-outcomes");
  const lines = outcomeLines(row);
  for (const [label,id,status] of [["Original",row.original,lines.original],["Target",row.target,lines.target]]) {
    const line = el("div",null,"outcome-track");
    line.append(el("span",label,"track-label"), el("span",platform(id,profiles) || "Unspecified","track-platform"), el("strong",status));
    outcome.append(line);
  }
  return outcome;
}
export function historyRow(row, profiles) {
  const card = el("article",null,"history-record");
  const provider = {codex:"Codex",claude:"Claude"}[row.provider] || row.provider || "Unspecified";
  card.append(link(row.name,"/projects.html?result="+row.id+"#history"),el("span",provider,"record-provider"));
  card.append(outcomeTracks(row,profiles),localTime(row.date));
  return card;
}
