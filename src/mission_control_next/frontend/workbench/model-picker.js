/* Opens model selection and provider comparison setup in Workbench. */
import * as api from "../shared/api-client.js";
import {button, dialog, el, link} from "../shared/ui.js";
import {icon} from "../shared/icons.js";
import {providerMark} from "../shared/provider-marks.js";
import {evidenceDialog} from "./evidence-dialog.js";

const providerName = id => id === "claude" ? "Claude" : "Codex";

function modelFields(modal, identifier, providerId, previous, onReady) {
  const section = el("div",null,"model-selection");
  const fields = el("div",null,"model-fields");
  const provider = el("select"), model = el("select");
  const providerLabel = el("label","Provider"), modelLabel = el("label","Model");
  for (const id of ["codex","claude"]) provider.add(new Option(providerName(id),id));
  provider.value = providerId || "codex";
  providerLabel.append(provider);modelLabel.append(model);
  fields.append(providerLabel,modelLabel);
  const options = el("div",null,"model-options-state"), effort = el("fieldset",null,"effort-picker");
  const levels = el("div",null,"effort-options"), state = el("p");
  effort.append(el("legend","Reasoning effort"),levels);
  state.setAttribute("role","status");
  const recovery = el("div",null,"catalog-recovery");
  recovery.append(button("Retry",()=>load()),link("Connection settings","/settings.html?"+new URLSearchParams({journey:identifier})));
  options.append(effort,state,recovery);section.append(fields,options);

  let catalog = [], version = 0;
  function showEfforts() {
    const item = catalog.find(option=>option.id===model.value);
    const choices = item?.efforts || [];
    const saved = previous?.selected_provider===provider.value && previous.selected_model===model.value ? previous.selected_effort : null;
    const selected = choices.includes(saved) ? saved : item?.default_effort;
    const values = choices.length && !choices.includes(selected) ? ["",...choices] : choices;
    levels.replaceChildren();
    for (const choice of values) {
      const label=el("label"), input=el("input");
      input.type="radio";input.name="model-effort";input.value=choice;
      input.checked=choice===(selected || "");
      label.append(input,el("span",choice==="xhigh" ? "Extra high" : choice ? choice.charAt(0).toUpperCase()+choice.slice(1) : "Default"));
      levels.append(label);
    }
    effort.hidden=!choices.length;
    if (previous && model.value) state.textContent=choices.length ? "" : "This model uses its default reasoning effort.";
  }
  async function load() {
    const request=++version;
    onReady(false);model.disabled=true;recovery.hidden=true;effort.hidden=true;
    levels.replaceChildren();catalog=[];
    model.replaceChildren(new Option("Loading models…",""));state.textContent="";
    try {
      const data=await api.get("/api/model-options?provider="+provider.value);
      if (request!==version || !modal.dialog.open) return;
      catalog=data.models;
      model.replaceChildren(...catalog.map(option=>new Option(option.name || option.id,option.id)));
      if (previous?.selected_provider===provider.value && catalog.some(option=>option.id===previous.selected_model))
        model.value=previous.selected_model;
      if (!catalog.length) model.add(new Option("No models available",""));
      model.disabled=!catalog.length;recovery.hidden=Boolean(catalog.length);
      state.textContent=catalog.length ? "" : "Connect this provider to select a model.";
      showEfforts();onReady(Boolean(model.value));
    } catch(error) {
      if (request!==version || !modal.dialog.open) return;
      model.replaceChildren(new Option("Models unavailable",""));state.textContent=error.message;recovery.hidden=false;
    }
  }
  provider.onchange=load;model.onchange=showEfforts;
  return {section,load,selection() {
    const selected=levels.querySelector("input:checked")?.value;
    return {provider:provider.value,model:model.value,...(selected ? {effort:selected} : {})};
  }};
}

