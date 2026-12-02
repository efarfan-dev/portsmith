/* Opens the saved-evidence question and answer panel in Workspace and Workbench. */
import { el, details, link } from "./ui.js";
import { chatPresence } from "./chat-presence.js";
import { evidenceDialog } from "../workbench/evidence-dialog.js";
import { icon } from "./icons.js";
import { chatOn } from "./chat-setting.js";

function commandEvidence(commands, selection) {
  const group = el("section", null, "explainer-command");
  const field = el("label", "Command"), picker = el("select");
  picker.setAttribute("aria-label", "Command");
  field.append(picker);
  const outcome = el("span", null, "command-outcome");
  outcome.setAttribute("role", "status");
  const row = el("div", null, "command-pick");
  row.append(field, outcome);
  const exact = el("pre", null, "explain-command");
  const output = el("div", null, "command-streams");
  const recorded = details("Recorded output", output);
  recorded.hidden = false;
  const exactDetail = details("Exact command", exact);
  exactDetail.hidden = false;
  group.append(row, exactDetail, recorded);
  commands.forEach((cmd, i) => picker.append(new Option(cmd.name, i)));
  picker.value = String(selection.index);
  function describe() {
    selection.index = picker.selectedIndex;
    const cmd = commands[selection.index];
    const known = Number.isInteger(cmd.exit);
    const succeeded = cmd.exit === 0;
    outcome.dataset.exit = known ? (succeeded ? "passed" : "failed") : "unknown";
    outcome.replaceChildren();
    if (known) outcome.append(icon(succeeded ? "check" : "close"));
    outcome.append(known ? "Exit " + cmd.exit : "Exit not recorded");
    exact.textContent = "$ " + cmd.argv;
    output.replaceChildren();
    for (const [stream, text] of [["stdout", cmd.stdout], ["stderr", cmd.stderr]]) {
      if (text?.trim()) output.append(el("strong", stream), el("pre", text));
    }
    if (!output.childElementCount) output.append(el("p", "No output recorded for this command."));
  }
  picker.onchange = describe;
  describe();
  return group;
}

function greeting(now) {
  const time = now.toLocaleTimeString([], {hour:"numeric", minute:"2-digit"});
  const hour = now.getHours();
  if (hour < 5 || hour >= 23) return "Still up at " + time + "? Shouldn’t one of us be in bed? I’ll take the night shift.";
  if (hour < 9) return "Morning! It’s " + time + ". You beat my first coffee to the workbench.";
  if (hour < 12) return "Good morning. It’s " + time + ". How’s the weather on your side of the keyboard?";
  if (hour < 18) return "Afternoon! It’s " + time + ". Coffee weather where you are, or iced coffee weather?";
  return "Good evening. It’s " + time + ". My evening plans were wide open until you stopped by. Good timing.";
}

