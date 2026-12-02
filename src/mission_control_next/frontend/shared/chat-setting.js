/* Whether the Portsmith chat is on: its button at the foot of the side panel, the "Explain"
   buttons that open it, and its 3D scene. A slower computer, or someone who does not want the
   chat, can turn it off in Settings. The choice is kept in this browser and starts on.
   look/flag.js reads the same choice before the first paint, so a page never shows the chat's
   button for a moment and then hides it.

   Separately, the chat's animation can be turned off: the 3D scene behind the chat and the moving
   sphere on its button. The chat then opens as a plain window and works the same, and its button
   shows its still icon. This is the part a slower computer finds hard. */
const KEY = "portsmith-chat";
const ANIMATION = "portsmith-chat-animation";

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

export function animationOn() {
  try {
    return localStorage.getItem(ANIMATION) !== "off";
  } catch {
    return true;
  }
}

export function setAnimationOn(on) {
  try {
    if (on) localStorage.removeItem(ANIMATION);
    else localStorage.setItem(ANIMATION, "off");
  } catch {}
  if (on) delete document.documentElement.dataset.chatAnimation;
  else document.documentElement.dataset.chatAnimation = "off";
  dispatchEvent(new Event("portsmith-chat"));
}
