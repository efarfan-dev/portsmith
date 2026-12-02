/* Mounts the explanation chat and its controls wherever a page opens the explainer. */
import { el } from "./ui.js";
import { icon } from "./icons.js";
import { mountHologram } from "./chat-hologram.js";

export function chatPresence(dialog, greeting) {
  const panel = el("section",null,"chat-presence");
  panel.setAttribute("aria-label","Portsmith voice");
  const canvas = el("canvas");
  canvas.setAttribute("aria-hidden","true");
  const controls = el("div",null,"voice-controls");
  const status = el("span","Ready","voice-phase");
  status.setAttribute("role","status");
  const read = el("button",null,"voice-read");
  read.type = "button";
  const label = el("span");
  read.append(icon("speaker"),label);
  const autoLabel = el("label",null,"voice-auto");
  const auto = el("input"); auto.type = "checkbox";
  autoLabel.append(auto,"Speak new replies");
  controls.append(status,read,autoLabel);
  canvas.className = "projection-field";
  dialog.prepend(canvas);
  panel.append(controls);
  const hologram = mountHologram(canvas);
  const synth = window.speechSynthesis;
  const available = Boolean(synth && window.SpeechSynthesisUtterance);
  if (available) synth.getVoices();
  let text = greeting, active = null, settle = 0, startTimer = 0, disposed = false;
  function phase(next, message) {
    clearTimeout(settle);
    dialog.dataset.voicePhase = next;
    hologram.phase(next);
    status.textContent = message || ({ready:available ? "Ready" : "Voice unavailable in this browser",thinking:"Thinking",replying:"Reply received",speaking:"Speaking"})[next];
    label.textContent = next === "speaking" ? "Stop voice" : "Read aloud";
    read.disabled = !available || next === "thinking" || !text;
    auto.disabled = !available;
  }
  function stop() {
    clearTimeout(startTimer);
    const owned = active;
    active = null;
    if (owned) synth.cancel();
    phase("ready");
  }
  function speak() {
    if (!available || !text || disposed) return;
    if (active) stop();
    let remaining = text.trim();
    // The natural voice gets the whole reply, so it can read on from one sentence to the next.
    // The browser's own voice gets a little at a time, because some browsers stop in long texts.
    let whole = Boolean(synth.natural);
    phase("speaking");
    function nextChunk() {
      if (!remaining || !dialog.open || disposed) {active=null; phase("ready"); return;}
      const prefix = remaining.slice(0,210);
      const boundary = Math.max(prefix.lastIndexOf(". "),prefix.lastIndexOf("? "),prefix.lastIndexOf("! "));
      const end = whole || remaining.length <= 210 ? remaining.length : boundary > 0 ? boundary+1 : prefix.lastIndexOf(" ") > 0 ? prefix.lastIndexOf(" ") : prefix.length;
      const utterance = new SpeechSynthesisUtterance(remaining.slice(0,end));
      remaining = remaining.slice(end).trimStart();
      utterance.plain = !whole;
      utterance.lang = "en-GB";
      utterance.rate = .94;
      utterance.pitch = .94;
      const voices = synth.getVoices().filter(v=>v.localService && /^en([-_]|$)/i.test(v.lang));
      const british = voices.filter(v=>/^en[-_]GB/i.test(v.lang));
      const male = british.filter(v=>/\b(daniel|oliver|george|ryan|arthur|reed|eddy)\b/i.test(v.name));
      const voice = male.find(v=>/premium|enhanced|natural/i.test(v.name))
        || male.find(v=>/daniel/i.test(v.name)) || male[0] || british[0];
      if (voice) {utterance.voice=voice;utterance.lang=voice.lang;}
      utterance.onstart = () => {if (active===utterance) clearTimeout(startTimer);};
      utterance.onboundary = () => {if (active===utterance) {clearTimeout(startTimer);hologram.pulse();}};
      utterance.onend = () => {if (active===utterance) {clearTimeout(startTimer);nextChunk();}};
      utterance.onunspoken = ({rest}) => {
        if (active!==utterance) return;
        whole = false; remaining = rest; nextChunk();
      };
      utterance.onerror = () => {
        if (active!==utterance) return;
        clearTimeout(startTimer);
        active=null;auto.checked=false;phase("ready","Voice unavailable. Check your browser’s speech voices.");
      };
      active = utterance;
      startTimer = setTimeout(() => {
        if (active!==utterance) return;
        utterance.onerror(); synth.cancel();
      }, 6000);
      try {synth.speak(utterance);} catch {utterance.onerror();}
    }
    nextChunk();
  }
  read.onclick = () => active ? stop() : speak();
  auto.onchange = () => {if (!auto.checked && active) stop();};
  function close() {
    disposed=true; stop(); hologram.destroy(); window.removeEventListener("pagehide",stop);
  }
  window.addEventListener("pagehide",stop);
  dialog.addEventListener("close",close,{once:true});
  stop();
  return {
    element:panel,
    thinking() {stop();phase("thinking");},
    reset() {text="";stop();},
    answer(value, fresh) {
      text=value;
      if (fresh && auto.checked && available) {speak();return;}
      if (!fresh) {if (!active) stop();return;}
      phase("replying");settle=setTimeout(()=>phase("ready"),1500);
    }
  };
}