export function pickPrimaryModel(opener, current, saveSelection) {
  const modal=dialog("Choose model",{returnFocus:opener});
  modal.dialog.classList.add("model-picker");
  const footer=el("footer",null,"model-picker-actions");
  const save=button("Use model",async()=>{
    modal.body.inert=true;
    try {await saveSelection(fields.selection());modal.dialog.close();}
    finally {modal.body.inert=false;}
  },"primary");
  const fields=modelFields(modal,current.id,current.selected_provider,current,ready=>{save.disabled=!ready;});
  modal.body.append(fields.section);footer.append(save);modal.dialog.append(footer);fields.load();
}

// The resolved run is a prepared comparison. Starting work is a separate Workbench decision.
export function setupComparison(opener, {loadChoices, createPeer, preferredPeer, projectName}) {
  const modal=evidenceDialog("Compare models",opener,"model-picker","settings",projectName);
  modal.dialog.classList.add("comparison-picker");
  modal.dialog.dataset.lane="comparison";
  const status=el("p","Loading comparison setup…","picker-status");
  status.setAttribute("role","status");
  const retry=button("Retry",()=>load());
  retry.hidden=true;modal.body.append(status,retry);
  const footer=el("footer",null,"model-picker-actions");
  const cancel=button("Cancel",()=>modal.dialog.close(),"quiet");
  let result=null, selectedPeer, fields, fieldsReady=false;
  const submitLabel=el("span","Open side by side");
  const save=button("",async()=>{
    modal.body.inert=true;
    submitLabel.textContent="Opening…";
    try {
      const peer=selectedPeer || await createPeer(fields.selection());
      if (!modal.dialog.open || modal.dialog.hasAttribute("data-closing")) return;
      result=peer;modal.dialog.close();
    } finally {
      modal.body.inert=false;submitLabel.textContent="Open side by side";
    }
  },"primary");
  save.append(submitLabel,icon("arrow"));save.disabled=true;footer.append(cancel,save);modal.dialog.append(footer);

  async function load() {
    retry.hidden=true;status.textContent="Loading comparison setup…";
    try {
      const {primary,peers,provider}=await loadChoices();
      if (!modal.dialog.open) return;
      const reference=el("div",null,"model-reference");
      const primaryName=primary.provider_model || primary.selected_model || providerName(primary.selected_provider);
      reference.append(providerMark(primary.selected_provider || primary.root.document.provider),el("span","Primary run"),el("strong",primaryName));
      const peerLabel=el("label","Comparison run","saved-peer-label"), saved=el("select");
      for (const peer of peers) saved.add(new Option([peer.provider_model || peer.selected_model || providerName(peer.selected_provider),
        peer.selected_effort && peer.selected_effort+" effort",peers.length>1 && peer.id.slice(0,6)].filter(Boolean).join(" · "),peer.id));
      saved.add(new Option("Set up a new comparison",""));
      if (peers.some(peer=>peer.id===preferredPeer)) saved.value=preferredPeer;
      peerLabel.append(saved);peerLabel.hidden=!peers.length;
      const note=el("p","Both runs use the same project and baseline. You can start the comparison from its run panel.","comparison-setup-note");
      fields=modelFields(modal,primary.id,provider,null,ready=>{
        fieldsReady=ready;save.disabled=!selectedPeer && !ready;
      });
      modal.body.replaceChildren(reference,peerLabel,fields.section,note);
      let loaded=false;
      function choose() {
        selectedPeer=peers.find(peer=>peer.id===saved.value);
        fields.section.hidden=Boolean(selectedPeer);note.hidden=Boolean(selectedPeer);
        save.disabled=!selectedPeer && !fieldsReady;
        if (!selectedPeer && !loaded) {loaded=true;fields.load();}
      }
      saved.onchange=choose;choose();
    } catch(error) {
      if (!modal.dialog.open) return;
      status.textContent="Couldn’t load comparison setup. "+error.message;retry.hidden=false;
    }
  }
  load();
  return new Promise(resolve=>modal.dialog.addEventListener("close",()=>resolve(result),{once:true}));
}
