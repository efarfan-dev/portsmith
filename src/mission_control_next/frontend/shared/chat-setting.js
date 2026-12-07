/*
 * is the chat on: its button at the foot of the side panel, the "Explain" buttons that open it, and its
 * 3D scene. a slower computer, or someone who doesn't want it, can turn it off in Settings. kept in this
 * browser, starts on. look/flag.js reads it before first paint, so the button never flashes then hides.
 *
 * separately, the chat's animation can go off: the 3D scene and the moving sphere on its button. the
 * chat then opens as a plain window, works the same, and its button shows a still icon. this is the
 * part a slower computer finds hard.
 */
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
