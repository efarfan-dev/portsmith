/* Handles uploads, platform choices, and check creation on New Check. */
import { projectRow, historyRow } from "../projects/library-rows.js";
import * as api from "../shared/api-client.js";
import { $, el, link, notice, dialog, platforms, run } from "../shared/ui.js";
import { mountShell, rememberProject } from "../shared/app-shell.js";
import { mountEnvironment, platformId, setAnalysisOnly, isAnalysisOnly } from "../shared/environments.js";

import { createCPU } from "../shared/cpu.js";
import { icon } from "../shared/icons.js";

const chip = createCPU();
const examples = [
  {name:"Thermal Drift", glyph:"sensor", description:"C++ sensor monitor · English", file:"thermal-drift-cpp.zip", original:["windows","x86_64"], target:["linux","arm64"]},
  {name:"Shopping Total", glyph:"receipt", description:"C checkout · Spanish", file:"shopping-total.zip", original:["windows","x86_64"], target:["linux","arm64"]},
  // A real library, exactly as its authors publish it. Its fault showed on Windows, so it goes the other way.
  {name:"mio", glyph:"mapped", description:"C++ library · Real bug", file:"mio.zip", original:["linux","x86_64"], target:["windows","x86_64"]},
];
// The example being loaded, and the one whose draft is open: choosing it again makes no second draft.
let exampleLoading = null, exampleOpen = null;
let profiles, draft, generation = 0, uploading = false, opening = false, routeWrites = Promise.resolve();
const route = () => ({original:$("#original").value, target:$("#target").value});
function setPair(original, target) {
  for (const [prefix, value] of Object.entries({original,target}))
    mountEnvironment(prefix, profiles, value);
}
function showPrerequisites() {
  const {original,target} = route();
  chip.setPlatform("Target", target, profiles);
  const partial = $("#original-os").value && !original;
  $("#import-button").disabled = opening || uploading || !draft || !target || !!partial;
  for (const fieldset of document.querySelectorAll(".platform-pair fieldset")) fieldset.disabled=uploading || opening;
  $("#source-file").disabled=opening;
  $("#example-source").disabled=opening;
  $("#upload-area").toggleAttribute("data-loading", uploading);
  $("#choose-caption").textContent = uploading ? "Loading…" : draft ? "Change file" : "Choose file";
  $("#inspect-hint span").textContent = opening ? "Opening the workbench…" : uploading ? "" : !draft ? (target ? "Choose a project to inspect." : $("#inspect-hint").dataset.restingText)
    : !target ? "Choose the target OS and CPU." : partial ? "Choose the original CPU or clear the original OS."
    : isAnalysisOnly(target) ? "Analysis only: no machine runs tests for this target."
    : "";
}
function chooseExample() {
  const {dialog: picker, body} = dialog("Start from an example", {layout: "compact", returnFocus: $("#example-source")});
  picker.classList.add("example-picker");
  body.append(el("p", "Choose a project to create a draft in this workspace."));
  const choices = el("div", null, "example-choices");
  for (const example of examples) {
    const choice = el("button", null, "example-choice");
    choice.type = "button";
    const text = el("span");
    text.append(el("strong", example.name), el("small", example.description));
    choice.dataset.glyph = example.glyph;
    const mark = el("span", null, "example-mark");
    mark.append(icon(example.glyph));
    choice.append(mark, text, icon("arrow"));
    choice.onclick = () => {
      picker.close();
      select(null, example);
    };
    choices.append(choice);
  }
  body.append(choices);
  choices.firstElementChild.focus();
}
function rememberRoute() {
  showPrerequisites();
  if (!draft) return;
  const request = {project:draft.project.id, ...route()};
  routeWrites = routeWrites.catch(()=>{}).then(() => api.action("draft-route",request));
  routeWrites.catch(error => { if (draft?.project.id===request.project) notice(error.message, true); });
}
function showDraft(view) {
  draft = view;
  showPrerequisites();
  const url = new URL(location.href);
  url.searchParams.set("draft", view.project.id);
  history.replaceState(null,"",url);
  rememberProject(view.project.id, view.project.name);
  $("#selected-file").textContent=view.project.name;
  $("#selected-file").title=view.project.name;
  const filename = view.upload.filename;
  const extension = filename.split(".").pop();
  $("#source-format").textContent = view.upload.kind === "zip" ? "ZIP" : extension === "C" ? "C++" : extension.toUpperCase();
  let sourceDetail = filename;
  if (view.project.name === filename) {
    const count = view.upload.kind === "zip" ? view.inspection.file_count : view.inspection.total_bytes;
    const unit = view.upload.kind === "zip" ? "file" : "byte";
    sourceDetail = count.toLocaleString() + " " + unit + (count === 1 ? "" : "s");
  }
  $("#source-filename").textContent = sourceDetail;
  $("#source-filename").title = filename;
  const checks = view.inspection.tests?.declarations?.length ?? 0;
  $("#source-checks strong").textContent = checks;
  $("#source-checks span").textContent = checks === 1 ? "check" : "checks";
  $("#source-checks").hidden = !checks;
  $(".upload-invitation").setAttribute("aria-hidden","true");
  $(".selected-project").hidden=false;
  $("#source-drop").setAttribute("aria-labelledby","selected-file");
  $("#source-drop").classList.add("source-ready");
  $("#source-help").textContent="";
}
/* The open draft can have been deleted, or its check started, in another tab. Then the example is loaded again. */
async function draftStillWaits() {
  try {
    const {drafts}=await api.get("/api/library");
    return drafts.some(item => item.id===draft.project.id && !item.journey);
  } catch {
    return false;   // loading it again says what is wrong
  }
}
async function select(file, example) {
  if (opening || (!file && !example)) return;
  if (example) {
    if (uploading && example.file===exampleLoading) return;
    const asked = generation;
    if (!uploading && example.file===exampleOpen && await draftStillWaits()) return;
    if (opening || asked !== generation) return;   // something else was chosen while we asked
  }
  const ticket = ++generation;
  exampleLoading = example ? example.file : null;
  $("#source-help").textContent="";
  $("#source-help").classList.remove("error");
  $("#source-help").setAttribute("role","status");
  uploading=true;
  showPrerequisites();
  $("#setup-validation").hidden=true;
  try {
    const scope = example
      ? {original:platformId(profiles,...example.original),target:platformId(profiles,...example.target)}
      : route();
    if (example) {
      const response=await fetch("/examples/"+example.file);
      if (!response.ok) throw Error("The example ZIP could not be opened.");
      file=new File([await response.blob()],example.file,{type:"application/zip"});
    }
    if (ticket !== generation) return;
    const view=await api.upload(file,example?.name,{intake:crypto.randomUUID().replaceAll("-",""),...scope});
    if (ticket !== generation) return;
    uploading=false;
    exampleOpen=exampleLoading;
    if (example) setPair(scope.original,scope.target);
    routeWrites=Promise.resolve();
    showDraft(view);
    const next=$("#import-button").disabled ? $("#target-os") : $("#import-button");
    if (document.activeElement===document.body || $("#source-drop").contains(document.activeElement)) next.focus({preventScroll:true});
  } catch (error) {
    if (ticket !== generation) return;
    uploading=false;
    showPrerequisites();
    $("#source-help").classList.add("error");
    $("#source-help").setAttribute("role","alert");
    $("#source-help").textContent=error.message+(draft ? " "+draft.project.name+" is still selected." : "");
  }
}
async function resumeList() {
  const {drafts,history}=await api.get("/api/library");
  const latest=$("#latest-result");
  latest.replaceChildren();
  latest.hidden=!history.length;
  if(history.length) latest.append(el("h2","Latest recorded run"),historyRow(history[0],profiles));
  const list=$("#recent-work");list.replaceChildren();list.hidden=!drafts.length;
  if (!drafts.length) return;
  const unfinished=drafts.filter(item=>!["complete","canceled"].includes(item.stage))
    .sort((a,b)=>Date.parse(b.updated_at)-Date.parse(a.updated_at));
  list.append(el("h2",unfinished.length ? "Resume check" : "Drafts"));
  for (const item of unfinished.slice(0,4)) list.append(projectRow(item,"drafts",drafts,profiles));
  if (!unfinished.length) list.append(el("p","No unfinished checks to resume."));
  if (drafts.length>Math.min(4,unfinished.length)) list.append(link("All drafts","/projects.html#drafts"));
}
async function start(){
  mountShell({mastheadParent:$(".intake-hero")});
  $("#inspect-hint").dataset.restingText = $("#inspect-hint").textContent;
  const processor = $("#intake-processor");
  chip.box.querySelector("img").after($("#intake-signals").content);
  processor.append(chip.box);
  let inView = false;
  function syncChipMotion() {
    processor.toggleAttribute("data-lit", inView && !document.hidden);
  }
  const observer = new IntersectionObserver(([entry]) => {
    inView = entry.isIntersecting;
    syncChipMotion();
  });
  observer.observe(processor);
  document.addEventListener("visibilitychange", syncChipMotion);
  $("#upload-area").prepend(icon("upload"));
  $("#example-source").append(icon("arrow"));
  if(location.hash==="#saved"){location.replace("/projects.html");return;}
  const capabilities=await api.state();
  profiles=capabilities.execution_platforms;
  setAnalysisOnly(capabilities.analysis_only_platforms);
  for(const prefix of ["original","target"]) {
    platforms($("#"+prefix),profiles);
    $("#"+prefix).addEventListener("input",rememberRoute);
  }
  setPair("","");
  showPrerequisites();
  $("#source-file").onchange=e=>{const file=e.target.files[0];e.target.value="";if(file)select(file);};
  $("#example-source").onclick=chooseExample;
  const area=$(".intake-hero");
  area.ondragover=e=>{e.preventDefault();area.classList.add("dragging");};
  area.ondragleave=e=>{if(!area.contains(e.relatedTarget))area.classList.remove("dragging");};
  area.ondrop=e=>{e.preventDefault();area.classList.remove("dragging");
    if(e.dataTransfer.files.length===1)select(e.dataTransfer.files[0]);
    else {
      $("#source-help").classList.add("error");
      $("#source-help").setAttribute("role","alert");
      $("#source-help").textContent="Drop one file at a time: a C or C++ file, or a ZIP of the project.";
    }};
  const id=new URLSearchParams(location.search).get("draft");
  if(id){
    const {drafts}=await api.get("/api/library"),item=drafts.find(p=>p.id===id);
    if(item?.journey){location.replace("/journey.html?"+new URLSearchParams({project:id,journey:item.journey}));return;}
    if(item){setPair(item.original,item.target);showDraft(await api.get("/api/project?id="+id));}
    else {
      const url=new URL(location.href);
      url.searchParams.delete("draft");
      history.replaceState(null,"",url);
      notice("This draft is no longer available. Choose a project to start a new check.",true);
    }
  }
  $("#upload-form").onsubmit=e=>{e.preventDefault();if($("#import-button").disabled)return;run($("#import-button"),async()=>{
    if(!draft)throw Error("Choose a project first.");
    const {original,target}=route();
    if(!target || ($("#original-os").value&&!original)){
      const prefix=!target?"target":"original",field=$("#"+prefix+($("#"+prefix+"-os").value?"-cpu":"-os"));
      $("#setup-validation").textContent="Choose the "+prefix+" "+(field.id.endsWith("cpu")?"CPU.":"operating system.");
      $("#setup-validation").hidden=false;field.focus();return;
    }
    const project=draft.project.id,revision=draft.revision.id;
    opening=true;
    showPrerequisites();
    try {
      await routeWrites;
      const journey=await api.action("journey-start",{project,revision,original,target});
      location.assign("/journey.html?"+new URLSearchParams({project,journey:journey.id}));
    } catch (error) {
      opening=false;
      showPrerequisites();
      throw error;
    }
  });};
  await resumeList();
}
start().catch(error=>notice(error.message,true));
