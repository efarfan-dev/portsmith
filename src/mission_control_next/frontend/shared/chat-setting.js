/* Whether the Portsmith chat is on: its button at the foot of the side panel, the "Explain"
   buttons that open it, and its 3D scene. A slower computer, or someone who does not want the
   chat, can turn it off in Settings. The choice is kept in this browser and starts on.
   look/flag.js reads the same choice before the first paint, so a page never shows the chat's
   button for a moment and then hides it. */
const KEY = "portsmith-chat";

export function chatOn() {
  try {
    return localStorage.getItem(KEY) !== "off";
  } catch {
    return true;
  }
}

export function setChatOn(on) {
  try {
    if (on) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, "off");
  } catch {}
  if (on) delete document.documentElement.dataset.chat;
  else document.documentElement.dataset.chat = "off";
  dispatchEvent(new Event("portsmith-chat"));
}
