/* Decorates the explanation dialog and its voice controls across app pages. */
import { animationOn, chatOn } from "/shared/chat-setting.js";

export function setupChatLook({ h }) {
  /* ---------- 3 · Chat: particle field behind the existing dialog ---------- */
  let chatLoading = false;
  /* The chat's picture is fetched and read while the page is idle, so pressing the button opens it
     at once instead of waiting for it to load. */
  (window.requestIdleCallback || (run => setTimeout(run, 1500)))(() => {if (chatOn() && animationOn()) import("/__up/chat3d.js").catch(() => {});}, {timeout: 4000});
  function field(dialog) {
    if (!chatOn() || dialog.querySelector(".up-field") || chatLoading) return;
    /* With its animation turned off in Settings, the chat opens without the scene (and without the
       weather, which is drawn in it). Everything else about the chat is the same. */
    if (animationOn()) {
      chatLoading = true;
      import("/__up/chat3d.js").then(m => {m.mountChat(dialog); chatLoading = false;});
    }
    speakByDefault(dialog);
    voiceToggle(dialog);
    /* While the chat is open the page behind it stops animating. It sits blurred under the chat, and
       re-blurring a moving page every frame was a large part of why the chat felt slow. */
    if (!dialog.dataset.upHold) {
      dialog.dataset.upHold = "1";
      const hold = () => document.documentElement.classList.toggle("up-chat-open", dialog.open && dialog.isConnected);
      hold();
      dialog.addEventListener("close", hold);
      new MutationObserver(hold).observe(dialog, {attributes: true, attributeFilter: ["open"]});
    }
  }
  /* ---------- Chat: it says what you asked about ----------
     Pressing "Explain" beside a check (or a change, a command's output, a step) opens the chat,
     but the chat used to greet you without saying which one, and nobody remembers the name of the
     check they pressed. Now a line above the message box names it and asks whether to explain it.
     "Yes, explain it" writes that question into the app's own message box and sends it with the
     app's own Send, exactly as if typed. Nothing is sent until that button or Send is pressed. */
  let explainFrom = null;
  addEventListener("click", event => {
    const button = event.target.closest?.("button");
    if (!button) return;
    const label = button.getAttribute("aria-label") || "";
    if (!/^Explain\b/.test(label) && !/^Explain\b/.test(button.textContent.trim())) return;
    explainFrom = {check: Boolean(button.closest(".baseline-check-list, .review-checks, .case-actions")), output: Boolean(button.closest(".terminal-pane, .terminal-toolbar")), at: Date.now()};
  }, true);
  const TOPICS = {"Baseline check": ["Check", "this check", "Explain this check: what it tests, and what it would mean if it failed."],
    "Proposed change": ["Change", "this proposed change", "Walk me through this proposed change in plain language."],
    "Proposal": ["Proposal", "this proposal", "Explain this proposal: what it changes and why."],
    "Command output": ["Output", "this command output", "Explain this command output in plain language."],
    "Workflow step": ["Step", "this step", "Explain this step: what happens in it and what I need to decide."]};
  function topic(dialog) {
    const form = dialog.querySelector(".chat-composer"), input = form?.querySelector("textarea");
    if (!form || !input || form.querySelector(":scope > .up-topic")) return;
    const scope = dialog.querySelector(".evidence-title p")?.textContent || "", cut = scope.lastIndexOf(" \u00b7 ");
    if (cut < 0) return;                                      // opened without choosing anything: nothing to name
    const label = scope.slice(cut + 3).trim();
    if (!label) return;
    let kind, name = "", phrase, question;
    if (TOPICS[label]) [kind, phrase, question] = TOPICS[label];
    else {
      /* The app names a check by its name, a change by its file, a command's output by the run it
         belongs to, and the current step by a whole sentence of status. */
      const from = explainFrom && Date.now() - explainFrom.at < 15000 ? explainFrom : {};
      const words = label.split(/\s+/).length, file = words === 1 && (/\.[A-Za-z0-9+]{1,5}$/.test(label) || label.includes("/")), short = label.split("/").pop();
      if (from.check || (!from.output && !file && words === 1)) {name = label; [kind, phrase, question] = ["Check", "the check " + label, "Explain the check " + label + ": what it tests, and what it would mean if it failed."];}
      else if (file) {name = label; [kind, phrase, question] = ["Change", "the change in " + short, "Walk me through the proposed change in " + short + " in plain language."];}
      else if (from.output || words <= 4) {name = label; [kind, phrase, question] = ["Output", "this command output", "Explain the command output of " + label + " in plain language."];}
      else {
        const step = document.querySelector(".workflow-position")?.textContent.replace(/\s+/g, " ").trim();
        name = step || "";
        [kind, phrase, question] = TOPICS["Workflow step"];
      }
    }
    const bar = h("div", "up-topic");
    const tag = h("span", "up-topic-tag"); tag.append(h("small", null, "About"), h("b", null, kind));
    if (name && name.toLowerCase() !== kind.toLowerCase()) {const what = h("strong", null, name.split("/").pop()); what.title = name; tag.append(what);}
    const ask = h("span", "up-topic-ask", name && kind !== "Step" ? "Want me to explain it?" : "Want me to explain " + phrase + "?");   // the tag already names it
    const yes = h("button", "up-topic-yes", "Yes, explain it"); yes.type = "button";
    const no = h("button", "up-topic-no", "Something else"); no.type = "button";
    const settle = () => {bar.classList.add("settled"); ask.remove(); yes.remove(); no.remove();};
    yes.addEventListener("click", () => {
      input.value = question;
      input.dispatchEvent(new Event("input", {bubbles: true}));
      const send = form.querySelector(".chat-send button");
      if (send && !send.disabled) {settle(); form.requestSubmit(send);}
      else input.focus();                                      // still loading: the question is written, Send is one press away
    });
    no.addEventListener("click", () => {settle(); input.focus();});
    input.addEventListener("input", () => {if (input.value.trim() && input.value !== question) settle();});
    form.addEventListener("submit", settle);
    bar.append(tag, ask, yes, no);
    form.prepend(bar);
    if (dialog.querySelector(".chat-turn.from-user")) settle();   // a conversation about it already exists
  }

  /* The chat talks by default. The app's own "Speak new replies" box starts ticked; the user's
     own choice (ticked or not) is remembered in this browser and always wins. */
  function speakByDefault(dialog) {
    const auto = dialog.querySelector(".voice-auto input[type=checkbox]");
    if (!auto || auto.dataset.up) return;
    auto.dataset.up = "1";
    let want = true;
    try {const saved = localStorage.getItem("portsmith-speak"); if (saved !== null) want = saved === "1";} catch {}
    if (!auto.disabled) auto.checked = want;
    auto.addEventListener("change", () => {try {localStorage.setItem("portsmith-speak", auto.checked ? "1" : "0");} catch {}});
  }
/* One control for the voice: a button at the top of the chat. It drives the app's own
     "Speak new replies" box (now hidden), so on means replies are spoken, off means silent.
     Turning it on says the latest message straight away; turning it off stops mid-sentence. */
  function voiceToggle(dialog) {
    const heading = dialog.querySelector(".dialog-heading"), auto = dialog.querySelector(".voice-auto input[type=checkbox]"), read = dialog.querySelector(".voice-read");
    if (!heading || !auto || heading.querySelector(".up-voice-toggle")) return;
    const button = h("button", "up-voice-toggle"); button.type = "button";
    const NS = "http://www.w3.org/2000/svg", icon = document.createElementNS(NS, "svg");
    icon.setAttribute("viewBox", "0 0 20 20"); icon.setAttribute("aria-hidden", "true");
    for (const [cls, d] of [["body", "M3 7.5h3l4-3.5v12l-4-3.5H3z"], ["wave", "M13 7.2a4 4 0 0 1 0 5.6M15.2 5a7 7 0 0 1 0 10"], ["mute", "M13.2 7.6l4 4.8m0-4.8l-4 4.8"]]) {
      const path = document.createElementNS(NS, "path"); path.setAttribute("class", cls); path.setAttribute("d", d); icon.append(path);
    }
    const text = h("span");
    button.append(icon, text);
    const paint = () => {
      const on = auto.checked && !auto.disabled;
      button.setAttribute("aria-pressed", String(on));
      button.disabled = auto.disabled;
      const label = auto.disabled ? "Voice unavailable" : on ? "Voice on" : "Voice off";
      if (text.textContent !== label) text.textContent = label;
      if (dialog.dataset.upVoice !== (on ? "on" : "off")) dialog.dataset.upVoice = on ? "on" : "off";
    };
    button.onclick = () => {
      const on = !auto.checked;
      auto.checked = on;
      auto.dispatchEvent(new Event("change", {bubbles: true}));     // the app stops the voice itself when this goes off
      if (on && dialog.dataset.voicePhase !== "speaking" && read && !read.disabled) read.click();
      paint();
    };
    auto.addEventListener("change", paint);
    new MutationObserver(paint).observe(dialog, {attributes: true, attributeFilter: ["data-voice-phase"]});
    const close = [...heading.querySelectorAll("button")].pop();
    close ? close.before(button) : heading.append(button);
    paint();
  }
  return { field, topic };
}
