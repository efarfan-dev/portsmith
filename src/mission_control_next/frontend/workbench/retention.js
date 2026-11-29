/* Shows save, discard, and download actions for completed Workbench checks. */
import { sourceDownload } from "../shared/english-source.js";
import * as api from "../shared/api-client.js";
import { button, dialog, el, link } from "../shared/ui.js";

export async function retentionActions(host, project) {
  const {state}=await api.get("/api/project-retention?id="+project);
  if(state!=="draft")return ()=>{};
  const save=button("Save project",async()=>{
    await api.action("save-project",{project});host.replaceChildren(link("Saved in Projects","/projects.html"));
  },"secondary");
  let branches=[];
  const finish=button("Finish without saving",opener=>{
    const modal=dialog("Finish without saving",{returnFocus:opener});
    modal.body.append(el("p","Your run result stays in History. Save the project to keep its source and changes."));
    for(const branch of branches.filter(v=>v.completed)){
      const downloads=el("div",null,"history-downloads");
      downloads.append(el("strong",branch.root.document.provider==="claude"?"Claude":"Codex"));
      for(const [kind,label] of [["zip","Source ZIP"],["pdf","Report PDF"],["logs","Complete log"]])
        if(branch.state.downloads?.[kind])downloads.append(kind === "zip" ? sourceDownload(label, branch) : link(label,"/api/journey-artifact?assessment=current&id="+branch.state.downloads[kind]));
      modal.body.append(downloads);
    }
    modal.body.append(button("Release draft and keep result",async()=>{
      await api.action("finish-draft",{project});location.assign("/projects.html#history");
    },"secondary"));
  },"quiet");
  host.append(save,finish); finish.hidden=true;
  return values=>{branches=[...values];finish.hidden=!branches.some(v=>v.completed);};
}
