/* Loads the Projects library, run history, usage, and project actions. */
import { icon } from "../shared/icons.js";
import { createRunUsage } from "../workbench/run-usage.js";
import { environmentName } from "../shared/environments.js";
import { get, action } from "../shared/api-client.js";
import { el, link, notice, button, dialog } from "../shared/ui.js";
import { mountShell } from "../shared/app-shell.js";
import { projectRow, historyRow, outcomeTracks } from "./library-rows.js";
mountShell();
const content=document.querySelector("#library-content");
const tools=document.querySelector("#library-tools");
const search=document.querySelector("#library-search");
const clearSearch=document.querySelector("#clear-search");
const matchCount=document.querySelector("#library-matches");
const clearHistory=document.querySelector("#clear-history");
const pager=document.querySelector("#library-pages");
const previousPage=document.querySelector("#previous-page"), nextPage=document.querySelector("#next-page");
const pageLabel=document.querySelector("#library-page-label");
previousPage.append(icon("chevron"));
nextPage.append(icon("chevron"));
const sectionNames={saved:"saved projects", drafts:"drafts", history:"run history"};
let searchableRows=[];
let pages=[], currentPage=0;
search.value=new URLSearchParams(location.search).get("q") || "";
let profiles, library;
function confirmDelete(section, rows, opener, all = false) {
  const history = section === "history", draft = section === "drafts";
  const label = all ? "Clear " + sectionNames[section] : history ? "Delete run" : draft ? "Delete draft" : "Delete project";
  const modal = dialog(label + "?", {layout:"compact", returnFocus:opener});
  const cancel = button("Cancel", modal.dismiss, "secondary");
  const [row] = rows;
  const visibleLinks = () => [...content.querySelectorAll("article:not([hidden]) a")];
  const position = visibleLinks().findIndex(item => item.closest("article") === opener.closest("article"));
  const counted = rows.length + " " + (history ? "recorded run" : draft ? "draft" : "saved project") + (rows.length === 1 ? "" : "s");
  modal.body.append(el("strong", all ? counted : row.name));
  if (!all) modal.body.append(el("p",row.id.slice(0,8),"record-ref"));
  modal.body.append(el("p", history ? (all ? "Remove all "+rows.length+" entries from Run history?" : "Remove this entry from Run history?")+" Project files and workbench evidence stay available in their projects."
    : all ? "Remove all " + counted + " and their source files from this workspace? This cannot be undone. Completed results stay in Run history."
    : "Remove this " + (draft ? "draft" : "project") + " and its source files from this workspace? Completed results stay in Run history."));
  const remove = button(label, async () => {
    if (history) await action("delete-history", {identifiers:rows.map(item => item.id)});
    else for (const item of all ? rows : [row]) await action(draft ? "delete-draft" : "delete-project", {project:item.id});
    if (!history) document.dispatchEvent(new Event("project-removed"));
    library = await get("/api/library");
    modal.dialog.close();
    render();
    const links = visibleLinks();
    (links[Math.min(position,links.length-1)] || document.querySelector(".library-nav [aria-current]"))?.focus();
    notice(all ? (history ? "Run history" : draft ? "Drafts" : "Saved projects") + " cleared." : row.name + " deleted.");
  }, "delete-confirm");
  const actions = el("div",null,"button-row");
  actions.append(cancel, remove);
  modal.body.append(actions);
  cancel.focus();
}
function renameProject(section, row, opener) {
  const draft = section === "drafts";
  const modal = dialog(draft ? "Rename draft" : "Rename project", {layout:"compact", returnFocus:opener});
  const form = el("form", null, "rename-form");
  const label = el("label", "Name", "rename-label");
  const input = el("input", null, "rename-input");
  input.type = "text";
  input.id = "rename-name";
  input.maxLength = 160;
  input.required = true;
  input.autocomplete = "off";
  input.spellcheck = false;
  input.value = row.name;
  label.htmlFor = input.id;
  const problem = el("p", null, "rename-problem");
  problem.setAttribute("role", "alert");
  problem.hidden = true;
  const cancel = button("Cancel", modal.dismiss, "secondary");
  const save = el("button", "Save", "primary");
  save.type = "submit";
  const actions = el("div", null, "button-row");
  actions.append(cancel, save);
  form.append(label, input, el("p", "Earlier entries in Run history keep the name they were run under.", "rename-note"), problem, actions);
  form.onsubmit = async event => {
    event.preventDefault();
    const name = input.value.trim();
    if (name === row.name) return modal.dismiss();
    save.disabled = true;
    problem.hidden = true;
    try {
      await action("rename-project", {project: row.id, name});
    } catch (error) {
      problem.textContent = error.message;
      problem.hidden = false;
      save.disabled = false;
      input.focus();
      return;
    }
    library = await get("/api/library");
    modal.dialog.close();
    render();
    content.querySelector('[data-project="' + row.id + '"] .rename-project')?.focus();
    notice((draft ? "Draft" : "Project") + " renamed to " + name + ".");
  };
  modal.body.append(form);
  input.focus();
  input.select();
}
function showCounts() {
  for (const item of document.querySelectorAll(".library-nav a")) {
    const key = item.hash === "#saved" ? "projects" : item.hash.slice(1);
    item.querySelector(".collection-count").textContent = library[key].length;
  }
}
function applySearch() {
  const query=search.value.trim().toLocaleLowerCase();
  const words=query.split(/\s+/).filter(Boolean);
  const matches=[];
  for (const {entry, terms} of searchableRows) {
    entry.hidden=!words.every(word => terms.includes(word));
    if (!entry.hidden) matches.push(entry);
  }
  const list=content.querySelector(".record-list");
  if (list) list.hidden=!matches.length;
  const empty=content.querySelector(".no-matches");
  if (empty) empty.hidden=Boolean(matches.length);
  clearSearch.hidden=!search.value;
  matchCount.textContent=query && searchableRows.length ? matches.length+" of "+searchableRows.length+" match" : "";
  pager.hidden=!matches.length;
  pages=[];
  if (matches.length) {
    // A page holds as many rows as fit down to the foot of the side rail, so the list ends level
    // with the rail's last button instead of stopping at six rows with the page half empty.
    const first=matches[0].getBoundingClientRect();
    const rail=document.querySelector(".app-rail");
    const floor=rail ? rail.getBoundingClientRect().bottom : document.documentElement.clientHeight - 12;
    const budget=floor - first.top - 2;
    let used=0, page;
    for (const entry of matches) {
      const height=entry.getBoundingClientRect().height;
      if (!page || (page.length && used+height>budget)) {
        page=[]; pages.push(page); used=0;
      }
      page.push(entry); used+=height;
    }
  }
  displayPage(Math.min(currentPage,Math.max(0,pages.length-1)));
}
function displayPage(index) {
  currentPage=index;
  pages.forEach((records,number)=>{for(const record of records) record.hidden=number!==index;});
  previousPage.setAttribute("aria-disabled",String(index===0));
  nextPage.setAttribute("aria-disabled",String(index+1>=pages.length));
  const label=pages.length ? "Page "+(index+1)+" of "+pages.length : "";
  if (pageLabel.textContent!==label) pageLabel.textContent=label;
}
previousPage.onclick=()=>{if(currentPage>0) displayPage(currentPage-1);};
nextPage.onclick=()=>{if(currentPage+1<pages.length) displayPage(currentPage+1);};
clearHistory.onclick=()=>{
  const section=["drafts","history"].includes(location.hash.slice(1))? location.hash.slice(1):"saved";
  const rows=library[section==="saved"?"projects":section];
  if(rows.length) confirmDelete(section,rows,clearHistory,true);
};
function updateSearch() {
  currentPage=0;
  const url=new URL(location.href);
  if (search.value) url.searchParams.set("q",search.value);
  else url.searchParams.delete("q");
  history.replaceState(history.state,"",url);
  applySearch();
}
search.addEventListener("input",updateSearch);
clearSearch.addEventListener("click",() => {
  search.value="";
  updateSearch();
  search.focus();
});
function render(){
  showCounts();
  const section=["drafts","history"].includes(location.hash.slice(1))? location.hash.slice(1):"saved";
  document.querySelectorAll(".library-nav a").forEach(a=>{if(a.hash==="#"+section)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");});
  const rows=[...library[section==="saved"?"projects":section]];
  clearHistory.hidden=!rows.length;
  clearHistory.textContent="Clear "+sectionNames[section];
  if (section!=="history") rows.sort((a,b) => Date.parse(b.updated_at)-Date.parse(a.updated_at));
  searchableRows=[];
  tools.hidden=!rows.length && !search.value;
  search.setAttribute("aria-label","Search "+sectionNames[section]);
  search.placeholder=section==="history" ? "Name, platform or provider" : "Name or platform";
  content.replaceChildren();
  if (rows.length) {
    const list = el("div",null,"record-list " + section + "-list");
    const columns = section === "history" ? ["Project","Provider","Outcome","Completed"]
      : section === "drafts" ? ["Project","Stage","Platform route","Updated"] : ["Project","Platform route","Updated",""];
    const header = el("div",null,"record-columns");
    header.setAttribute("aria-hidden","true");
    for (const column of columns) header.append(el("span",column));
    list.append(header);
    for (const row of rows) {
      const entry = section === "history" ? historyRow(row,profiles) : projectRow(row,section,rows,profiles);
      if (section==="history") {
        const provider=entry.querySelector(".record-provider").textContent;
        const completed=entry.querySelector(".record-time").textContent;
        entry.querySelector("a").setAttribute("aria-label",row.name+", "+provider+", "+completed);
      }
      const terms=[...entry.children].map(field => field.textContent);
      terms.push(row.id);
      searchableRows.push({entry,terms:terms.join(" ").toLocaleLowerCase()});
      const remove = button("", opener => confirmDelete(section,[row],opener), "delete-project");
      remove.setAttribute("aria-label","Delete " + row.name + ", " + section + " " + row.id.slice(0,8));
      remove.title = "Delete " + row.name;
      remove.append(icon("trash"));
      entry.append(remove);
      /* A saved project or a draft can be renamed. Only its name changes: everything else points to
         it by its ID, so its runs and reports still open. A run in Run history keeps the name it had. */
      if (section !== "history") {
        const rename = button("", opener => renameProject(section, row, opener), "rename-project");
        rename.setAttribute("aria-label", "Rename " + row.name);
        rename.title = "Rename";
        rename.append(icon("pencil"));
        entry.querySelector(".record-identity").append(rename);
        entry.dataset.project = row.id;
      }
      list.append(entry);
    }
    content.append(list,el("p","No "+(section==="history" ? "runs" : sectionNames[section])+" match your search.","no-matches"));
  }
  if(!rows.length) {
    const empty=el("div",null,"library-empty");
    const messages={saved:"Choose Save project in a workbench to keep it here.",drafts:"You have no unfinished checks to resume.",history:"Complete a check to see its recorded result here."};
    const copy=el("div");
    const titles={saved:"No saved projects",drafts:"No drafts",history:"No recorded runs"};
    copy.append(el("h2",titles[section]),el("p",messages[section]));
    const start=link("New check","/");
    start.className="secondary";
    start.prepend(icon("plus"));
    empty.append(icon(section==="history" ? "history" : "projects"),copy,start);
    content.append(empty);
  }
  applySearch();
}
async function historyEntry(id){
  const row=await get("/api/run-history?id="+encodeURIComponent(id));
  const title = document.querySelector("h1");
  title.classList.remove("collection-title");
  title.textContent=row.name;
  const back=link("All run history","/projects.html#history");
  const provider={codex:"Codex",claude:"Claude"}[row.provider] || row.provider || "Provider unspecified";
  document.title=row.name+" · Run history · Portsmith";
  const summary=el("section",null,"result-summary");
  summary.append(el("h2",(row.recorded_outcome?.heading || row.outcome)),el("p",provider+" · "+new Date(row.date).toLocaleString()));
  if(row.source_available) {
    const workbench=link("Open source, checks and downloads","/journey.html?"+new URLSearchParams({project:row.project,journey:row.id}));
    workbench.className="result-workbench-link";
    summary.append(workbench);
  } else summary.append(el("p","The project source was removed. This recorded result stays in Run history.","helper"));
  const routes=outcomeTracks(row,profiles);
  const receipts=el("div",null,"receipt-grid");
  const usage=createRunUsage(row.source_available ? id : null,row.name);
  usage.update(row.run_metrics,row.provider);
  if (!row.run_metrics) summary.append(el("p","This archived run has no saved usage record.","helper"));
  const evidence=el("section",null,"result-evidence");
  evidence.append(el("h2","Run evidence"),el("p","Source SHA-256 · "+row.fingerprint,"fingerprint"),receipts);
  content.replaceChildren(back,summary,routes,usage.section,evidence);
  content.classList.add("run-detail");
  if(row.imported_baseline){
    const original=row.imported_baseline,block=el("section",null,"library-receipt");
    block.append(el("h3","Imported original baseline"),el("p",(environmentName(original.platform,profiles) || "Unspecified")+" · revision "+original.revision),
      el("p","File SHA-256 · "+original.sha256,"fingerprint"));
    for(const c of original.checks)block.append(el("p",c.name+" · "+c.status));receipts.append(block);
  }
  for(const run of row.runs){
    const block=el("section",null,"library-receipt");
    block.append(el("h3",run.label),link("GitHub run "+run.run_id,run.url),el("p","Receipt · "+run.receipt_sha256,"fingerprint"));
    for(const check of run.checks){const line=el("div",null,"library-row");line.append(el("code",check.name),el("span",check.status));block.append(line);}
    receipts.append(block);
  }
}
async function start(){
  [library,profiles]=await Promise.all([get("/api/library"),get("/api/state").then(v=>v.execution_platforms)]);
  const id=new URLSearchParams(location.search).get("result");
  if (id) {
    showCounts();
    document.querySelector('.library-nav a[href="#history"]').setAttribute("aria-current","page");
    document.querySelectorAll(".library-nav a").forEach(a=>a.href="/projects.html"+a.hash);
    try {
      await historyEntry(id);
    } catch (error) {
      content.replaceChildren(link("All run history","/projects.html#history"));
      notice(error.message,true);
    }
  } else {
    render();
    let resizeFrame;
    const fitPages=()=>{
      cancelAnimationFrame(resizeFrame);
      resizeFrame=requestAnimationFrame(applySearch);
    };
    const sizeObserver=new ResizeObserver(fitPages);
    sizeObserver.observe(document.getElementById("projects-header"));
    addEventListener("resize",fitPages);
    document.fonts.ready.then(fitPages);
    let request = 0;
    const reload = async () => {
      const sequence = ++request;
      try {
        const current = await get("/api/library");
        if (sequence === request && JSON.stringify(current)!==JSON.stringify(library)) {
          library = current;
          render();
        }
      } catch (error) { notice(error.message,true); }
    };
    addEventListener("hashchange",() => {
      currentPage=0;
      search.value=new URLSearchParams(location.search).get("q") || "";
      render();
      reload();
    });
    addEventListener("pageshow",event => { if (event.persisted) reload(); });
  }
}
start().catch(e => {
  notice(e.message,true);
  const main=document.getElementById("main-content");
  if (!main || main.querySelector(".open-failure")) return;
  const panel=el("section",null,"open-failure"), actions=el("div",null,"open-failure-actions"), fresh=link("Start a new check","/");
  panel.setAttribute("role","alert");
  fresh.className="secondary";
  actions.append(button("Try again",() => location.reload(),"primary"),fresh);
  panel.append(el("h2","Projects could not be loaded"),el("p",e.message),actions);
  const head=main.querySelector(".archive-header");
  if (head) head.after(panel); else main.prepend(panel);
});