export async function openExplainer(views, context, returnFocus) {
  if (!chatOn()) return;   // the chat is turned off in Settings
  const guided = Boolean(context?.journey_id);
  const selected = context?.selection ? {...context.selection} : null;
  let active = views.find(view => view.provider === context?.provider) || views[0];
  const topic = {check:"Baseline check", hunk:"Proposed change", proposal:"Proposal", output:"Command output", stage:"Workflow step"};
  const modal = evidenceDialog("Explanation chat", returnFocus, "explanation-chat", "chat",
    [active?.getModel().presentation.summary.name, context?.selectedLabel || topic[selected?.kind]].filter(Boolean).join(" · "));
  const {dialog, body} = modal;
  if (!active) { body.append(el("p", "Open a project to ask a question.")); return; }
  const branch = el("select");
  branch.setAttribute("aria-label","Conversation account");
  for (const view of views) branch.append(new Option(view.provider === "claude" ? "Claude" : "Codex",view.provider));
  branch.value = active.provider;
  branch.hidden = views.length < 2;
  const evidence = el("div",null,"chat-evidence");
  const transcript = el("section",null,"chat-thread");
  transcript.setAttribute("role","log");
  transcript.setAttribute("aria-label","Conversation");
  const form = el("form",null,"chat-composer");
  const input = el("textarea");
  input.rows = 2; input.required = true; input.maxLength = 2048;
  input.placeholder = "Message Portsmith…";
  input.setAttribute("aria-label","Your question");
  const send = el("button","Send","primary"); send.type = "submit"; send.append(icon("arrow"));
  const hint = el("small",null,"chat-hint");
  const footer = el("div",null,"chat-send"); footer.append(hint,send);
  let busy = false, loadingHistory = true, previous = null, poll, generation = 0;
  function account() { return active.provider === "claude" ? "Claude" : "Codex"; }
  function update() {
    send.disabled = loadingHistory || busy || !input.value.trim();
    branch.disabled = busy;
    const commandPicker = evidence.querySelector("select");
    if (commandPicker) commandPicker.disabled = busy;
    hint.textContent = "Chat only · Your question and selected evidence go to " + account() + ".";
  }
  function bubble(who,text,mine=false) {
    const node = el("article",null,"chat-turn" + (mine ? " from-user" : ""));
    node.append(el("small",who),el("p",text));
    transcript.append(node);
    return node;
  }
  function contextDetails() {
    const model = active.getModel();
    evidence.replaceChildren();
    const content = el("div");
    if (context?.commands?.length) content.append(commandEvidence(context.commands,selected));
    if (context?.source && active.provider === context.provider) content.append(el("p",context.source.path,"mono"));
    if (model.rationale) content.append(el("p",model.rationale));
    if (model.memory) content.append(el("p",model.memory.excerpt),link(model.memory.title,model.memory.details.source_url));
    if (model.tested?.length) content.append(el("p",model.tested.join(" · ")));
    if (content.childElementCount) evidence.append(details("Selected evidence",content));
  }
  const introduction = greeting(new Date());
  function greetingText() {
    const subject = selected?.kind === "hunk" ? "Want to walk through the change in " + context.selectedLabel.split("/").pop() + "?"
      : selected?.kind === "proposal" ? "What would you like to know about this proposal?"
      : "What would you like to talk through?";
    return introduction + " " + subject;
  }
  let opening = greetingText();
  const presence = chatPresence(dialog,opening);
  let displayedReply = null;
  async function history(fresh = false) {
    const token = ++generation;
    loadingHistory = true; update();
    const model = active.getModel();
    const values = await active.client.get("/api/explanations?" + new URLSearchParams({
      project:model.project.project.id,revision:model.project.revision.id,...(guided ? {journey:context.journey_id} : {})
    }));
    if (!dialog.open || token !== generation) return;
    loadingHistory = false; update(); previous = null;
    transcript.replaceChildren();
    const records = values.filter(item => {
      const saved = item.request.document.context;
      return !guided || (saved.revision_id === model.project.revision.id && saved.evidence_selection?.record === selected.record &&
        saved.evidence_selection?.kind === selected.kind && saved.evidence_selection?.index === selected.index);
    }).sort((a,b) => String(a.request.created_at_utc).localeCompare(String(b.request.created_at_utc)));
    opening = records[0]?.request.document.context.opening_greeting || greetingText();
    bubble("Portsmith", opening);
    for (const item of records) {
      const saved = item.request.document.context;
      bubble("You",saved.question,true);
      const reply = item.result?.document.reply;
      const row = bubble("Portsmith",reply?.answer || item.failure?.document.message || "Waiting for a reply…");
      if (reply) {
        previous = item.request.id;
        const evidence = el("div");
        for (const id of reply.citations || []) {
          const ref = saved.references.find(r => r.id === id);
          if (ref) evidence.append(el("p", ref.phase + " · " + ref.kind));
        }
        for (const limit of reply.limitations || []) evidence.append(el("p",limit));
        if (evidence.childElementCount) row.append(details("Answer sources",evidence));
      }
    }
    const latest = records.at(-1);
    const answer = latest?.result?.document.reply?.answer;
    const replyId = answer ? latest.request.id : null;
    if (latest && !latest.result && !latest.failure) presence.thinking();
    else presence.answer(answer || latest?.failure?.document.message || opening, fresh && Boolean(replyId) && replyId !== displayedReply);
    displayedReply = replyId;
    transcript.scrollTop = transcript.scrollHeight;
    if (records.some(item => !item.result && !item.failure) && !busy) {
      clearTimeout(poll); poll = setTimeout(()=>history(true).catch(report),1800);
    }
  }
  function report(error) {
    if (dialog.open) { presence.reset(); loadingHistory = false; update(); bubble("Portsmith", error.message); }
  }
  input.oninput = update;
  input.onkeydown = event => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault(); if (!send.disabled) form.requestSubmit();
    }
  };
  form.onsubmit = async event => {
    event.preventDefault();
    const question = input.value.trim();
    if (busy || loadingHistory || !question) return;
    busy = true; presence.thinking(); update(); generation++;clearTimeout(poll);
    bubble("You",question,true);
    const pending = bubble("Portsmith","Thinking…");
    pending.classList.add("chat-pending"); transcript.scrollTop = transcript.scrollHeight; input.value = "";
    let submitted = false;
    try {
      const model = active.getModel(), source = context?.provider === active.provider ? context.source : null;
      const args = {project:model.project.project.id, revision:model.project.revision.id, question, greeting:opening,
        ...(guided ? {journey_id:context.journey_id,selection:{...selected},followup:previous} : {}),
        ...(source ? {path:source.path,line:source.line} : {})};
      const prepared = await active.client.action("prepare-explanation",args);
      if (!dialog.open) return;
      const operation = await active.client.action("request-explanation",{...args,actor:"Local user · explanation chat",
        approved_source_hash:prepared.source_sharing_sha256,wait:false});
      submitted = true;
      async function collect() {
        const current = await active.client.action("model-operation",{identifier:operation.operation.id});
        if (!dialog.open) return;
        if (current.active && !current.outcome) {
          poll = setTimeout(()=>collect().catch(error=>{busy=false;update();pending.remove();report(error);}),1000);
          return;
        }
        busy = false;update();
        await history(true);
        if (current.outcome?.document.error) report(Error(current.outcome.document.error));
        input.focus();
      }
      await collect();
    } catch (error) {
      busy = false;pending.remove();report(error);
      if (!submitted && !input.value) input.value=question;
      update();
    }
  };
  branch.onchange = () => {
    active = views.find(view=>view.provider === branch.value);
    presence.reset();clearTimeout(poll);previous=null;contextDetails();update();history().catch(report);
  };
  evidence.addEventListener("change",()=>{presence.reset();previous=null;clearTimeout(poll);history().catch(report);});
  form.append(input,footer);body.append(presence.element,branch,evidence,transcript,form);
  dialog.addEventListener("close",()=>{clearTimeout(poll);generation++;},{once:true});
  contextDetails(); bubble("Portsmith", opening); update(); input.focus(); await history().catch(report);
}
